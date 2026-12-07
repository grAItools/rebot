import asyncio

import pytest

from rebot.executors.inline import RESTART_MESSAGE, InlineExecutor, job_ref
from rebot.frontend.sink import MISMATCH_MESSAGE, StatusCommentSink
from rebot.frontend.status import Marker, comment_header, parse_marker, render_comment
from rebot.github import ConfigFile
from rebot.models import JobHandle, JobOutcome, JobState, OpenJob, Result

HEADER = "**rebot** · lint · requested by @alice"


@pytest.fixture
def sink(github):
    return StatusCommentSink(github)


@pytest.fixture
def ref(github, job):
    marker = Marker(job.id, job.trigger_comment_id, JobState.QUEUED, "local")
    comment_id = asyncio.run(github.create_comment(job.repo, 7, render_comment(HEADER, marker)))
    return job_ref(job.model_copy(update={"status_comment_id": comment_id}))


def report(sink, ref, state, result=None, handle=None):
    asyncio.run(sink.report(ref, JobOutcome(state, result=result, handle=handle)))


def result(job_id="01JOB", **fields):
    return Result(job_id=job_id, status="success", summary_md="All good.", **fields)


def test_states_and_the_result_are_written_to_the_comment(sink, ref, github):
    report(sink, ref, JobState.RUNNING, handle=JobHandle("local", "9", "https://ci/9"))
    assert "Status: **running** · [run](https://ci/9)" in github.last
    report(sink, ref, JobState.DONE, result(details_md="line 1"))
    body = github.last
    assert comment_header(body) == HEADER
    assert "Status: **done**" in body
    assert "All good." in body
    assert "<details><summary>Details</summary>\n\nline 1\n\n</details>" in body
    assert parse_marker(body).run_id == "9"


def test_result_text_is_sanitised(sink, ref, github):
    text = "ping @bob <script>"
    report(
        sink, ref, JobState.DONE, result(details_md=text).model_copy(update={"summary_md": text})
    )
    assert "@bob" not in github.last
    assert "<script>" not in github.last


def test_a_finished_job_is_never_rewritten(sink, ref, github):
    report(sink, ref, JobState.DONE, result())
    final = github.last
    report(sink, ref, JobState.FAILED, result().model_copy(update={"summary_md": "late"}))
    report(sink, ref, JobState.RUNNING, handle=JobHandle("local", "9", "https://ci/9"))
    report(sink, ref, JobState.DONE, result())
    assert github.last == final
    assert len(github.history) == 2


def test_a_repeated_update_writes_nothing(sink, ref, github):
    report(sink, ref, JobState.RUNNING)
    report(sink, ref, JobState.RUNNING)
    report(sink, ref, JobState.QUEUED)
    assert len(github.history) == 2


def test_a_result_for_another_job_fails_the_job(sink, ref, github):
    report(sink, ref, JobState.DONE, result(job_id="other"))
    assert parse_marker(github.last).state is JobState.FAILED
    assert MISMATCH_MESSAGE in github.last
    assert "All good." not in github.last


def test_outcomes_for_the_wrong_comment_are_ignored(sink, ref, github):
    asyncio.run(github.update_comment(ref.repo, ref.status_comment_id, "edited by a human"))
    report(sink, ref, JobState.DONE, result())
    assert github.last == "edited by a human"

    marker = Marker("another", 100, JobState.QUEUED, "local")
    asyncio.run(github.update_comment(ref.repo, ref.status_comment_id, marker.render()))
    report(sink, ref, JobState.DONE, result())
    assert github.last == marker.render()


def test_status_lists_the_other_unfinished_jobs(sink, ref, github, job):
    inline = InlineExecutor(github, sink)
    asyncio.run(github.create_comment(job.repo, 7, "a plain bot reply"))
    finished = Marker("old", 5, JobState.DONE, "local")
    asyncio.run(github.create_comment(job.repo, 7, render_comment(HEADER, finished)))
    own = Marker("me", 6, JobState.QUEUED, "inline")
    own_id = asyncio.run(github.create_comment(job.repo, 7, render_comment("**rebot**", own)))
    status = job.model_copy(update={"id": "me", "command": "status", "status_comment_id": own_id})

    assert asyncio.run(inline.submit(status)) == JobHandle("inline")
    # The requester's mention is defused, so listing a job does not notify them again.
    assert "- **rebot** · lint · requested by @\u200balice (queued, job `01JOB`)" in github.last
    assert "`old`" not in github.last

    report(sink, ref, JobState.DONE, result())
    again = Marker("me2", 8, JobState.QUEUED, "inline")
    again_id = asyncio.run(github.create_comment(job.repo, 7, render_comment("**rebot**", again)))
    asyncio.run(
        inline.submit(status.model_copy(update={"id": "me2", "status_comment_id": again_id}))
    )
    assert "No jobs are running here." in github.last


def test_help_lists_every_command_when_the_configuration_is_unusable(sink, ref, github, job):
    inline = InlineExecutor(github, sink)
    for config in (None, ConfigFile("version: 9", "c" * 40)):
        github.config = config
        help_job = job.model_copy(
            update={"command": "help", "status_comment_id": ref.status_comment_id}
        )
        asyncio.run(inline.submit(help_job))
    assert "- `ask`:" in github.last


def test_cancel_is_announced_as_missing(sink, ref, github, job):
    inline = InlineExecutor(github, sink)
    cancel = job.model_copy(
        update={"command": "cancel", "status_comment_id": ref.status_comment_id}
    )
    asyncio.run(inline.submit(cancel))
    assert "not implemented" in github.last
    opened = OpenJob(ref, JobState.QUEUED, JobHandle("inline"), 1, job.created_at)
    asyncio.run(inline.cancel(opened))
    assert inline.ingress() == {}
    assert asyncio.run(inline.active_jobs(job.repo)) == 0


def test_inline_jobs_open_after_a_restart_are_failed(sink, ref, github):
    inline = InlineExecutor(github, sink)
    updated_at = github.comments[ref.status_comment_id].updated_at
    open_job = OpenJob(ref, JobState.QUEUED, JobHandle("inline"), 1, updated_at)
    asyncio.run(inline.recover([open_job]))
    assert parse_marker(github.last).state is JobState.FAILED
    assert RESTART_MESSAGE in github.last
