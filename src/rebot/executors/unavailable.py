"""The executor used when a deployment has nowhere to run heavy jobs."""

from collections.abc import Sequence

from rebot.executors.base import ExecutorError, Ingress
from rebot.models import Job, JobHandle, OpenJob

UNAVAILABLE_MESSAGE = "This deployment cannot run this command yet: no executor is configured."


class UnavailableExecutor:
    """Refuses every job with an explanation."""

    name = "none"

    async def submit(self, job: Job) -> JobHandle:  # noqa: ARG002
        """Refuse the job.

        Raises:
            ExecutorError: Always.
        """
        raise ExecutorError(UNAVAILABLE_MESSAGE)

    async def cancel(self, job: OpenJob) -> None:
        """Do nothing: no job was ever started."""

    async def recover(self, open_jobs: Sequence[OpenJob]) -> None:
        """Do nothing: no job was ever started."""

    async def active_jobs(self, repo: str) -> int:  # noqa: ARG002
        """Return zero: no job was ever started."""
        return 0

    def ingress(self) -> Ingress:
        """Return nothing: no job was ever started."""
        return {}
