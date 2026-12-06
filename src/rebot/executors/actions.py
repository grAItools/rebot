"""Pure parts of the GitHub Actions executor: correlation and run validation.

The executor itself (dispatching the stub workflow, fetching artifacts) is not
implemented yet. See sections 5.4 and 6.3 of ``docs/design.md``.
"""

from collections.abc import Mapping
from typing import Any

from rebot.models import JobRef

STUB_WORKFLOW_PATH = ".github/workflows/rebot.yml"
RUN_NAME_PREFIX = "rebot "

_TAG_SEPARATOR = "."


def make_tag(ref: JobRef) -> str:
    """Return the correlation tag the frontend sets when dispatching a job.

    The tag appears in the run's title, which code inside the run cannot
    change, and is the primary key from a run back to its job.
    """
    return _TAG_SEPARATOR.join((ref.job_id, str(ref.issue_number), str(ref.status_comment_id)))


def parse_tag(repo: str, tag: str) -> JobRef | None:
    """Parse a correlation tag, returning ``None`` if it is not well formed."""
    match tag.split(_TAG_SEPARATOR):
        case [job_id, issue, comment] if job_id and issue.isdecimal() and comment.isdecimal():
            return JobRef(
                repo=repo, issue_number=int(issue), status_comment_id=int(comment), job_id=job_id
            )
        case _:
            return None


def job_ref_from_run(run: Mapping[str, Any], repo: str, bot_login: str) -> JobRef | None:
    """Return the job a ``workflow_run`` payload belongs to, if it is acceptable.

    A run is acceptable only if it is a dispatch of the stub workflow started
    by the bot itself. Anyone with write access can dispatch the stub by hand
    with a forged tag, so those runs are rejected here, before any API call.
    The caller must still check the tag against the status comment's marker.

    Args:
        run: The ``workflow_run`` object from a webhook or the REST API.
        repo: ``owner/name`` of the repository the run belongs to.
        bot_login: Login of the App's bot user, for example ``rebot[bot]``.
    """
    actor = run.get("triggering_actor") or {}
    title = run.get("display_title")
    if (
        run.get("path") != STUB_WORKFLOW_PATH
        or run.get("event") != "workflow_dispatch"
        or actor.get("login") != bot_login
        or not isinstance(title, str)
        or not title.startswith(RUN_NAME_PREFIX)
    ):
        return None
    return parse_tag(repo, title.removeprefix(RUN_NAME_PREFIX))
