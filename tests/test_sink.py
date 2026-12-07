import asyncio

import pytest

from rebot.executors.inline import (
    NOTHING_TO_CANCEL_MESSAGE,
    RESTART_MESSAGE,
    InlineExecutor,
    job_ref,
)
from rebot.executors.unavailable import UnavailableExecutor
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


class Canceller(UnavailableExecutor):
    """An executor that records what it is asked to cancel."""

    name = "local"

    def __init__(self) -> None:
        self.cancelled: list[OpenJob] = []

    async def cancel(self, job):
        self.cancelled.append(job)


def cancel_job(job, github, job_id=None):
    marker = Marker("canceller", 200, JobState.QUEUED, "inline")
    own = asyncio.run(github.create_comment(job.repo, 7, render_comment("cancel", marker)))
    return job.model_copy(
        update={
            "id": "canceller",
            "command": "cancel",
            "args": {"job_id": job_id},
            "status_comment_id": own,
        }
    )


def test_cancel_stops_the_newest_unfinished_job_and_marks_it_cancelled(sink, ref, github, job):
    canceller = Canceller()
    inline = InlineExecutor(github, sink, {"local": canceller})
    asyncio.run(inline.submit(cancel_job(job, github)))
    (opened,) = canceller.cancelled
    assert opened.ref == ref
    assert parse_marker(github.comments[ref.status_comment_id].body).state is JobState.CANCELLED
    assert f"Cancelled job `{ref.job_id}`." in github.last
    assert inline.ingress() == {}
    asyncio.run(inline.cancel(opened))
    assert asyncio.run(inline.active_jobs(job.repo)) == 0


def test_cancel_can_name_a_job_by_the_start_of_its_id(sink, ref, github, job):
    other = Marker("zz-other", 300, JobState.RUNNING, "local")
    other_id = asyncio.run(github.create_comment(job.repo, 7, render_comment("h", other)))
    asyncio.run(github.create_comment(job.repo, 7, "not a status comment"))
    canceller = Canceller()
    inline = InlineExecutor(github, sink, {"local": canceller})
    asyncio.run(inline.submit(cancel_job(job, github, job_id=ref.job_id[:3])))
    assert [opened.ref.job_id for opened in canceller.cancelled] == [ref.job_id]
    assert parse_marker(github.comments[other_id].body).state is JobState.RUNNING


def test_cancel_says_so_when_there_is_nothing_to_cancel(sink, ref, github, job):
    report(sink, ref, JobState.DONE, result(ref.job_id))
    inline = InlineExecutor(github, sink, {"local": Canceller()})
    asyncio.run(inline.submit(cancel_job(job, github)))
    assert NOTHING_TO_CANCEL_MESSAGE in github.last


def test_cancel_refuses_a_job_of_an_executor_it_does_not_know(sink, ref, github, job):
    inline = InlineExecutor(github, sink)
    asyncio.run(inline.submit(cancel_job(job, github)))
    assert "cannot be cancelled" in github.last
    assert parse_marker(github.comments[ref.status_comment_id].body).state is JobState.QUEUED


def test_inline_jobs_open_after_a_restart_are_failed(sink, ref, github):
    inline = InlineExecutor(github, sink)
    updated_at = github.comments[ref.status_comment_id].updated_at
    open_job = OpenJob(ref, JobState.QUEUED, JobHandle("inline"), 1, updated_at)
    asyncio.run(inline.recover([open_job]))
    assert parse_marker(github.last).state is JobState.FAILED
    assert RESTART_MESSAGE in github.last
