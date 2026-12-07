"""The port between the frontend and wherever jobs run.

Nothing here mentions workflows, runs or artifacts: those belong to one
implementation. See section 4.7 of ``docs/design.md``.
"""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Any, Protocol

from rebot.models import Job, JobHandle, OpenJob

type EventHandler = Callable[[Mapping[str, Any]], Awaitable[None]]
"""Receives one verified webhook payload."""

type Ingress = Mapping[str, EventHandler]
"""How outcomes reach an executor: webhook event names and their handlers."""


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

    async def cancel(self, job: OpenJob) -> None:
        """Stop ``job``. Cancelling a finished job is a no-op.

        The executor only stops the work; whoever asked records the new state.
        """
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

    def ingress(self) -> Ingress:
        """Return the webhook events this executor needs, with their handlers.

        The frontend verifies each delivery, answers GitHub, then calls the
        handler. An executor that learns of outcomes by itself returns nothing.
        """
        ...
