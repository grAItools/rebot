"""The port to GitHub's API.

Everything rebot needs from GitHub is declared here, and only this module may
import the GitHub client library. ``GitHubClient`` is the port; ``AppClient``
implements it as a GitHub App.
"""

import base64
import hashlib
import hmac
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from typing import Any, Protocol

import httpx2
from githubkit import AppAuthStrategy, GitHub
from githubkit.exception import RequestFailed

from rebot.config import CONFIG_PATH
from rebot.roles import Role, role_from_api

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


_PAGE_SIZE = 100

# What a worker's token may do: read one repository, nothing else.
_READ_PERMISSIONS = {"contents": "read", "pull_requests": "read", "issues": "read"}


def _is_not_found(error: RequestFailed) -> bool:
    return error.response.status_code == HTTPStatus.NOT_FOUND


def _comment(data: dict[str, Any]) -> Comment:
    return Comment(
        id=data["id"],
        body=data["body"] or "",
        updated_at=datetime.fromisoformat(data["updated_at"]),
    )


class AppClient:
    """A ``GitHubClient`` that acts as a GitHub App through its installations."""

    def __init__(
        self,
        app_id: str,
        private_key: str,
        bot_login: str,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        """Create the client.

        Args:
            app_id: The App's id.
            private_key: The App's private key, in PEM format.
            bot_login: The login the App comments under, ``<slug>[bot]``.
            transport: Replaces the network, for tests.
        """
        self._bot_login = bot_login.lower()
        self._app: GitHub[AppAuthStrategy] = GitHub(
            AppAuthStrategy(app_id, private_key),
            async_transport=transport,
            http_cache=False,
        )
        self._installations: dict[str, int] = {}
        self._clients: dict[int, GitHub[Any]] = {}

    async def _call(
        self,
        github: GitHub[Any],
        method: str,
        url: str,
        *,
        json: dict[str, Any] | None = None,
        params: Mapping[str, str | int] | None = None,
    ) -> Any:
        response = await github.arequest(
            method,
            url,
            json=json,
            params=params,
            headers={"X-GitHub-Api-Version": REST_API_VERSION},
        )
        return response.json() if response.content else None

    async def _installation_id(self, repo: str) -> int:
        key = repo.lower()
        if key not in self._installations:
            data = await self._call(self._app, "GET", f"/repos/{repo}/installation")
            self._installations[key] = data["id"]
        return self._installations[key]

    async def _repo(
        self,
        repo: str,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: Mapping[str, str | int] | None = None,
    ) -> Any:
        """Call ``/repos/<repo><path>`` as the repository's installation."""
        installation_id = await self._installation_id(repo)
        if installation_id not in self._clients:
            auth = self._app.auth.as_installation(installation_id)
            self._clients[installation_id] = self._app.with_auth(auth)
        github = self._clients[installation_id]
        return await self._call(github, method, f"/repos/{repo}{path}", json=json, params=params)

    async def get_role(self, repo: str, user: str) -> Role:
        """Return ``user``'s role on ``repo``; ``Role.NONE`` for a stranger."""
        try:
            data = await self._repo(repo, "GET", f"/collaborators/{user}/permission")
        except RequestFailed as error:
            if _is_not_found(error):
                return Role.NONE
            raise
        return role_from_api(data.get("role_name"), data.get("permission"))

    async def add_reaction(self, repo: str, comment_id: int, content: str) -> None:
        """Add a reaction such as ``eyes`` or ``-1`` to a comment."""
        path = f"/issues/comments/{comment_id}/reactions"
        await self._repo(repo, "POST", path, json={"content": content})

    async def list_bot_comments(self, repo: str, issue_number: int) -> list[Comment]:
        """Return the comments the App itself posted on an issue, oldest first."""
        found: list[Comment] = []
        page = 1
        while True:
            params = {"per_page": _PAGE_SIZE, "page": page}
            batch = await self._repo(repo, "GET", f"/issues/{issue_number}/comments", params=params)
            found += [
                _comment(item)
                for item in batch
                if (item.get("user") or {}).get("login", "").lower() == self._bot_login
            ]
            if len(batch) < _PAGE_SIZE:
                return found
            page += 1

    async def get_comment(self, repo: str, comment_id: int) -> Comment:
        """Return one comment."""
        return _comment(await self._repo(repo, "GET", f"/issues/comments/{comment_id}"))

    async def create_comment(self, repo: str, issue_number: int, body: str) -> int:
        """Post a comment and return its id."""
        data = await self._repo(
            repo, "POST", f"/issues/{issue_number}/comments", json={"body": body}
        )
        comment_id: int = data["id"]
        return comment_id

    async def update_comment(self, repo: str, comment_id: int, body: str) -> None:
        """Replace a comment's body."""
        await self._repo(repo, "PATCH", f"/issues/comments/{comment_id}", json={"body": body})

    async def get_pull_request(self, repo: str, number: int) -> PullRequest:
        """Return a pull request's current head and base commits."""
        data = await self._repo(repo, "GET", f"/pulls/{number}")
        return PullRequest(head_sha=data["head"]["sha"], base_sha=data["base"]["sha"])

    async def get_config(self, repo: str) -> ConfigFile | None:
        """Return the configuration file from the default branch, if it exists.

        The branch is resolved to a commit first and the file is read at that
        commit, so the text and the recorded commit always belong together.
        """
        try:
            sha: str = (await self._repo(repo, "GET", "/commits/HEAD"))["sha"]
            data = await self._repo(repo, "GET", f"/contents/{CONFIG_PATH}", params={"ref": sha})
        except RequestFailed as error:
            if _is_not_found(error):
                return None
            raise
        return ConfigFile(text=base64.b64decode(data["content"]).decode(), sha=sha)

    async def mint_read_token(self, repo: str) -> str:
        """Return a short-lived token with read-only access to ``repo`` alone."""
        installation_id = await self._installation_id(repo)
        data = await self._call(
            self._app,
            "POST",
            f"/app/installations/{installation_id}/access_tokens",
            json={"repositories": [repo.split("/", 1)[1]], "permissions": _READ_PERMISSIONS},
        )
        token: str = data["token"]
        return token

    async def dispatch_workflow(
        self, repo: str, workflow: str, ref: str, inputs: dict[str, str]
    ) -> tuple[int, str]:
        """Start a ``workflow_dispatch`` run as the App.

        Args:
            repo: ``owner/name``.
            workflow: The workflow's file name or id.
            ref: Branch or tag whose copy of the workflow runs.
            inputs: The workflow's inputs.

        Returns:
            The new run's id and its web address.
        """
        data = await self._repo(
            repo,
            "POST",
            f"/actions/workflows/{workflow}/dispatches",
            json={"ref": ref, "inputs": inputs},
        )
        return data["workflow_run_id"], data["html_url"]
