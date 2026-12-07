import asyncio
from datetime import UTC, datetime

import pytest

from rebot.commands.builtin import MAX_ASK_PROMPT_BYTES
from rebot.executors.actions import MAX_INPUT_CHARS
from rebot.executors.base import ExecutorError
from rebot.executors.inline import InlineExecutor
from rebot.frontend.pipeline import (
    BUSY_MESSAGE,
    MAX_PR_BODY_CHARS,
    SETUP_MESSAGE,
    TRUNCATED_NOTE,
    Pipeline,
)
from rebot.frontend.sink import StatusCommentSink
from rebot.frontend.status import parse_marker
from rebot.github import Comment, ConfigFile, PullRequest
from rebot.models import Job, JobHandle, JobState, Tier


class StubExecutor:
    name = "stub"

    def __init__(self) -> None:
        self.jobs: list[Job] = []
        self.active = 0
        self.asked: list[str] = []
        self.error: Exception | None = None

    async def submit(self, job):
        if self.error:
            raise self.error
        self.jobs.append(job)
        return JobHandle(self.name, "run-1", "https://example.com/run/1")

    async def cancel(self, job): ...

    def ingress(self):
        return {}

    async def recover(self, open_jobs): ...

    async def active_jobs(self, repo):
        self.asked.append(repo)
        return self.active


@pytest.fixture
def heavy():
    return StubExecutor()


@pytest.fixture
def pipeline(github, heavy):
    sink = StatusCommentSink(github)
    executors = {Tier.INLINE: InlineExecutor(github, sink), Tier.HEAVY: heavy}
    return Pipeline(github, sink, executors, "rebot")


def handle(pipeline, payload, *, submit=True):
    async def run():
        task = await pipeline.handle_issue_comment(payload)
        if task is not None and submit:
            await task()
        return task

    return asyncio.run(run())


@pytest.mark.parametrize(
    "changes",
    [
        {"body": "nothing for the bot here"},
        {"body": "@rebot help", "action": "edited"},
        {"body": "@rebot help", "sender_type": "Bot"},
    ],
)
def test_deliveries_that_do_not_address_the_bot_are_ignored(pipeline, github, payload, changes):
    body = changes.pop("body")
    assert handle(pipeline, payload(body, **changes)) is None
    assert not github.comments
    assert not github.reactions


@pytest.mark.parametrize("body", ["@rebot help", "@rebot nonsense", "@rebot review"])
def test_a_commenter_below_the_reply_floor_gets_only_a_reaction(pipeline, github, payload, body):
    assert handle(pipeline, payload(body, user="stranger")) is None
    assert github.reactions == [(100, "-1")]
    assert not github.comments


def test_a_commenter_below_the_commands_role_gets_only_a_reaction(pipeline, github, payload):
    # tina has triage: enough for a reply, not enough to start a review.
    assert handle(pipeline, payload("@rebot review", user="tina")) is None
    assert github.reactions == [(100, "-1")]
    assert not github.comments


def rejection(pipeline, github, payload, body, **changes):
    assert handle(pipeline, payload(body, user="tina", **changes)) is None
    assert not github.reactions
    (reply,) = github.bodies
    return reply


def test_rejections_are_explained_to_anyone_who_may_get_a_reply(pipeline, github, payload):
    assert "Unknown command" in rejection(pipeline, github, payload, "@rebot nonsense")


def test_bad_arguments_are_rejected(pipeline, github, payload):
    assert "review" in rejection(pipeline, github, payload, "@rebot review sideways")


def test_pull_request_commands_are_rejected_on_issues(pipeline, github, payload):
    reply = rejection(pipeline, github, payload, "@rebot review", pull_request=False)
    assert "only works on pull requests" in reply


def test_a_repository_without_configuration_is_told_how_to_set_up(pipeline, github, payload):
    github.config = None
    assert rejection(pipeline, github, payload, "@rebot help") == SETUP_MESSAGE


def test_an_invalid_configuration_is_reported(pipeline, github, payload):
    github.config = ConfigFile("version: 9", "c" * 40)
    assert "version" in rejection(pipeline, github, payload, "@rebot help")


def test_disabled_and_unconfigured_commands_are_rejected(pipeline, github, payload):
    assert github.config is not None
    text = github.config.text + "  ask: { enabled: false }\n"
    github.config = ConfigFile(text, "c" * 40)
    assert "disabled" in rejection(pipeline, github, payload, "@rebot ask why")
    github.comments.clear()
    assert "commands.docs.run" in rejection(pipeline, github, payload, "@rebot docs")


