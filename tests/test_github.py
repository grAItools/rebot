import asyncio
import base64
import json
from typing import Any

import httpx2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from githubkit.exception import RequestFailed

from rebot.github import REST_API_VERSION, AppClient, ConfigFile, PullRequest
from rebot.roles import Role

NOT_FOUND = httpx2.Response(404, json={"message": "Not Found"})
FORBIDDEN = httpx2.Response(403, json={"message": "Forbidden"})


@pytest.fixture(scope="module")
def private_key() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


class Api:
    """A stand-in for GitHub's API: canned replies, recorded requests."""

    def __init__(self) -> None:
        self.replies: dict[tuple[str, str], httpx2.Response | list[httpx2.Response]] = {}
        self.requests: list[httpx2.Request] = []

    def on(self, method: str, path: str, *replies: httpx2.Response) -> None:
        self.replies[method, path] = list(replies)

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/repos/octo/repo/installation":
            return httpx2.Response(200, json={"id": 5})
        if path == "/app/installations/5/access_tokens":
            return httpx2.Response(
                201, json={"token": "ghs_token", "expires_at": "2099-01-01T00:00:00Z"}
            )
        replies = self.replies[request.method, path]
        assert isinstance(replies, list)
        return replies.pop(0) if len(replies) > 1 else replies[0]

    def sent(self, method: str, path: str) -> list[httpx2.Request]:
        return [r for r in self.requests if (r.method, r.url.path) == (method, path)]

    def body(self, method: str, path: str) -> dict[str, Any]:
        (request,) = self.sent(method, path)
        body: dict[str, Any] = json.loads(request.content)
        return body


@pytest.fixture
def api():
    return Api()


@pytest.fixture
def client(api, private_key):
    return AppClient("1", private_key, "Rebot[bot]", transport=httpx2.MockTransport(api.handle))


def ok(data, status=200):
    return httpx2.Response(status, json=data)


def comment(comment_id, login, body="text"):
    return {
        "id": comment_id,
        "body": body,
        "user": {"login": login},
        "updated_at": "2026-12-07T10:00:00Z",
    }


def test_repository_calls_use_the_installation_token_and_the_pinned_version(api, client):
    path = "/repos/octo/repo/issues/comments/9"
    api.on("GET", path, ok(comment(9, "rebot[bot]", body=None)))
    first = asyncio.run(client.get_comment("octo/repo", 9))
    asyncio.run(client.get_comment("octo/repo", 9))
    assert (first.id, first.body, first.updated_at.year) == (9, "", 2026)
    for request in api.sent("GET", path):
        assert request.headers["authorization"] == "token ghs_token"
        assert request.headers["x-github-api-version"] == REST_API_VERSION
    # The installation is looked up once, as the App itself.
    (lookup,) = api.sent("GET", "/repos/octo/repo/installation")
    assert lookup.headers["authorization"].startswith("Bearer ")


def test_roles_come_from_the_permission_endpoint(api, client):
    path = "/repos/octo/repo/collaborators/alice/permission"
    api.on("GET", path, ok({"role_name": "maintain", "permission": "write"}))
    assert asyncio.run(client.get_role("octo/repo", "alice")) is Role.MAINTAIN
    api.on("GET", path, NOT_FOUND)
    assert asyncio.run(client.get_role("octo/repo", "alice")) is Role.NONE
    api.on("GET", path, FORBIDDEN)
    with pytest.raises(RequestFailed):
        asyncio.run(client.get_role("octo/repo", "alice"))


def test_comments_and_reactions_are_written(api, client):
    api.on("POST", "/repos/octo/repo/issues/7/comments", ok({"id": 42}, 201))
    api.on("PATCH", "/repos/octo/repo/issues/comments/42", ok(comment(42, "rebot[bot]")))
    api.on("POST", "/repos/octo/repo/issues/comments/100/reactions", ok({"id": 1}, 201))
    assert asyncio.run(client.create_comment("octo/repo", 7, "hello")) == 42
    asyncio.run(client.update_comment("octo/repo", 42, "changed"))
    asyncio.run(client.add_reaction("octo/repo", 100, "eyes"))
    assert api.body("POST", "/repos/octo/repo/issues/7/comments") == {"body": "hello"}
    assert api.body("PATCH", "/repos/octo/repo/issues/comments/42") == {"body": "changed"}
    assert api.body("POST", "/repos/octo/repo/issues/comments/100/reactions") == {"content": "eyes"}


def test_only_the_apps_own_comments_are_listed_across_pages(api, client):
    path = "/repos/octo/repo/issues/7/comments"
    full_page = [comment(n, "someone") for n in range(98)]
    full_page += [comment(98, "rebot[bot]"), {**comment(99, "x"), "user": None}]
    api.on("GET", path, ok(full_page), ok([comment(100, "Rebot[bot]"), comment(101, "rebot")]))
    found = asyncio.run(client.list_bot_comments("octo/repo", 7))
    assert [item.id for item in found] == [98, 100]
    assert [r.url.params["page"] for r in api.sent("GET", path)] == ["1", "2"]


def test_a_pull_requests_commits_are_read(api, client):
    api.on("GET", "/repos/octo/repo/pulls/7", ok({"head": {"sha": "h"}, "base": {"sha": "b"}}))
    assert asyncio.run(client.get_pull_request("octo/repo", 7)) == PullRequest("h", "b")


def test_the_configuration_is_read_at_the_default_branch_commit(api, client):
    content = base64.b64encode(b"version: 1\n").decode()
    api.on("GET", "/repos/octo/repo/commits/HEAD", ok({"sha": "abc"}))
    api.on("GET", "/repos/octo/repo/contents/.github/rebot.yml", ok({"content": content}))
    assert asyncio.run(client.get_config("octo/repo")) == ConfigFile("version: 1\n", "abc")
    (read,) = api.sent("GET", "/repos/octo/repo/contents/.github/rebot.yml")
    assert read.url.params["ref"] == "abc"

    api.on("GET", "/repos/octo/repo/contents/.github/rebot.yml", NOT_FOUND)
    assert asyncio.run(client.get_config("octo/repo")) is None
    api.on("GET", "/repos/octo/repo/contents/.github/rebot.yml", FORBIDDEN)
    with pytest.raises(RequestFailed):
        asyncio.run(client.get_config("octo/repo"))


def test_a_workers_token_is_read_only_and_for_one_repository(api, client):
    assert asyncio.run(client.mint_read_token("octo/repo")) == "ghs_token"
    (request,) = api.sent("POST", "/app/installations/5/access_tokens")
    assert json.loads(request.content) == {
        "repositories": ["repo"],
        "permissions": {"contents": "read", "pull_requests": "read", "issues": "read"},
    }


def test_a_workflow_is_dispatched_and_the_run_is_returned(api, client):
    path = "/repos/octo/repo/actions/workflows/rebot.yml/dispatches"
    api.on("POST", path, ok({"workflow_run_id": 77, "html_url": "https://github.com/run/77"}))
    run = asyncio.run(client.dispatch_workflow("octo/repo", "rebot.yml", "main", {"tag": "t"}))
    assert run == (77, "https://github.com/run/77")
    assert api.body("POST", path) == {"ref": "main", "inputs": {"tag": "t"}}
