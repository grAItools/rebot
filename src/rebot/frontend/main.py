"""Builds the deployed application from environment variables.

Run it with ``uvicorn --factory rebot.frontend.main:build_app``. See
``docs/running.md`` for the variables.
"""

import json
import logging
import os
import shlex
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from rebot.executors import Executor, Ingress
from rebot.executors.actions import ActionsExecutor
from rebot.executors.base import EventHandler
from rebot.executors.inline import InlineExecutor
from rebot.executors.local import LocalExecutor
from rebot.executors.unavailable import UnavailableExecutor
from rebot.executors.workflow import WorkflowExecutor
from rebot.frontend.app import create_app
from rebot.frontend.pipeline import Pipeline
from rebot.frontend.recovery import Recovery
from rebot.frontend.sink import OutcomeSink, StatusCommentSink
from rebot.github import AppClient, GitHubClient
from rebot.models import Tier
from rebot.secrets import MappingSecretSource

logger = logging.getLogger(__name__)


class SettingsError(Exception):
    """The environment does not describe a usable deployment."""


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name)
    if not value:
        raise SettingsError(f"{name} is not set")
    return value


def _private_key(env: Mapping[str, str]) -> str:
    if env.get("REBOT_PRIVATE_KEY"):
        return env["REBOT_PRIVATE_KEY"]
    return Path(_required(env, "REBOT_PRIVATE_KEY_FILE")).read_text(encoding="utf-8")


def heavy_executor(
    env: Mapping[str, str], client: GitHubClient, sink: OutcomeSink, bot_login: str
) -> Executor:
    """Return the executor for heavy commands that ``REBOT_EXECUTOR_HEAVY`` names."""
    choice = env.get("REBOT_EXECUTOR_HEAVY", "")
    if not choice:
        return UnavailableExecutor()
    if choice == "actions":
        return ActionsExecutor(client, sink, bot_login)
    if choice != "local":
        raise SettingsError(
            f"REBOT_EXECUTOR_HEAVY={choice!r} is not supported; use `actions` or `local`"
        )
    keys: dict[str, str] = {}
    if env.get("REBOT_MODEL_KEYS_FILE"):
        keys = json.loads(Path(env["REBOT_MODEL_KEYS_FILE"]).read_text(encoding="utf-8"))
    launcher = shlex.split(env.get("REBOT_LOCAL_LAUNCHER", ""))
    return LocalExecutor(
        client,
        sink,
        MappingSecretSource(keys),
        Path(_required(env, "REBOT_JOBS_DIR")),
        launcher=launcher or None,
        allow_unsafe=env.get("REBOT_LOCAL_UNSAFE") == "1",
    )


def merge_ingress(ingresses: Iterable[Ingress]) -> Ingress:
    """Return one handler per webhook event, calling every executor that asked for it.

    Two executors may want the same event (both Actions-based ones want
    ``workflow_run``); each ignores the deliveries that are not its own. One
    handler's failure does not keep the event from the others.
    """
    wanted: defaultdict[str, list[EventHandler]] = defaultdict(list)
    for ingress in ingresses:
        for event, handler in ingress.items():
            wanted[event].append(handler)

    def fan_out(event: str, handlers: list[EventHandler]) -> EventHandler:
        async def deliver(payload: Mapping[str, Any]) -> None:
            for handler in handlers:
                try:
                    await handler(payload)
                except Exception:
                    logger.exception("a handler for %s failed", event)

        return deliver

    return {event: fan_out(event, handlers) for event, handlers in wanted.items()}


def build_app(env: Mapping[str, str] | None = None, client: GitHubClient | None = None) -> FastAPI:
    """Build the frontend from the environment.

    Args:
        env: The settings; the process environment by default.
        client: Replaces the GitHub client, for tests.

    Raises:
        SettingsError: If a required setting is missing or unsupported.
    """
    env = os.environ if env is None else env
    bot_name = _required(env, "REBOT_BOT_NAME")
    secret = _required(env, "REBOT_WEBHOOK_SECRET")
    login = f"{bot_name.lower()}[bot]"
    if client is None:
        client = AppClient(_required(env, "REBOT_APP_ID"), _private_key(env), login)
    sink = StatusCommentSink(client)
    heavy = heavy_executor(env, client, sink, login)
    workflow = WorkflowExecutor(client, sink, login)
    cancellers = {heavy.name: heavy, workflow.name: workflow}
    executors: dict[Tier, Executor] = {
        Tier.INLINE: InlineExecutor(client, sink, cancellers),
        Tier.HEAVY: heavy,
        Tier.WORKFLOW: workflow,
    }
    try:
        minutes = float(env.get("REBOT_RECOVERY_MINUTES", "10"))
    except ValueError:
        raise SettingsError("REBOT_RECOVERY_MINUTES is not a number") from None
    recovery = Recovery(client, executors.values(), interval=timedelta(minutes=minutes))
    return create_app(
        Pipeline(client, sink, executors, bot_name),
        secret,
        merge_ingress(executor.ingress() for executor in executors.values()),
        recovery.run_forever if minutes > 0 else None,
    )