def test_a_quick_command_is_acknowledged_and_answered(pipeline, github, payload):
    assert handle(pipeline, payload("@rebot help", user="tina", pull_request=False))
    assert github.reactions == [(100, "eyes")]
    queued, done = github.history
    assert queued.startswith("**rebot** · list commands · requested by @tina\n\n")
    assert parse_marker(queued).state is JobState.QUEUED
    marker = parse_marker(done)
    assert (marker.state, marker.executor, marker.trigger_comment_id) == (
        JobState.DONE,
        "inline",
        100,
    )
    assert "- `review`:" in done
    # Sanitising escapes angle brackets, so the help text must not rely on them.
    assert "&lt;" not in done
    assert done.startswith("**rebot** · list commands")


def test_the_acknowledgement_is_posted_before_the_job_is_submitted(pipeline, github, payload):
    assert handle(pipeline, payload("@rebot help"), submit=False)
    (body,) = github.history
    assert "Status: **queued**" in body


def test_a_heavy_job_records_the_commits_and_the_run(pipeline, github, heavy, payload):
    handle(pipeline, payload("@rebot review deep"))
    (job,) = heavy.jobs
    assert (job.command, job.args) == ("review", {"depth": "deep"})
    assert (job.head_sha, job.base_sha, job.config_sha) == ("a" * 40, "b" * 40, "c" * 40)
    assert job.status_comment_id in github.comments
    assert "deep review of `aaaaaaa` · agent `claude-code`" in github.last
    assert "[run](https://example.com/run/1)" in github.last
    assert parse_marker(github.last).run_id == "run-1"


def test_an_agent_job_carries_the_pull_requests_title_and_description(
    pipeline, github, heavy, payload
):
    github.pull = PullRequest("a" * 40, "b" * 40, "Fix\x00 it", "One\r\ntwo\x1b[0m\tthree")
    handle(pipeline, payload("@rebot review"))
    (job,) = heavy.jobs
    assert (job.schema_version, job.pr_title, job.pr_body) == (2, "Fix it", "One\ntwo[0m\tthree")


def test_a_tool_job_keeps_the_first_envelope_version(pipeline, github, heavy, payload):
    github.pull = PullRequest("a" * 40, "b" * 40, "Fix it", "Details.")
    handle(pipeline, payload("@rebot lint"))
    (job,) = heavy.jobs
    assert (job.schema_version, job.pr_title, job.pr_body) == (1, None, None)


def test_the_longest_pull_request_text_still_fits_in_a_dispatch(pipeline, github, heavy, payload):
    # Quotes and newlines double in length when the envelope is written as JSON.
    github.pull = PullRequest("a" * 40, "b" * 40, '"' * 5000, '"\n' * 50_000)
    handle(pipeline, payload("@rebot ask " + '"' * (MAX_ASK_PROMPT_BYTES - 1)))
    (job,) = heavy.jobs
    assert job.pr_body is not None
    assert job.pr_body.endswith(TRUNCATED_NOTE)
    assert len(job.pr_body) == MAX_PR_BODY_CHARS + len(TRUNCATED_NOTE)
    assert len(job.model_dump_json()) < MAX_INPUT_CHARS - 1000


def test_a_redelivered_webhook_does_not_start_a_second_job(pipeline, github, heavy, payload):
    github.comments[1] = Comment(1, "an unrelated bot comment", datetime.now(UTC))
    handle(pipeline, payload("@rebot lint"))
    assert handle(pipeline, payload("@rebot lint")) is None
    assert len(heavy.jobs) == 1


def test_a_repository_at_its_job_limit_is_told_to_wait(pipeline, github, heavy, payload):
    heavy.active = 2
    assert handle(pipeline, payload("@rebot lint")) is None
    assert github.bodies == [BUSY_MESSAGE]
    assert not github.reactions


@pytest.mark.parametrize(
    "case",
    [
        (ExecutorError("No runner is available."), "No runner is available."),
        (RuntimeError("boom"), "internal error"),
    ],
)
def test_a_job_that_cannot_be_started_is_marked_failed(pipeline, github, heavy, payload, case):
    error, message = case
    heavy.error = error
    handle(pipeline, payload("@rebot lint"))
    assert parse_marker(github.last).state is JobState.FAILED
    assert message in github.last
    assert "boom" not in github.last
