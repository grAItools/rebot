"""The status comment's hidden marker and its state machine.

The status comment is a job's only record, so everything the bot needs to
resume after a restart is in this marker. See sections 4.5 and 6.4 of
``docs/design.md``.
"""

import re
from dataclasses import dataclass, replace

from rebot.models import JobHandle, JobState, Result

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
    url: str | None = None
    """Link to the run, shown in the status line."""

    def render(self) -> str:
        """Return the marker as an HTML comment."""
        return (
            f"{MARKER_PREFIX}job={self.job_id} trigger={self.trigger_comment_id} "
            f"state={self.state.name.lower()} exec={self.executor} "
            f"run={self.run_id or _NO_VALUE} attempt={self.attempt} "
            f"url={self.url or _NO_VALUE} -->"
        )

    def advance(self, state: JobState, handle: JobHandle | None = None) -> "Marker":
        """Return the marker after an update, applying the monotonic rule.

        Updates can arrive late and out of order. A state never goes backwards
        and a terminal state is never left, so a stale update cannot overwrite
        a result. A run id and link, once known, are kept.

        Args:
            state: The state the update reports.
            handle: The executor's handle, if the update carries one.
        """
        run_id = self.run_id or (handle.external_id if handle else None)
        url = self.url or (handle.url if handle else None)
        if self.state.is_terminal or state <= self.state:
            return replace(self, run_id=run_id, url=url)
        return replace(self, state=state, run_id=run_id, url=url)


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
        run_id, url = fields["run"], fields.get("url", _NO_VALUE)
        return Marker(
            job_id=fields["job"],
            trigger_comment_id=int(fields["trigger"]),
            state=JobState[fields["state"].upper()],
            executor=fields["exec"],
            run_id=None if run_id == _NO_VALUE else run_id,
            attempt=int(fields["attempt"]),
            url=None if url == _NO_VALUE else url,
        )
    except (KeyError, ValueError) as error:
        raise MarkerError(f"malformed rebot marker: {error}") from error


_HEADER_SEPARATOR = "\n\n"


def render_comment(header: str, marker: Marker, result: Result | None = None) -> str:
    """Render a status comment.

    Args:
        header: One paragraph saying what was requested and by whom. It must
            contain no blank line, because ``comment_header`` recovers it as
            the body's first paragraph.
        marker: The job's state.
        result: The finished job's result. Its text must already be sanitised.
    """
    status = f"Status: **{marker.state.name.lower()}**"
    if marker.url:
        status += f" · [run]({marker.url})"
    parts = [header, status]
    if result is not None:
        parts.append(result.summary_md)
        if result.details_md:
            parts.append(
                f"<details><summary>Details</summary>\n\n{result.details_md}\n\n</details>"
            )
    parts.append(marker.render())
    return _HEADER_SEPARATOR.join(parts) + "\n"


def comment_header(body: str) -> str:
    """Return the header paragraph of a status comment body."""
    return body.split(_HEADER_SEPARATOR, 1)[0]
