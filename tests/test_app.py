import asyncio
import hashlib
import hmac
import json

import httpx2
import pytest

from rebot.executors.inline import InlineExecutor
from rebot.frontend.app import create_app
from rebot.frontend.pipeline import Pipeline
from rebot.frontend.sink import StatusCommentSink
from rebot.github import verify_signature
from rebot.models import Tier

SECRET = "webhook-secret"


def signature(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


@pytest.fixture
def app(github):
    sink = StatusCommentSink(github)
    executors = {Tier.INLINE: InlineExecutor(github, sink)}
    return create_app(Pipeline(github, sink, executors, "rebot"), SECRET)


def post(app, payload, *, event="issue_comment", signed_with=SECRET):
    body = json.dumps(payload).encode()
    headers = {"X-GitHub-Event": event, "X-Hub-Signature-256": signature(body, signed_with)}

    async def send() -> httpx2.Response:
        transport = httpx2.ASGITransport(app=app)
        async with httpx2.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post("/webhook", content=body, headers=headers)

    return asyncio.run(send())


def test_signatures_are_checked():
    body = b'{"a": 1}'
    assert verify_signature(SECRET, body, signature(body))
    assert not verify_signature(SECRET, body + b" ", signature(body))
    assert not verify_signature(SECRET, body, None)
    assert not verify_signature(SECRET, body, signature(body).removeprefix("sha256="))


def test_a_delivery_with_a_bad_signature_is_refused(app, github, payload):
    response = post(app, payload("@rebot help"), signed_with="wrong")
    assert response.status_code == 401
    assert not github.comments


def test_a_command_is_acknowledged_and_run(app, github, payload):
    response = post(app, payload("@rebot help"))
    assert response.json() == {"status": "accepted"}
    assert "Status: **done**" in github.last


def test_other_deliveries_are_ignored(app, github, payload):
    assert post(app, payload("@rebot help"), event="ping").json() == {"status": "ignored"}
    assert post(app, payload("just talking")).json() == {"status": "ignored"}
    assert not github.comments


def test_webhooks_need_a_secret(github):
    pipeline = Pipeline(github, StatusCommentSink(github), {}, "rebot")
    with pytest.raises(ValueError, match="webhook secret"):
        create_app(pipeline, None)


def test_events_an_executor_asked_for_reach_its_handler(github):
    received = []

    async def on_run(payload):
        received.append(payload)

    sink = StatusCommentSink(github)
    executors = {Tier.INLINE: InlineExecutor(github, sink)}
    pipeline = Pipeline(github, sink, executors, "rebot")
    app = create_app(pipeline, SECRET, {"workflow_run": on_run})
    response = post(app, {"workflow_run": {"id": 1}}, event="workflow_run")
    assert response.json() == {"status": "accepted"}
    assert received == [{"workflow_run": {"id": 1}}]
    assert post(app, {}, event="workflow_run", signed_with="wrong").status_code == 401
    assert received == [{"workflow_run": {"id": 1}}]
    assert post(app, {}, event="push").json() == {"status": "ignored"}


def test_a_background_task_runs_for_as_long_as_the_application(github):
    events = []

    async def loop():
        events.append("started")
        try:
            await asyncio.sleep(3600)
        finally:
            events.append("stopped")

    async def scenario(app):
        async with app.router.lifespan_context(app):
            await asyncio.sleep(0)
            return list(events)

    sink = StatusCommentSink(github)
    pipeline = Pipeline(github, sink, {Tier.INLINE: InlineExecutor(github, sink)}, "rebot")
    assert asyncio.run(scenario(create_app(pipeline, SECRET, background=loop))) == ["started"]
    assert events == ["started", "stopped"]
    asyncio.run(scenario(create_app()))
    assert events == ["started", "stopped"]
