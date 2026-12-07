import asyncio
import io
import zipfile
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Literal

import pytest

from rebot.executors.actions import (
    MAX_RESULT_BYTES,
    NEVER_STARTED_MESSAGE,
    NO_RESULT_MESSAGE,
    SETUP_MESSAGE,
    TOO_LONG_MESSAGE,
    ActionsExecutor,
    job_ref_from_run,
    make_tag,
    parse_tag,
)
from rebot.executors.base import ExecutorError
from rebot.frontend.sink import MISMATCH_MESSAGE, StatusCommentSink
from rebot.frontend.status import Marker, parse_marker, render_comment
from rebot.github import WorkflowUnavailableError
from rebot.models import JobHandle, JobRef, JobState, OpenJob, Result

REF = JobRef(repo="octo/repo", issue_number=7, status_comment_id=101, job_id="01JOB")
BOT = "rebot[bot]"


def run(**overrides):
    return {
        "path": ".github/workflows/rebot.yml",
        "event": "workflow_dispatch",
        "triggering_actor": {"login": BOT},
        "display_title": f"rebot {make_tag(REF)}",
        **overrides,
    }


def test_tag_round_trips():
    assert make_tag(REF) == "01JOB.7.101"
    assert parse_tag("octo/repo", make_tag(REF)) == REF


@pytest.mark.parametrize(
    "tag", ["", "01JOB", "01JOB.7", "01JOB.x.101", ".7.101", "a.1.2.3", "a.-1.2"]
)
def test_malformed_tags_are_rejected(tag):
    assert parse_tag("octo/repo", tag) is None


def test_a_bot_dispatched_stub_run_is_accepted():
    assert job_ref_from_run(run(), "octo/repo", BOT) == REF


@pytest.mark.parametrize(
    "overrides",
    [
        {"path": ".github/workflows/ci.yml"},
        {"event": "push"},
        {"triggering_actor": {"login": "mallory"}},  # manual dispatch with a forged tag
        {"triggering_actor": None},
        {"display_title": "01JOB.7.101"},
        {"display_title": "rebot not-a-tag"},
        {"display_title": None},
    ],
)
def test_other_runs_are_ignored(overrides):
    assert job_ref_from_run(run(**overrides), "octo/repo", BOT) is None


def test_the_requested_delivery_carries_no_tag_and_is_ignored():
    # GitHub sends the workflow's name as the title until the run is in progress.
    requested = run(display_title="rebot", status="requested")
    assert job_ref_from_run(requested, "octo/repo", BOT) is None


# --- the executor ---------------------------------------------------------

RUN_URL = "https://github.com/octo/repo/actions/runs/77"


def archive(text: str, member: str = "result.json") -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as bundle:
        bundle.writestr(member, text)
    return buffer.getvalue()


def result_archive(
    job_id: str = "01JOB", status: Literal["success", "failure", "error"] = "success"
) -> bytes:
    result = Result(job_id=job_id, status=status, summary_md="Looks fine.")
    return archive(result.model_dump_json())


@pytest.fixture
def actions(github):
    return ActionsExecutor(github, StatusCommentSink(github), "Rebot[bot]")


@pytest.fixture
def queued(github, job):
    """A queued job with its status comment; returns the job."""
    marker = Marker(job.id, job.trigger_comment_id, JobState.QUEUED, "actions")
    body = render_comment("**rebot** · review", marker)
    comment_id = asyncio.run(github.create_comment(job.repo, job.issue_number, body))
    return job.model_copy(update={"status_comment_id": comment_id})


def run_of(job, **overrides):
    tag = f"{job.id}.{job.issue_number}.{job.status_comment_id}"
    fields = {"id": 77, "html_url": RUN_URL, "display_title": f"rebot {tag}", "status": "completed"}
    return run(**(fields | overrides))


def deliver(actions, run_object):
    payload = {"repository": {"full_name": "octo/repo"}, "workflow_run": run_object}
    asyncio.run(actions.ingress()["workflow_run"](payload))


def state(github):
    return parse_marker(github.last).state


def test_a_job_is_dispatched_to_the_stub_on_the_default_branch(actions, github, queued):
    handle = asyncio.run(actions.submit(queued))
    assert handle == JobHandle("actions", "77", RUN_URL)
    ((repo, workflow, ref, inputs),) = github.dispatches
    assert (repo, workflow, ref) == ("octo/repo", "rebot.yml", "trunk")
    assert inputs == {
        "job": queued.model_dump_json(),
        "tag": f"01JOB.7.{queued.status_comment_id}",
    }


def test_a_repository_without_the_stub_gets_setup_instructions(actions, github, queued):
    github.dispatch_error = WorkflowUnavailableError("GitHub answered 404")
    with pytest.raises(ExecutorError) as raised:
        asyncio.run(actions.submit(queued))
    assert str(raised.value) == SETUP_MESSAGE
    assert ".github/workflows/rebot.yml" in SETUP_MESSAGE
    assert "REBOT_LLM_API_KEY" in SETUP_MESSAGE


