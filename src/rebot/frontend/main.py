"""Builds the deployed application from environment variables.

Run it with ``uvicorn --factory rebot.frontend.main:build_app``. See
``docs/running.md`` for the variables.
"""

import json
import os
import shlex
from collections.abc import Mapping
from datetime import timedelta
from pathlib import Path

from fastapi import FastAPI

from rebot.executors import Executor
from rebot.executors.actions import ActionsExecutor
from rebot.executors.inline import InlineExecutor
from rebot.executors.local import LocalExecutor
from rebot.executors.unavailable import UnavailableExecutor
from rebot.frontend.app import create_app
from rebot.frontend.pipeline import Pipeline
from rebot.frontend.recovery import Recovery
from rebot.frontend.sink import OutcomeSink, StatusCommentSink
from rebot.github import AppClient, GitHubClient
from rebot.models import Tier
from rebot.secrets import MappingSecretSource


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
    executors: dict[Tier, Executor] = {
        Tier.INLINE: InlineExecutor(client, sink, {heavy.name: heavy}),
        Tier.HEAVY: heavy,
    }
    try:
        minutes = float(env.get("REBOT_RECOVERY_MINUTES", "10"))
    except ValueError:
        raise SettingsError("REBOT_RECOVERY_MINUTES is not a number") from None
    recovery = Recovery(client, executors.values(), interval=timedelta(minutes=minutes))
    ingress = {
        event: handler
        for executor in executors.values()
        for event, handler in executor.ingress().items()
    }
    return create_app(
        Pipeline(client, sink, executors, bot_name),
        secret,
        ingress,
        recovery.run_forever if minutes > 0 else None,
    )
