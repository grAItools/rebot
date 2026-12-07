"""The frontend's ASGI application."""

import asyncio
import contextlib
import json
from collections.abc import AsyncGenerator, Awaitable, Callable
from typing import Any

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request

from rebot import __version__
from rebot.executors import Ingress
from rebot.frontend.pipeline import Pipeline
from rebot.github import SIGNATURE_HEADER, verify_signature

EVENT_HEADER = "X-GitHub-Event"


type _Background = Callable[[], Awaitable[None]]


def _lifespan(
    background: _Background | None,
) -> Callable[[FastAPI], contextlib.AbstractAsyncContextManager[None]]:
    """Return a lifespan that keeps ``background`` running while the application does."""

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        task = asyncio.ensure_future(background()) if background else None
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    return lifespan


def create_app(
    pipeline: Pipeline | None = None,
    webhook_secret: str | None = None,
    ingress: Ingress | None = None,
    background: _Background | None = None,
) -> FastAPI:
    """Build the frontend application.

    Args:
        pipeline: Handles comment webhooks. Without it the application serves
            only the health endpoint.
        webhook_secret: The App's webhook secret; required with ``pipeline``.
        ingress: Other webhook events to accept, with the executor's handler
            for each. A handler runs after GitHub has been answered.
        background: A coroutine function that runs for as long as the
            application does, for example the recovery loop.
    """
    handlers = dict(ingress or {})
    if pipeline is not None and not webhook_secret:
        raise ValueError("a webhook secret is required to accept webhooks")
    app = FastAPI(
        title="rebot",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        lifespan=_lifespan(background),
    )

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    if pipeline is None or webhook_secret is None:
        return app

    @app.post("/webhook")
    async def webhook(request: Request, background: BackgroundTasks) -> dict[str, str]:
        body = await request.body()
        if not verify_signature(webhook_secret, body, request.headers.get(SIGNATURE_HEADER)):
            raise HTTPException(status_code=401, detail="invalid signature")
        event = request.headers.get(EVENT_HEADER)
        if event in handlers:
            background.add_task(handlers[event], json.loads(body))
            return {"status": "accepted"}
        if event != "issue_comment":
            return {"status": "ignored"}
        payload: dict[str, Any] = json.loads(body)
        # The acknowledgement happens before GitHub is answered; only the
        # submission, which may be slow, runs afterwards.
        submit = await pipeline.handle_issue_comment(payload)
        if submit is None:
            return {"status": "ignored"}
        background.add_task(submit)
        return {"status": "accepted"}

    return app
