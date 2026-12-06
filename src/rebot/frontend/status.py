"""The status comment's hidden marker and its state machine.

The status comment is a job's only record, so everything the bot needs to
resume after a restart is in this marker. See sections 4.5 and 6.4 of
``docs/design.md``.
"""

import re
from dataclasses import dataclass, replace

from rebot.models import JobHandle, JobState

MARKER_PREFIX = "<!-- rebot:v1 "
_MARKER = re.compile(r"<!-- rebot:v1 ((?:[a-z]+=[^\s>]+ ?)+)-->")
_NO_VALUE = "-"


class MarkerError(ValueError):
    """A status comment's marker is missing or malformed."""


@dataclass(frozen=True)
class Marker:
    """State stored in a status comment."""

    job_id: str
    trigger_comment_id: int
    state: JobState
    executor: str
    run_id: str | None = None
    attempt: int = 1

    def render(self) -> str:
        """Return the marker as an HTML comment."""
        return (
            f"{MARKER_PREFIX}job={self.job_id} trigger={self.trigger_comment_id} "
            f"state={self.state.name.lower()} exec={self.executor} "
            f"run={self.run_id or _NO_VALUE} attempt={self.attempt} -->"
        )

    def advance(self, state: JobState, handle: JobHandle | None = None) -> "Marker":
        """Return the marker after an update, applying the monotonic rule.

        Updates can arrive late and out of order. A state never goes backwards
        and a terminal state is never left, so a stale update cannot overwrite
        a result. A run id, once known, is kept.

        Args:
            state: The state the update reports.
            handle: The executor's handle, if the update carries one.
        """
        run_id = self.run_id or (handle.external_id if handle else None)
        if self.state.is_terminal or state <= self.state:
            return replace(self, run_id=run_id)
        return replace(self, state=state, run_id=run_id)


def parse_marker(body: str) -> Marker:
    """Read the marker from a status comment body.

    Raises:
        MarkerError: If the body holds no well-formed marker.
    """
    match = _MARKER.search(body)
    if match is None:
        raise MarkerError("no rebot marker found")
    fields = dict(item.split("=", 1) for item in match.group(1).split())
    try:
        run_id = fields["run"]
        return Marker(
            job_id=fields["job"],
            trigger_comment_id=int(fields["trigger"]),
            state=JobState[fields["state"].upper()],
            executor=fields["exec"],
            run_id=None if run_id == _NO_VALUE else run_id,
            attempt=int(fields["attempt"]),
        )
    except (KeyError, ValueError) as error:
        raise MarkerError(f"malformed rebot marker: {error}") from error