def test_an_envelope_too_long_for_a_dispatch_is_refused(actions, github, queued):
    long = queued.model_copy(update={"args": {"prompt": "x" * 70_000}})
    with pytest.raises(ExecutorError, match=TOO_LONG_MESSAGE):
        asyncio.run(actions.submit(long))
    assert github.dispatches == []


def test_a_run_in_progress_marks_the_job_running_and_records_the_run(actions, github, queued):
    deliver(actions, run_of(queued, status="in_progress"))
    marker = parse_marker(github.last)
    assert (marker.state, marker.run_id, marker.url) == (JobState.RUNNING, "77", RUN_URL)


def test_a_completed_run_reports_the_result_from_its_artifact(actions, github, queued):
    github.artifacts[77] = result_archive()
    deliver(actions, run_of(queued, conclusion="success"))
    assert state(github) is JobState.DONE
    assert "Looks fine." in github.last
    assert parse_marker(github.last).run_id == "77"
    assert ("download_artifact", "octo/repo", 77, "rebot-result", 2_000_000) in github.calls


def test_a_result_reporting_an_error_fails_the_job(actions, github, queued):
    github.artifacts[77] = result_archive(status="error")
    deliver(actions, run_of(queued, conclusion="success"))
    assert state(github) is JobState.FAILED


def test_a_cancelled_run_cancels_the_job_without_reading_an_artifact(actions, github, queued):
    github.artifacts[77] = result_archive()
    deliver(actions, run_of(queued, conclusion="cancelled"))
    assert state(github) is JobState.CANCELLED
    assert "Looks fine." not in github.last
    assert not [call for call in github.calls if call[0] == "download_artifact"]


@pytest.mark.parametrize(
    "artifact",
    [
        None,
        b"not a zip",
        archive("{}", member="other.json"),
        archive("not json"),
        archive("x" * (MAX_RESULT_BYTES + 1)),
    ],
)
def test_a_run_without_a_usable_result_fails_the_job(actions, github, queued, artifact):
    if artifact is not None:
        github.artifacts[77] = artifact
    deliver(actions, run_of(queued, conclusion="failure"))
    assert state(github) is JobState.FAILED
    assert NO_RESULT_MESSAGE in github.last


def test_a_result_for_another_job_is_discarded_and_the_job_failed(actions, github, queued):
    github.artifacts[77] = result_archive(job_id="someone-else")
    deliver(actions, run_of(queued, conclusion="success"))
    assert state(github) is JobState.FAILED
    assert MISMATCH_MESSAGE in github.last
    assert "Looks fine." not in github.last


@pytest.mark.parametrize(
    "overrides",
    [
        {"triggering_actor": {"login": "mallory"}},
        {"path": ".github/workflows/ci.yml"},
        {"event": "push"},
        {"status": "requested"},
        {"status": "queued"},
    ],
)
def test_unacceptable_runs_are_dropped_before_any_api_call(actions, github, queued, overrides):
    github.artifacts[77] = result_archive()
    github.calls.clear()
    deliver(actions, run_of(queued, conclusion="success") | overrides)
    assert github.calls == []
    assert state(github) is JobState.QUEUED


def rewrite(github, comment_id, **changes):
    comment = github.comments[comment_id]
    github.comments[comment_id] = replace(comment, **changes)


def test_a_run_must_point_at_a_status_comment_of_the_same_job(actions, github, job):
    github.artifacts[77] = result_archive()
    marker = Marker("another-job", 100, JobState.QUEUED, "actions")
    other = asyncio.run(github.create_comment("octo/repo", 7, render_comment("h", marker)))
    forged = run_of(job.model_copy(update={"status_comment_id": other}), conclusion="success")
    deliver(actions, forged)
    assert parse_marker(github.comments[other].body).state is JobState.QUEUED


def test_a_comment_not_written_by_the_app_is_never_a_target(actions, github, queued):
    github.artifacts[77] = result_archive()
    rewrite(github, queued.status_comment_id, author="mallory")
    deliver(actions, run_of(queued, conclusion="success"))
    assert state(github) is JobState.QUEUED


def test_a_comment_without_a_marker_is_never_a_target(actions, github, queued):
    rewrite(github, queued.status_comment_id, body="plain text")
    deliver(actions, run_of(queued, conclusion="success"))
    assert github.last == "plain text"


def test_a_job_of_another_executor_is_never_a_target(actions, github, queued):
    marker = Marker(queued.id, 100, JobState.QUEUED, "local")
    rewrite(github, queued.status_comment_id, body=render_comment("h", marker))
    deliver(actions, run_of(queued, conclusion="success"))
    assert state(github) is JobState.QUEUED


