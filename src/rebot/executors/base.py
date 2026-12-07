"""The port between the frontend and wherever jobs run.

Nothing here mentions workflows, runs or artifacts: those belong to one
implementation. See section 4.7 of ``docs/design.md``.
"""

from collections.abc import Sequence
from typing import Protocol

from rebot.models import Job, JobHandle, OpenJob


class ExecutorError(Exception):
    """A job could not be started. The message is shown to the user."""


class Executor(Protocol):
    """Runs jobs somewhere and reports their outcomes to an ``OutcomeSink``."""

    @property
    def name(self) -> str:
        """Stable identifier stored in status comments, for example ``actions``."""
        ...

    async def submit(self, job: Job) -> JobHandle:
        """Start ``job`` and return a handle to it.

        Raises:
            ExecutorError: If the job could not be started; the caller records
                the failure on the status comment.
        """
        ...

    async def cancel(self, handle: JobHandle) -> None:
        """Stop the job behind ``handle``. Cancelling a finished job is a no-op."""
        ...

    async def recover(self, open_jobs: Sequence[OpenJob]) -> None:
        """Bring jobs whose status is not terminal back in step with reality.

        For each job the executor decides whether it finished (report the
        outcome), is still alive (leave it), never started (re-submit) or died
        (report failure). A job is never failed on age alone.
        """
        ...

    async def active_jobs(self, repo: str) -> int:
        """Return how many unfinished jobs ``owner/name`` currently has."""
        ...
