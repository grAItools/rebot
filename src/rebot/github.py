"""The port to GitHub's API.

Everything rebot needs from GitHub is declared here, and only this module may
import the GitHub client library. The implementation backed by that library is
not written yet; the frontend is exercised against an in-memory fake.
"""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from rebot.roles import Role

# Pinned so that the dispatch call's response shape (it returns the run id)
# does not depend on the client library's default. See assumption A4.
REST_API_VERSION = "2026-03-10"

SIGNATURE_HEADER = "X-Hub-Signature-256"
_SIGNATURE_PREFIX = "sha256="


def verify_signature(secret: str, body: bytes, signature: str | None) -> bool:
    """Check a webhook delivery's HMAC-SHA256 signature.

    Args:
        secret: The App's webhook secret.
        body: The raw request body, exactly as received.
        signature: The ``X-Hub-Signature-256`` header value, if present.
    """
    if not signature or not signature.startswith(_SIGNATURE_PREFIX):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.removeprefix(_SIGNATURE_PREFIX))


@dataclass(frozen=True)
class Comment:
    """An issue or pull request comment."""

    id: int
    body: str
    updated_at: datetime


@dataclass(frozen=True)
class PullRequest:
    """The commits a pull request compares."""

    head_sha: str
    base_sha: str


@dataclass(frozen=True)
class ConfigFile:
    """A repository's ``.github/rebot.yml`` as read from the default branch."""

    text: str
    sha: str
    """Default-branch commit the file was read at."""


class GitHubClient(Protocol):
    """Operations on GitHub, performed as the App.

    ``repo`` is always ``owner/name``. Methods raise on transport or API
    errors; callers decide what a failure means for the job at hand.
    """

    async def get_role(self, repo: str, user: str) -> Role:
        """Return ``user``'s role on ``repo``; ``Role.NONE`` for a stranger."""
        ...

    async def add_reaction(self, repo: str, comment_id: int, content: str) -> None:
        """Add a reaction such as ``eyes`` or ``-1`` to a comment."""
        ...

    async def list_bot_comments(self, repo: str, issue_number: int) -> list[Comment]:
        """Return the comments the App itself posted on an issue, oldest first."""
        ...

    async def get_comment(self, repo: str, comment_id: int) -> Comment:
        """Return one comment."""
        ...

    async def create_comment(self, repo: str, issue_number: int, body: str) -> int:
        """Post a comment and return its id."""
        ...

    async def update_comment(self, repo: str, comment_id: int, body: str) -> None:
        """Replace a comment's body."""
        ...

    async def get_pull_request(self, repo: str, number: int) -> PullRequest:
        """Return a pull request's current head and base commits."""
        ...

    async def get_config(self, repo: str) -> ConfigFile | None:
        """Return the configuration file from the default branch, if it exists."""
        ...

    async def mint_read_token(self, repo: str) -> str:
        """Return a short-lived token with read-only access to ``repo`` alone."""
        ...
