"""The single place that writes job outcomes to GitHub."""

import asyncio
import logging
from collections import defaultdict
from typing import Protocol

from rebot.frontend.sanitize import sanitize_result
from rebot.frontend.status import MarkerError, comment_header, parse_marker, render_comment
from rebot.github import GitHubClient
from rebot.models import JobOutcome, JobRef, JobState, Result

logger = logging.getLogger(__name__)

MISMATCH_MESSAGE = "The job returned a result for a different job; it was discarded."


class OutcomeSink(Protocol):
    """Receives outcomes from executors and records them on the status comment.

    Executors never write to GitHub themselves. See sections 4.7 and 6.4 of
    ``docs/design.md``.
    """

    async def report(self, ref: JobRef, outcome: JobOutcome) -> None:
        """Record ``outcome`` for the job at ``ref``.

        An outcome whose reference does not match the status comment is
        ignored. Updates may arrive in any order.
        """
        ...


class StatusCommentSink:
    """An ``OutcomeSink`` that edits the job's status comment.

    Comment edits are whole-body writes with no compare-and-swap, so updates
    to one comment are serialised with a lock. That is correct for a single
    frontend process, which is what the design runs.
    """

    def __init__(self, client: GitHubClient) -> None:
        """Create a sink that writes through ``client``."""
        self._client = client
        self._locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def report(self, ref: JobRef, outcome: JobOutcome) -> None:
        """Record ``outcome`` for the job at ``ref``."""
        async with self._locks[ref.status_comment_id]:
            comment = await self._client.get_comment(ref.repo, ref.status_comment_id)
            try:
                marker = parse_marker(comment.body)
            except MarkerError:
                logger.warning("ignoring outcome for %s: not a status comment", ref)
                return
            if marker.job_id != ref.job_id:
                logger.warning("ignoring outcome for %s: comment belongs to another job", ref)
                return

            state, result = outcome.state, outcome.result
            if result is not None and result.job_id != marker.job_id:
                state = JobState.FAILED
                result = Result(job_id=marker.job_id, status="error", summary_md=MISMATCH_MESSAGE)
            updated = marker.advance(state, outcome.handle)
            if updated == marker:
                return
            # A result is shown only by the update that makes the job terminal;
            # until then there is nothing to show, and afterwards it is final.
            shown = result if updated.state.is_terminal and updated.state != marker.state else None
            if shown is not None:
                shown = shown.model_copy(
                    update={
                        "summary_md": sanitize_result(shown.summary_md),
                        "details_md": shown.details_md and sanitize_result(shown.details_md),
                    }
                )
            elif marker.state.is_terminal:
                # Only the run id or link changed on a finished job. Rewriting
                # the body would drop the result, so leave the comment as it is.
                return
            body = render_comment(comment_header(comment.body), updated, shown)
            await self._client.update_comment(ref.repo, ref.status_comment_id, body)
