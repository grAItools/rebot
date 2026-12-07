"""The port to GitHub's API.

Everything rebot needs from GitHub is declared here, and only this module may
import the GitHub client library. ``GitHubClient`` is the port; ``AppClient``
implements it as a GitHub App.
"""

import base64
import hashlib
import hmac
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any, Protocol

import httpx2
from githubkit import AppAuthStrategy, GitHub
from githubkit.exception import GitHubException, RequestFailed

from rebot.config import CONFIG_PATH
from rebot.roles import Role, role_from_api

logger = logging.getLogger(__name__)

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
    author: str = ""
    """Login of the account that posted it."""
    issue_number: int = 0
    """The issue or pull request it belongs to; ``0`` when unknown."""


class WorkflowUnavailableError(Exception):
    """A workflow could not be dispatched: it is missing, disabled or rejected the inputs."""


@dataclass(frozen=True)
class PullRequest:
    """The commits a pull request compares, and how its author describes it."""

    head_sha: str
    base_sha: str
    title: str = ""
    body: str = ""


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

    async def get_default_branch(self, repo: str) -> str:
        """Return the name of the repository's default branch."""
        ...

    async def dispatch_workflow(
        self, repo: str, workflow: str, ref: str, inputs: dict[str, str]
    ) -> tuple[int, str]:
        """Start a ``workflow_dispatch`` run and return its id and web address.

        Raises:
            WorkflowUnavailableError: If GitHub refuses the dispatch because
                the workflow is missing or disabled or the inputs do not fit.
        """
        ...

    async def list_workflow_runs(
        self, repo: str, workflow: str, since: datetime
    ) -> list[dict[str, Any]]:
        """Return the workflow's dispatched runs created since ``since``, newest first.

        Each item is a ``workflow_run`` object as the REST API returns it. At
        most one page (100 runs) is returned.
        """
        ...

    async def download_artifact(
        self, repo: str, run_id: int, name: str, max_bytes: int
    ) -> bytes | None:
        """Return the zip archive of a run's artifact called ``name``.

        Returns ``None`` when the run has no such artifact, when it has
        expired, or when it is larger than ``max_bytes``.
        """
        ...

    async def cancel_run(self, repo: str, run_id: int) -> None:
        """Ask GitHub to cancel a run. Cancelling a finished run is a no-op."""
        ...

    async def get_run(self, repo: str, run_id: int) -> dict[str, Any] | None:
        """Return a ``workflow_run`` object, or ``None`` if the run no longer exists."""
        ...

    async def list_repositories(self) -> list[str]:
        """Return every repository the App is installed on, as ``owner/name``."""
        ...

    async def list_recent_bot_comments(self, repo: str, since: datetime) -> list[Comment]:
        """Return the App's own comments in ``repo`` updated since ``since``."""
        ...

    async def list_failed_deliveries(self, since: datetime) -> list[int]:
        """Return ids of webhook deliveries since ``since`` that still need redelivery.

        A delivery needs redelivery when no attempt for it got a success
        response and none of its attempts is itself a redelivery. Only the 100
        most recent deliveries are examined.
        """
        ...

    async def redeliver(self, delivery_id: int) -> None:
        """Ask GitHub to send a webhook delivery again."""
        ...


_PAGE_SIZE = 100
_API_ROOT = "https://api.github.com"

# What a worker's token may do: read one repository, nothing else.
_READ_PERMISSIONS = {"contents": "read", "pull_requests": "read", "issues": "read"}


def _is_not_found(error: RequestFailed) -> bool:
    return error.response.status_code == HTTPStatus.NOT_FOUND


def _trailing_number(url: str) -> int:
    last = url.rsplit("/", 1)[-1]
    return int(last) if last.isdecimal() else 0


def _timestamp(moment: datetime) -> str:
    return f"{moment.astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}"


