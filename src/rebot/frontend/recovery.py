"""The recovery loop: brings open jobs and missed webhooks back in step.

The status comment is a job's only record, so recovery starts from the
comments. See section 6.5 of ``docs/design.md``.
"""

import asyncio
import logging
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta

from rebot.executors import Executor
from rebot.frontend.status import MarkerError, parse_marker
from rebot.github import GitHubClient
from rebot.models import JobHandle, JobRef, OpenJob

logger = logging.getLogger(__name__)


class Recovery:
    """Finds jobs whose status comment is not terminal and hands them to their executor."""

    def __init__(  # noqa: PLR0913 - timing settings, all named at the call site
        self,
        client: GitHubClient,
        executors: Iterable[Executor],
        *,
        interval: timedelta = timedelta(minutes=10),
        window: timedelta = timedelta(hours=48),
        startup_window: timedelta = timedelta(days=3),
        settle: timedelta = timedelta(minutes=2),
    ) -> None:
        """Create the loop.

        Args:
            client: GitHub access.
            executors: The executors jobs may belong to.
            interval: Time between runs.
            window: How far back a periodic run looks.
            startup_window: How far back the first run looks; about the length
                of GitHub's delivery history, to cover a long outage.
            settle: A job whose comment changed more recently than this is
                left alone: it may be between acknowledgement and submission.
        """
        self._client = client
        self._executors = {executor.name: executor for executor in executors}
        self._interval = interval
        self._window = window
        self._startup_window = startup_window
        self._settle = settle

    async def run_forever(self) -> None:
        """Run once with the startup window, then periodically."""
        window = self._startup_window
        while True:
            await self.run_once(window)
            window = self._window
            await asyncio.sleep(self._interval.total_seconds())

    async def run_once(self, window: timedelta) -> None:
        """Recover open jobs and redeliver failed webhooks from the last ``window``.

        A failure in one repository or one delivery is logged and does not
        stop the rest.
        """
        since = datetime.now(UTC) - window
        try:
            repositories = await self._client.list_repositories()
        except Exception:
            logger.exception("recovery could not list repositories")
            repositories = []
        for repo in repositories:
            try:
                await self._recover_repository(repo, since)
            except Exception:
                logger.exception("recovery failed for %s", repo)
        try:
            for delivery_id in await self._client.list_failed_deliveries(since):
                await self._client.redeliver(delivery_id)
        except Exception:
            logger.exception("redelivering failed webhook deliveries failed")

    async def _recover_repository(self, repo: str, since: datetime) -> None:
        settled_before = datetime.now(UTC) - self._settle
        open_jobs: defaultdict[str, list[OpenJob]] = defaultdict(list)
        for comment in await self._client.list_recent_bot_comments(repo, since):
            try:
                marker = parse_marker(comment.body)
            except MarkerError:
                continue
            if marker.state.is_terminal or comment.updated_at > settled_before:
                continue
            ref = JobRef(repo, comment.issue_number, comment.id, marker.job_id)
            handle = JobHandle(marker.executor, marker.run_id, marker.url)
            open_jobs[marker.executor].append(
                OpenJob(ref, marker.state, handle, marker.attempt, comment.updated_at)
            )
        for name, jobs in open_jobs.items():
            executor = self._executors.get(name)
            if executor is not None:
                await executor.recover(jobs)
