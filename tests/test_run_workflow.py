"""The ``run`` command: starting a workflow the repository listed."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from rebot.executors.inline import InlineExecutor
from rebot.executors.workflow import (
    FAILURE_MESSAGE,
    GONE_MESSAGE,
    INPUT_NAME,
    LOST_MESSAGE,
    SUCCESS_MESSAGE,
    WorkflowExecutor,
)
from rebot.frontend.pipeline import Pipeline
from rebot.frontend.sink import StatusCommentSink
from rebot.frontend.status import parse_marker
from rebot.github import Comment, ConfigFile, WorkflowUnavailableError
from rebot.models import JobHandle, JobRef, JobState, OpenJob, Tier

BOT_LOGIN = "rebot[bot]"
LISTED = """\
version: 1
agent: claude-code
provider: anthropic
model: claude-sonnet-5-5
commands:
  lint: { run: "true" }
workflows:
  typecheck: { file: typecheck.yml, summary: Type-check the pull request. }
  preview: { file: preview.yaml, summary: Deploy a preview., min_role: maintain }
"""
DISABLED = LISTED.replace("commands:", "commands:\n  run: {enabled: false}")
RUN_ID = 77  # what the fake dispatch returns


@pytest.fixture
def listed(github):
    github.config = ConfigFile(LISTED, "c" * 40)
    return github


def build(github):
    sink = StatusCommentSink(github)
    executor = WorkflowExecutor(github, sink, BOT_LOGIN)
    executors = {
        Tier.INLINE: InlineExecutor(github, sink, {executor.name: executor}),
        Tier.WORKFLOW: executor,
    }
    return Pipeline(github, sink, executors, "rebot"), executor


def comment(pipeline, payload):
    async def go():
        task = await pipeline.handle_issue_comment(payload)
        if task is not None:
            await task()
        return task

    return asyncio.run(go())


def event(status, conclusion=None, **overrides):
    run = {
        "id": RUN_ID,
        "event": "workflow_dispatch",
        "triggering_actor": {"login": BOT_LOGIN},
        "status": status,
        "conclusion": conclusion,
        **overrides,
    }
    return {"repository": {"full_name": "octo/repo"}, "workflow_run": run}


def deliver(executor, payload):
    asyncio.run(executor.ingress()["workflow_run"](payload))


def started(listed, payload, body="@rebot run typecheck"):
    pipeline, executor = build(listed)
    assert comment(pipeline, payload(body)) is not None
    return executor


def test_a_listed_workflow_is_dispatched_on_the_default_branch(listed, payload):
    started(listed, payload)
    ((repo, workflow, ref, inputs),) = listed.dispatches
    assert (repo, workflow, ref) == ("octo/repo", "typecheck.yml", "trunk")
    assert list(inputs) == [INPUT_NAME]
    sent = json.loads(inputs[INPUT_NAME])
    assert sent == {
        "version": 1,
        "name": "typecheck",
        "job_id": sent["job_id"],
        "issue_number": 7,
        "is_pull_request": True,
        "head_sha": "a" * 40,
        "base_sha": "b" * 40,
        "requester": "alice",
    }
    marker = parse_marker(listed.last)
    assert (marker.state, marker.executor, marker.run_id) == (JobState.QUEUED, "workflow", "77")
    assert "workflow `typecheck` of `aaaaaaa`" in listed.last


def test_the_run_is_followed_to_its_conclusion(listed, payload):
    executor = started(listed, payload)
    deliver(executor, event("in_progress"))
    assert parse_marker(listed.last).state is JobState.RUNNING
    deliver(executor, event("completed", "success"))
    assert parse_marker(listed.last).state is JobState.DONE
    assert SUCCESS_MESSAGE in listed.last


@pytest.mark.parametrize(
    "case",
    [
        ("failure", JobState.FAILED, FAILURE_MESSAGE),
        ("timed_out", JobState.FAILED, "timed out"),
        ("something <b>new</b> @everyone", JobState.FAILED, FAILURE_MESSAGE),
        (None, JobState.FAILED, FAILURE_MESSAGE),
        ("cancelled", JobState.CANCELLED, "cancelled"),
    ],
)
def test_the_outcome_is_fixed_text_chosen_by_the_conclusion(listed, payload, case):
    conclusion, state, text = case
    executor = started(listed, payload)
    deliver(executor, event("completed", conclusion))
    assert parse_marker(listed.last).state is state
    assert text in listed.last
    assert "everyone" not in listed.last


@pytest.mark.parametrize(
    "payload_changes",
    [
        {"id": 78},
        {"event": "push"},
        {"triggering_actor": {"login": "mallory"}},
        {"triggering_actor": None},
    ],
)
def test_runs_the_bot_did_not_dispatch_are_dropped_without_an_api_call(
    listed, payload, payload_changes
):
    executor = started(listed, payload)
    listed.calls.clear()
    deliver(executor, event("completed", "success", **payload_changes))
    other_repo = event("completed", "success") | {"repository": {"full_name": "octo/other"}}
    deliver(executor, other_repo)
    assert not listed.calls
    assert parse_marker(listed.last).state is JobState.QUEUED


def test_a_run_is_accepted_only_if_the_marker_names_exactly_that_run(listed, payload):
    executor = started(listed, payload)
    (comment_id,) = listed.comments
    body = listed.comments[comment_id].body
    for stale in (body.replace("run=77", "run=-"), body.replace("run=77", "run=78")):
        listed.comments[comment_id] = Comment(comment_id, stale, datetime.now(UTC), BOT_LOGIN, 7)
        deliver(executor, event("completed", "success"))
        assert parse_marker(listed.comments[comment_id].body).state is JobState.QUEUED
    for author, text in (("mallory", body), (BOT_LOGIN, "no marker here")):
        listed.comments[comment_id] = Comment(comment_id, text, datetime.now(UTC), author, 7)
        deliver(executor, event("completed", "success"))
        assert listed.comments[comment_id].body == text


def test_a_started_run_is_not_reported_as_failed_when_recording_it_fails(listed, job, caplog):
    sink = StatusCommentSink(listed)  # the job's comment does not exist: reporting fails
    executor = WorkflowExecutor(listed, sink, BOT_LOGIN)
    run = job.model_copy(update={"command": "run", "args": {"name": "x", "file": "x.yml"}})
    handle = asyncio.run(executor.submit(run))
    assert handle.external_id == str(RUN_ID)
    assert "recording run 77" in caplog.text


def test_a_refused_dispatch_names_the_file_and_the_input(listed, payload):
    listed.dispatch_error = WorkflowUnavailableError("GitHub answered 422")
    started(listed, payload)
    assert parse_marker(listed.last).state is JobState.FAILED
    assert "`typecheck.yml` could not be started" in listed.last
    assert f"one input called `{INPUT_NAME}`" in listed.last
    assert "REBOT_LLM_API_KEY" not in listed.last


@pytest.mark.parametrize(
    "body", ["@rebot run", "@rebot run a b", "@rebot run ../x.yml", "@rebot run missing"]
)
def test_only_listed_names_are_accepted_and_nothing_is_dispatched(listed, payload, body):
    pipeline, _ = build(listed)
    assert comment(pipeline, payload(body)) is None
    assert not listed.dispatches
    (reply,) = listed.bodies
    assert "Usage" in reply or "No workflow called `missing`" in reply
    # A stranger asking the same gets a reaction and no reply.
    listed.comments.clear()
    assert comment(pipeline, payload(body, user="stranger")) is None
    assert not listed.comments
    assert listed.reactions == [(100, "-1")]


def test_the_workflows_own_role_is_the_one_checked(listed, payload):
    pipeline, _ = build(listed)
    # alice has write: enough for `run`, not for the workflow that asks for maintain.
    assert comment(pipeline, payload("@rebot run preview")) is None
    assert listed.reactions == [(100, "-1")]
    assert not listed.comments
    assert not listed.dispatches


def test_run_can_be_disabled_and_works_on_an_issue(listed, payload):
    pipeline, _ = build(listed)
    comment(pipeline, payload("@rebot run typecheck", pull_request=False))
    sent = json.loads(listed.dispatches[0][3][INPUT_NAME])
    assert (sent["is_pull_request"], sent["head_sha"]) == (False, None)

    listed.config = ConfigFile(DISABLED, "c")
    listed.comments.clear()
    assert comment(pipeline, payload("@rebot run typecheck")) is None
    assert "`run` is disabled" in listed.last
    assert len(listed.dispatches) == 1


def test_help_lists_the_workflows_unless_run_is_disabled(listed, payload):
    pipeline, _ = build(listed)
    comment(pipeline, payload("@rebot help"))
    assert "- `run typecheck`: Type-check the pull request." in listed.last
    listed.config = ConfigFile(DISABLED, "c")
    comment(pipeline, payload("@rebot help") | {"comment": {"id": 200, "body": "@rebot help"}})
    assert "run typecheck" not in listed.last


def test_cancel_stops_the_run(listed, payload):
    pipeline, _ = build(listed)
    comment(pipeline, payload("@rebot run typecheck"))
    comment(pipeline, payload("@rebot cancel") | {"comment": {"id": 200, "body": "@rebot cancel"}})
    assert listed.cancelled_runs == [RUN_ID]
    states = [parse_marker(body).state for body in listed.bodies]
    assert JobState.CANCELLED in states


def open_job(listed, *, age=timedelta(0)):
    (comment_id,) = listed.comments
    marker = parse_marker(listed.comments[comment_id].body)
    ref = JobRef("octo/repo", 7, comment_id, marker.job_id)
    handle = JobHandle(marker.executor, marker.run_id, marker.url)
    return OpenJob(ref, marker.state, handle, 1, datetime.now(UTC) - age)


def test_recovery_settles_a_job_after_a_restart(listed, payload):
    started(listed, payload)
    # A new process: nothing is tracked, only the status comment remains.
    restarted = WorkflowExecutor(listed, StatusCommentSink(listed), BOT_LOGIN)
    deliver(restarted, event("completed", "success"))
    assert parse_marker(listed.last).state is JobState.QUEUED

    listed.run = event("queued")["workflow_run"]
    asyncio.run(restarted.recover([open_job(listed, age=timedelta(days=2))]))
    assert parse_marker(listed.last).state is JobState.QUEUED  # never failed on age alone

    listed.run = event("completed", "failure")["workflow_run"]
    asyncio.run(restarted.recover([open_job(listed)]))
    assert parse_marker(listed.last).state is JobState.FAILED
    assert ("get_run", "octo/repo", RUN_ID) in listed.calls
    assert len(listed.dispatches) == 1


def test_recovery_ignores_a_run_that_is_not_the_bots_and_fails_a_vanished_one(listed, payload):
    executor = started(listed, payload)
    listed.run = event("completed", "success", triggering_actor={"login": "mallory"})[
        "workflow_run"
    ]
    asyncio.run(executor.recover([open_job(listed)]))
    assert parse_marker(listed.last).state is JobState.QUEUED
    listed.run = None
    asyncio.run(executor.recover([open_job(listed)]))
    assert GONE_MESSAGE in listed.last


def test_a_job_whose_run_was_never_recorded_is_failed_and_not_dispatched_again(listed, payload):
    executor = started(listed, payload)
    (comment_id,) = listed.comments
    body = listed.comments[comment_id].body.replace("run=77", "run=-")
    listed.comments[comment_id] = Comment(comment_id, body, datetime.now(UTC), BOT_LOGIN, 7)

    asyncio.run(executor.recover([open_job(listed)]))  # inside the grace period
    assert parse_marker(listed.last).state is JobState.QUEUED
    asyncio.run(executor.recover([open_job(listed, age=timedelta(hours=1))]))
    assert LOST_MESSAGE in listed.last
    assert len(listed.dispatches) == 1
    asyncio.run(executor.cancel(open_job(listed)))  # no run id: nothing to cancel
    assert not listed.cancelled_runs


def test_one_failing_recovery_does_not_stop_the_others(listed, payload, caplog):
    executor = started(listed, payload)
    broken = open_job(listed)
    broken = OpenJob(broken.ref, broken.state, JobHandle("workflow", "x"), 1, broken.updated_at)
    listed.run = event("completed", "success")["workflow_run"]
    asyncio.run(executor.recover([broken, open_job(listed)]))
    assert parse_marker(listed.last).state is JobState.DONE
    assert "recovering job" in caplog.text


def test_only_a_bounded_number_of_runs_is_tracked_and_the_cap_does_not_apply(listed, payload):
    sink = StatusCommentSink(listed)
    executor = WorkflowExecutor(listed, sink, BOT_LOGIN, max_tracked=0)
    pipeline = Pipeline(listed, sink, {Tier.WORKFLOW: executor}, "rebot")
    comment(pipeline, payload("@rebot run typecheck"))
    deliver(executor, event("completed", "success"))
    assert parse_marker(listed.last).state is JobState.QUEUED
    assert asyncio.run(executor.active_jobs("octo/repo")) == 0
