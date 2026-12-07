import asyncio
import base64
import json
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from githubkit.exception import RequestFailed

from rebot.github import (
    REST_API_VERSION,
    AppClient,
    ConfigFile,
    PullRequest,
    WorkflowUnavailableError,
)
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
        if path.startswith("/app/installations/") and path.endswith("/access_tokens"):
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


def test_a_pull_requests_title_and_description_are_read(api, client):
    data = {"head": {"sha": "h"}, "base": {"sha": "b"}, "title": "Fix it", "body": None}
    api.on("GET", "/repos/octo/repo/pulls/7", ok(data))
    assert asyncio.run(client.get_pull_request("octo/repo", 7)) == PullRequest("h", "b", "Fix it")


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


def test_a_refused_dispatch_is_reported_as_an_unavailable_workflow(api, client):
    path = "/repos/octo/repo/actions/workflows/rebot.yml/dispatches"
    for status in (404, 422):
        api.on("POST", path, ok({"message": "no"}, status))
        with pytest.raises(WorkflowUnavailableError, match=str(status)):
            asyncio.run(client.dispatch_workflow("octo/repo", "rebot.yml", "main", {}))
    api.on("POST", path, ok({"message": "no"}, 500))
    with pytest.raises(RequestFailed):
        asyncio.run(client.dispatch_workflow("octo/repo", "rebot.yml", "main", {}))


def test_the_default_branch_is_read(api, client):
    api.on("GET", "/repos/octo/repo", ok({"default_branch": "trunk"}))
    assert asyncio.run(client.get_default_branch("octo/repo")) == "trunk"


def test_comments_carry_their_author(api, client):
    api.on("GET", "/repos/octo/repo/issues/comments/9", ok(comment(9, "Rebot[bot]")))
    assert asyncio.run(client.get_comment("octo/repo", 9)).author == "Rebot[bot]"


def test_dispatched_runs_of_a_workflow_are_listed(api, client):
    path = "/repos/octo/repo/actions/workflows/rebot.yml/runs"
    api.on("GET", path, ok({"workflow_runs": [{"id": 1}]}))
    since = datetime(2026, 12, 1, 10, 30, tzinfo=UTC)
    assert asyncio.run(client.list_workflow_runs("octo/repo", "rebot.yml", since)) == [{"id": 1}]
    (request,) = api.sent("GET", path)
    assert request.url.params["event"] == "workflow_dispatch"
    assert request.url.params["created"] == ">=2026-12-01T10:30:00Z"
    api.on("GET", path, ok({"message": "no such workflow"}, 404))
    assert asyncio.run(client.list_workflow_runs("octo/repo", "rebot.yml", since)) == []
    api.on("GET", path, ok({}, 500))
    with pytest.raises(RequestFailed):
        asyncio.run(client.list_workflow_runs("octo/repo", "rebot.yml", since))


ARTIFACTS = "/repos/octo/repo/actions/runs/77/artifacts"
ZIP = "/repos/octo/repo/actions/artifacts/3/zip"
BLOB = "https://blobs.example.net/signed/archive.zip"


def download(client, limit=100):
    return asyncio.run(client.download_artifact("octo/repo", 77, "rebot-result", limit))


def listed(size=5, *, expired=False):
    return ok({"artifacts": [{"id": 3, "size_in_bytes": size, "expired": expired}]})


def test_an_artifact_is_downloaded_without_sending_credentials_to_the_redirect(api, client):
    api.on("GET", ARTIFACTS, listed())
    api.on("GET", ZIP, httpx2.Response(302, headers={"Location": BLOB}))
    api.on("GET", "/signed/archive.zip", httpx2.Response(200, content=b"bytes"))
    assert download(client) == b"bytes"
    assert api.sent("GET", ARTIFACTS)[0].url.params["name"] == "rebot-result"
    assert api.sent("GET", ZIP)[0].headers["Authorization"] == "Bearer ghs_token"
    (blob,) = api.sent("GET", "/signed/archive.zip")
    assert blob.url.host == "blobs.example.net"
    assert "Authorization" not in blob.headers
    tokens = [json.loads(r.content) for r in api.sent("POST", "/app/installations/5/access_tokens")]
    assert {"repositories": ["repo"], "permissions": {"actions": "read"}} in tokens