def test_a_second_run_cannot_replace_the_recorded_one(actions, github, queued):
    github.artifacts[78] = result_archive()
    deliver(actions, run_of(queued, status="in_progress"))
    deliver(actions, run_of(queued, conclusion="success") | {"id": 78})
    assert state(github) is JobState.RUNNING


def test_a_finished_job_is_not_fetched_again(actions, github, queued):
    github.artifacts[77] = result_archive()
    deliver(actions, run_of(queued, conclusion="success"))
    github.calls.clear()
    deliver(actions, run_of(queued, conclusion="success"))
    assert not [call for call in github.calls if call[0] == "download_artifact"]


def open_job(github, job, *, age=timedelta(0), run_id=None):
    updated_at = datetime.now(UTC) - age
    rewrite(github, job.status_comment_id, updated_at=updated_at)
    ref = JobRef(job.repo, job.issue_number, job.status_comment_id, job.id)
    return OpenJob(ref, JobState.QUEUED, JobHandle("actions", run_id), 1, updated_at)


def test_recovery_reports_a_run_that_finished_unseen(actions, github, queued):
    github.artifacts[77] = result_archive()
    github.runs = [run_of(queued, conclusion="success")]
    asyncio.run(actions.recover([open_job(github, queued, age=timedelta(hours=5))]))
    assert state(github) is JobState.DONE
    assert "Looks fine." in github.last


@pytest.mark.parametrize("status", ["queued", "in_progress"])
def test_recovery_leaves_a_live_run_alone_however_old_the_job_is(actions, github, queued, status):
    github.runs = [run_of(queued) | {"status": status}]
    asyncio.run(actions.recover([open_job(github, queued, age=timedelta(days=2))]))
    assert not state(github).is_terminal


def test_recovery_fails_a_job_that_never_got_a_run_after_the_grace_period(actions, github, queued):
    github.runs = [run_of(queued) | {"triggering_actor": {"login": "mallory"}}]
    asyncio.run(actions.recover([open_job(github, queued, age=timedelta(minutes=2))]))
    assert state(github) is JobState.QUEUED
    asyncio.run(actions.recover([open_job(github, queued, age=timedelta(minutes=30))]))
    assert state(github) is JobState.FAILED
    assert NEVER_STARTED_MESSAGE in github.last


def test_recovery_uses_the_newest_run_of_a_job_and_searches_far_enough_back(
    actions, github, queued
):
    github.artifacts[77] = result_archive()
    older = run_of(queued, conclusion="cancelled") | {"id": 70}
    github.runs = [run_of(queued, conclusion="success"), older]
    opened = open_job(github, queued, age=timedelta(hours=1))
    asyncio.run(actions.recover([opened]))
    assert state(github) is JobState.DONE
    (call,) = [call for call in github.calls if call[0] == "list_workflow_runs"]
    assert call[2] == "rebot.yml"
    assert call[3] <= opened.updated_at - timedelta(days=3)


def test_active_jobs_counts_the_bots_unfinished_runs(actions, github, queued, job):
    other = job.model_copy(update={"id": "other"})
    github.runs = [
        run_of(queued) | {"status": "in_progress"},
        run_of(other) | {"status": "queued"},
        run_of(job.model_copy(update={"id": "finished"})),
        run_of(job.model_copy(update={"id": "manual"}))
        | {"status": "queued", "triggering_actor": {"login": "mallory"}},
    ]
    assert asyncio.run(actions.active_jobs("octo/repo")) == 2


def test_cancel_asks_github_to_cancel_the_recorded_run(actions, github, queued):
    asyncio.run(actions.cancel(open_job(github, queued)))
    assert github.cancelled_runs == []
    asyncio.run(actions.cancel(open_job(github, queued, run_id="77")))
    assert github.cancelled_runs == [77]


def test_cancel_finds_a_run_whose_id_was_never_recorded(actions, github, queued):
    github.runs = [run_of(queued) | {"id": 81, "status": "queued"}]
    asyncio.run(actions.cancel(open_job(github, queued)))
    assert github.cancelled_runs == [81]


def test_a_failure_recovering_one_job_does_not_stop_the_others(actions, github, queued, job):
    github.artifacts[77] = result_archive()
    github.runs = [run_of(queued, conclusion="success")]
    broken = replace(open_job(github, queued, age=timedelta(hours=1)))
    missing = JobRef(job.repo, 7, 424242, "gone")
    gone_run = run_of(job.model_copy(update={"id": "gone", "status_comment_id": 424242}))
    github.runs.append(gone_run)
    gone = OpenJob(missing, JobState.QUEUED, JobHandle("actions"), 1, broken.updated_at)
    asyncio.run(actions.recover([gone, broken]))
    assert state(github) is JobState.DONE
