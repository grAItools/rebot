import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from rebot.executors.unavailable import UnavailableExecutor
from rebot.frontend.recovery import Recovery
from rebot.frontend.status import Marker, render_comment
from rebot.models import JobHandle, JobRef, JobState, OpenJob


class Recorder(UnavailableExecutor):
    """An executor that records what recovery hands it."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.batches: list[list[OpenJob]] = []
        self.error: Exception | None = None

    async def recover(self, open_jobs):
        if self.error:
            raise self.error
        self.batches.append(list(open_jobs))


@pytest.fixture
def actions():
    return Recorder("actions")


@pytest.fixture
def recovery(github, actions):
    return Recovery(github, [actions, Recorder("inline")], interval=timedelta(0))


def comment(github, job_id, *, state=JobState.QUEUED, executor="actions", age=timedelta(hours=1)):
    marker = Marker(job_id, 100, state, executor, run_id="77", url="https://run/77")
    comment_id = asyncio.run(github.create_comment("octo/repo", 7, render_comment("h", marker)))
    updated_at = datetime.now(UTC) - age
    github.comments[comment_id] = replace(github.comments[comment_id], updated_at=updated_at)
    return comment_id, updated_at


def test_open_jobs_are_handed_to_the_executor_named_in_their_marker(github, recovery, actions):
    comment_id, updated_at = comment(github, "open")
    comment(github, "finished", state=JobState.DONE)
    comment(github, "fresh", age=timedelta(seconds=5))
    comment(github, "old", age=timedelta(days=5))
    comment(github, "foreign", executor="gone")
    asyncio.run(github.create_comment("octo/repo", 7, "an ordinary comment"))
    asyncio.run(recovery.run_once(timedelta(hours=48)))
    ref = JobRef("octo/repo", 7, comment_id, "open")
    handle = JobHandle("actions", "77", "https://run/77")
    assert actions.batches == [[OpenJob(ref, JobState.QUEUED, handle, 1, updated_at)]]


def test_failed_deliveries_are_redelivered(github, recovery):
    github.failed_deliveries = [11, 12]
    asyncio.run(recovery.run_once(timedelta(hours=48)))
    assert github.redelivered == [11, 12]


def test_one_failure_does_not_stop_the_rest(github, recovery, actions, monkeypatch):
    comment(github, "open")
    github.repositories = ["octo/broken", "octo/repo"]
    github.failed_deliveries = [11]
    actions.error = RuntimeError("boom")
    asyncio.run(recovery.run_once(timedelta(hours=48)))
    assert github.redelivered == [11]

    async def broken(*_: object) -> list[int]:
        raise RuntimeError("boom")

    monkeypatch.setattr(github, "list_failed_deliveries", broken)
    monkeypatch.setattr(github, "list_repositories", broken)
    asyncio.run(recovery.run_once(timedelta(hours=48)))


def test_the_first_run_looks_further_back_than_the_later_ones(recovery, monkeypatch):
    windows: list[timedelta] = []

    async def two_rounds():
        twice = asyncio.Event()

        async def run_once(window: timedelta) -> None:
            windows.append(window)
            if len(windows) == 2:
                twice.set()

        monkeypatch.setattr(recovery, "run_once", run_once)
        task = asyncio.ensure_future(recovery.run_forever())
        await twice.wait()
        task.cancel()

    asyncio.run(two_rounds())
    assert windows[:2] == [timedelta(days=3), timedelta(hours=48)]