@pytest.mark.parametrize(
    ("listing", "redirect", "blob"),
    [
        (ok({"artifacts": []}), None, None),
        (listed(expired=True), None, None),
        (listed(size=101), None, None),
        (listed(), httpx2.Response(410), None),
        (listed(), httpx2.Response(302), None),
        (listed(), httpx2.Response(302, headers={"Location": BLOB}), httpx2.Response(404)),
        (
            listed(),
            httpx2.Response(302, headers={"Location": BLOB}),
            httpx2.Response(200, content=b"x" * 101),
        ),
    ],
)
def test_a_missing_expired_or_oversized_artifact_is_none(api, client, listing, redirect, blob):
    api.on("GET", ARTIFACTS, listing)
    if redirect is not None:
        api.on("GET", ZIP, redirect)
    if blob is not None:
        api.on("GET", "/signed/archive.zip", blob)
    assert download(client) is None


def test_a_run_is_cancelled_and_a_finished_one_is_left_alone(api, client):
    path = "/repos/octo/repo/actions/runs/77/cancel"
    api.on("POST", path, ok({}, 202))
    asyncio.run(client.cancel_run("octo/repo", 77))
    api.on("POST", path, ok({"message": "already completed"}, 409))
    asyncio.run(client.cancel_run("octo/repo", 77))
    api.on("POST", path, ok({"message": "boom"}, 500))
    with pytest.raises(RequestFailed):
        asyncio.run(client.cancel_run("octo/repo", 77))


def test_a_run_is_read_by_its_id(api, client):
    path = "/repos/octo/repo/actions/runs/77"
    api.on("GET", path, ok({"id": 77, "status": "completed"}))
    assert asyncio.run(client.get_run("octo/repo", 77)) == {"id": 77, "status": "completed"}
    api.on("GET", path, NOT_FOUND)
    assert asyncio.run(client.get_run("octo/repo", 77)) is None
    api.on("GET", path, ok({"message": "boom"}, 500))
    with pytest.raises(RequestFailed):
        asyncio.run(client.get_run("octo/repo", 77))


def test_every_installed_repository_is_listed(api, client):
    installations = [
        {"id": 4, "suspended_at": "2026-01-01T00:00:00Z"},
        {"id": 5},
        {"id": 7},
        {"id": 6},
    ]
    api.on("GET", "/app/installations", ok(installations))
    api.on(
        "GET",
        "/installation/repositories",
        ok({"repositories": [{"full_name": "octo/repo"}]}),
        ok({"message": "broken installation"}, 403),
        ok({"repositories": [{"full_name": "Octo/Other"}]}),
    )
    assert asyncio.run(client.list_repositories()) == ["octo/repo", "Octo/Other"]
    # The installation of each repository is now known without another lookup.
    api.on("GET", "/repos/Octo/Other", ok({"default_branch": "main"}))
    asyncio.run(client.get_default_branch("Octo/Other"))
    assert not api.sent("GET", "/repos/Octo/Other/installation")


def test_recent_comments_of_the_app_are_listed_with_their_issue(api, client):
    path = "/repos/octo/repo/issues/comments"
    mine = comment(1, "rebot[bot]") | {
        "issue_url": "https://api.github.com/repos/octo/repo/issues/7"
    }
    full = [comment(n, "alice") for n in range(100)]
    api.on("GET", path, ok(full), ok([mine, comment(2, "alice")]))
    since = datetime(2026, 12, 1, tzinfo=UTC)
    (found,) = asyncio.run(client.list_recent_bot_comments("octo/repo", since))
    assert (found.id, found.issue_number, found.author) == (1, 7, "rebot[bot]")
    first, second = api.sent("GET", path)
    assert first.url.params["since"] == "2026-12-01T00:00:00Z"
    assert (first.url.params["page"], second.url.params["page"]) == ("1", "2")


def delivery(delivery_id, guid, status, *, redelivery=False, at="2026-12-05T10:00:00Z"):
    return {
        "id": delivery_id,
        "guid": guid,
        "status_code": status,
        "redelivery": redelivery,
        "delivered_at": at,
    }


def test_only_deliveries_that_never_succeeded_and_were_not_retried_need_redelivery(api, client):
    api.on(
        "GET",
        "/app/hook/deliveries",
        ok(
            [
                delivery(1, "ok", 200),
                delivery(2, "failed", 500),
                delivery(3, "no-answer", None),
                delivery(4, "retried", 502),
                delivery(5, "retried", 502, redelivery=True),
                delivery(6, "recovered", 500),
                delivery(7, "recovered", 200, redelivery=True),
                delivery(8, "too-old", 500, at="2026-11-01T10:00:00Z"),
            ]
        ),
    )
    since = datetime(2026, 12, 1, tzinfo=UTC)
    assert asyncio.run(client.list_failed_deliveries(since)) == [2, 3]


def test_a_delivery_is_redelivered(api, client):
    api.on("POST", "/app/hook/deliveries/2/attempts", ok({}, 202))
    asyncio.run(client.redeliver(2))
    assert api.sent("POST", "/app/hook/deliveries/2/attempts")