def _comment(data: dict[str, Any]) -> Comment:
    return Comment(
        id=data["id"],
        body=data["body"] or "",
        updated_at=datetime.fromisoformat(data["updated_at"]),
        author=(data.get("user") or {}).get("login", ""),
        issue_number=_trailing_number(data.get("issue_url", "")),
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
        self._transport = transport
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
        github = self._installation_client(await self._installation_id(repo))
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
        """Return a pull request's current head and base commits, title and description."""
        data = await self._repo(repo, "GET", f"/pulls/{number}")
        return PullRequest(
            head_sha=data["head"]["sha"],
            base_sha=data["base"]["sha"],
            title=data.get("title") or "",
            body=data.get("body") or "",
        )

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

    async def _mint_token(self, repo: str, permissions: dict[str, str]) -> str:
        installation_id = await self._installation_id(repo)
        data = await self._call(
            self._app,
            "POST",
            f"/app/installations/{installation_id}/access_tokens",
            json={"repositories": [repo.split("/", 1)[1]], "permissions": permissions},
        )
        token: str = data["token"]
        return token

    async def mint_read_token(self, repo: str) -> str:
        """Return a short-lived token with read-only access to ``repo`` alone."""
        return await self._mint_token(repo, _READ_PERMISSIONS)

    async def get_default_branch(self, repo: str) -> str:
        """Return the name of the repository's default branch."""
        branch: str = (await self._repo(repo, "GET", ""))["default_branch"]
        return branch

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

        Raises:
            WorkflowUnavailableError: If GitHub answers ``404`` or ``422``.
        """
        try:
            data = await self._repo(
                repo,
                "POST",
                f"/actions/workflows/{workflow}/dispatches",
                json={"ref": ref, "inputs": inputs},
            )
        except RequestFailed as error:
            status = error.response.status_code
            if status in {HTTPStatus.NOT_FOUND, HTTPStatus.UNPROCESSABLE_ENTITY}:
                raise WorkflowUnavailableError(f"GitHub answered {status}") from error
            raise
        return data["workflow_run_id"], data["html_url"]

    async def list_workflow_runs(
        self, repo: str, workflow: str, since: datetime
    ) -> list[dict[str, Any]]:
        """Return the workflow's dispatched runs created since ``since``, newest first."""
        params: dict[str, str | int] = {
            "event": "workflow_dispatch",
            "created": f">={_timestamp(since)}",
            "per_page": _PAGE_SIZE,
        }
        try:
            data = await self._repo(
                repo, "GET", f"/actions/workflows/{workflow}/runs", params=params
            )
        except RequestFailed as error:
            if _is_not_found(error):
                return []
            raise
        runs: list[dict[str, Any]] = data["workflow_runs"]
        return runs

    async def download_artifact(
        self, repo: str, run_id: int, name: str, max_bytes: int
    ) -> bytes | None:
        """Return the zip archive of a run's artifact called ``name``.

        GitHub answers the download with a redirect to a short-lived address
        on another host. The redirect is followed by hand, without any
        credentials, so the installation token never leaves GitHub's API.
        """
        listing = await self._repo(
            repo, "GET", f"/actions/runs/{run_id}/artifacts", params={"name": name}
        )
        artifacts = [item for item in listing["artifacts"] if not item.get("expired")]
        if not artifacts or artifacts[0]["size_in_bytes"] > max_bytes:
            return None
        token = await self._mint_token(repo, {"actions": "read"})
        url = f"{_API_ROOT}/repos/{repo}/actions/artifacts/{artifacts[0]['id']}/zip"
        headers = {"Authorization": f"Bearer {token}", "X-GitHub-Api-Version": REST_API_VERSION}
        async with httpx2.AsyncClient(transport=self._transport, follow_redirects=False) as http:
            redirect = await http.get(url, headers=headers)
            location = redirect.headers.get("Location")
            if redirect.status_code != HTTPStatus.FOUND or not location:
                return None
            async with http.stream("GET", location) as response:
                if response.status_code != HTTPStatus.OK:
                    return None
                received = bytearray()
                async for chunk in response.aiter_bytes():
                    received += chunk
                    if len(received) > max_bytes:
                        return None
        return bytes(received)

    async def cancel_run(self, repo: str, run_id: int) -> None:
        """Ask GitHub to cancel a run. Cancelling a finished run is a no-op."""
        try:
            await self._repo(repo, "POST", f"/actions/runs/{run_id}/cancel")
        except RequestFailed as error:
            if error.response.status_code != HTTPStatus.CONFLICT:
                raise

    async def get_run(self, repo: str, run_id: int) -> dict[str, Any] | None:
        """Return a ``workflow_run`` object, or ``None`` if the run no longer exists."""
        try:
            run: dict[str, Any] = await self._repo(repo, "GET", f"/actions/runs/{run_id}")
        except RequestFailed as error:
            if _is_not_found(error):
                return None
            raise
        return run

    async def list_repositories(self) -> list[str]:
        """Return every repository the App is installed on, as ``owner/name``."""
        found: list[str] = []
        for installation in await self._pages(self._app, "/app/installations"):
            installation_id: int = installation["id"]
            if installation.get("suspended_at"):
                continue
            github = self._installation_client(installation_id)
            try:
                repos = await self._pages(github, "/installation/repositories", "repositories")
            except GitHubException:
                # One unusable installation must not hide the others.
                logger.exception("could not list repositories of installation %s", installation_id)
                continue
            for repo in repos:
                name: str = repo["full_name"]
                self._installations[name.lower()] = installation_id
                found.append(name)
        return found

    async def list_recent_bot_comments(self, repo: str, since: datetime) -> list[Comment]:
        """Return the App's own comments in ``repo`` updated since ``since``."""
        installation_id = await self._installation_id(repo)
        items = await self._pages(
            self._installation_client(installation_id),
            f"/repos/{repo}/issues/comments",
            params={"since": _timestamp(since), "sort": "updated", "direction": "desc"},
        )
        return [
            _comment(item)
            for item in items
            if (item.get("user") or {}).get("login", "").lower() == self._bot_login
        ]

    async def list_failed_deliveries(self, since: datetime) -> list[int]:
        """Return ids of webhook deliveries since ``since`` that still need redelivery."""
        params = {"per_page": _PAGE_SIZE}
        deliveries = await self._call(self._app, "GET", "/app/hook/deliveries", params=params)
        attempts: dict[str, list[dict[str, Any]]] = {}
        for delivery in deliveries:
            attempts.setdefault(delivery["guid"], []).append(delivery)
        failed: list[int] = []
        for group in attempts.values():
            settled = any(
                attempt.get("redelivery")
                or HTTPStatus.OK <= (attempt.get("status_code") or 0) < HTTPStatus.MULTIPLE_CHOICES
                for attempt in group
            )
            newest = max(group, key=lambda attempt: attempt["delivered_at"])
            if not settled and datetime.fromisoformat(newest["delivered_at"]) >= since:
                failed.append(newest["id"])
        return failed

    async def redeliver(self, delivery_id: int) -> None:
        """Ask GitHub to send a webhook delivery again."""
        await self._call(self._app, "POST", f"/app/hook/deliveries/{delivery_id}/attempts")

    def _installation_client(self, installation_id: int) -> GitHub[Any]:
        if installation_id not in self._clients:
            auth = self._app.auth.as_installation(installation_id)
            self._clients[installation_id] = self._app.with_auth(auth)
        return self._clients[installation_id]

    async def _pages(
        self,
        github: GitHub[Any],
        url: str,
        key: str | None = None,
        *,
        params: Mapping[str, str | int] | None = None,
    ) -> list[dict[str, Any]]:
        """Return every item of a page-numbered listing.

        Args:
            github: The client to call with.
            url: The listing's address.
            key: The field holding the items, when the reply is an object.
            params: Extra query parameters.
        """
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            query = {**(params or {}), "per_page": _PAGE_SIZE, "page": page}
            data = await self._call(github, "GET", url, params=query)
            batch: list[dict[str, Any]] = data[key] if key else data
            items += batch
            if len(batch) < _PAGE_SIZE:
                return items
            page += 1
