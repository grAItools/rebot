"""The single place that writes job outcomes to GitHub."""

from typing import Protocol

from rebot.models import JobOutcome, JobRef


class OutcomeSink(Protocol):
    """Receives outcomes from executors and records them on the status comment.

    Implementations validate the reference, serialise updates per comment,
    apply the monotonic state rule and sanitise result text. Executors never
    write to GitHub themselves. See sections 4.7 and 6.4 of ``docs/design.md``.
    """

    async def report(self, ref: JobRef, outcome: JobOutcome) -> None:
        """Record ``outcome`` for the job at ``ref``."""
        ...
