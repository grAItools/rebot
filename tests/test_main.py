import asyncio
import json

import pytest

from rebot.executors.actions import ActionsExecutor
from rebot.executors.base import ExecutorError, Ingress
from rebot.executors.inline import job_ref
from rebot.executors.local import LocalExecutor
from rebot.executors.unavailable import UNAVAILABLE_MESSAGE, UnavailableExecutor
from rebot.frontend.main import SettingsError, build_app, heavy_executor, merge_ingress
from rebot.frontend.sink import StatusCommentSink
from rebot.models import JobHandle, JobState, OpenJob

BASE = {"REBOT_BOT_NAME": "rebot", "REBOT_WEBHOOK_SECRET": "s"}
BOT = "rebot[bot]"


def routes(app):
    return {route.path for route in app.routes}


def test_the_application_is_built_from_the_environment(github, monkeypatch):
    assert "/webhook" in routes(build_app(BASE, github))
    for name, value in BASE.items():
        monkeypatch.setenv(name, value)
    assert "/webhook" in routes(build_app(client=github))


def test_the_app_credentials_come_from_the_environment_or_a_file(tmp_path):
    with pytest.raises(SettingsError, match="REBOT_APP_ID"):
        build_app(BASE)
    with pytest.raises(SettingsError, match="REBOT_PRIVATE_KEY_FILE"):
        build_app(BASE | {"REBOT_APP_ID": "1"})
    key_file = tmp_path / "key.pem"
    key_file.write_text("not checked until first use", encoding="utf-8")
    assert build_app(BASE | {"REBOT_APP_ID": "1", "REBOT_PRIVATE_KEY_FILE": str(key_file)})
    assert build_app(BASE | {"REBOT_APP_ID": "1", "REBOT_PRIVATE_KEY": "inline"})


@pytest.mark.parametrize("missing", sorted(BASE))
def test_missing_settings_are_named(github, missing):
    env = {name: value for name, value in BASE.items() if name != missing}
    with pytest.raises(SettingsError, match=missing):
        build_app(env, github)


def test_heavy_commands_are_refused_when_no_executor_is_configured(github, job):
    executor = heavy_executor({}, github, StatusCommentSink(github), BOT)
    assert isinstance(executor, UnavailableExecutor)
    with pytest.raises(ExecutorError, match=UNAVAILABLE_MESSAGE):
        asyncio.run(executor.submit(job))
    opened = OpenJob(job_ref(job), JobState.QUEUED, JobHandle("none"), 1, job.created_at)
    asyncio.run(executor.cancel(opened))
    assert executor.ingress() == {}
    asyncio.run(executor.recover([]))
    assert asyncio.run(executor.active_jobs(job.repo)) == 0


def test_the_local_executor_is_configured_from_the_environment(github, tmp_path):
    sink = StatusCommentSink(github)
    keys = tmp_path / "keys.json"
    keys.write_text(json.dumps({"octo/repo": "k"}), encoding="utf-8")
    env = {
        "REBOT_EXECUTOR_HEAVY": "local",
        "REBOT_JOBS_DIR": str(tmp_path / "jobs"),
        "REBOT_MODEL_KEYS_FILE": str(keys),
        "REBOT_LOCAL_LAUNCHER": "docker run --rm 'my image'",
    }
    assert isinstance(heavy_executor(env, github, sink, BOT), LocalExecutor)
    assert isinstance(
        heavy_executor({**env, "REBOT_MODEL_KEYS_FILE": ""}, github, sink, BOT), LocalExecutor
    )
    with pytest.raises(SettingsError, match="REBOT_JOBS_DIR"):
        heavy_executor({"REBOT_EXECUTOR_HEAVY": "local"}, github, sink, BOT)
    with pytest.raises(SettingsError, match="not supported"):
        heavy_executor({"REBOT_EXECUTOR_HEAVY": "remote"}, github, sink, BOT)


def test_the_actions_executor_is_selected_and_receives_workflow_runs(github):
    sink = StatusCommentSink(github)
    executor = heavy_executor({"REBOT_EXECUTOR_HEAVY": "actions"}, github, sink, BOT)
    assert isinstance(executor, ActionsExecutor)
    assert "/webhook" in routes(build_app(BASE | {"REBOT_EXECUTOR_HEAVY": "actions"}, github))


def test_every_executor_that_wants_an_event_receives_it(caplog):
    received: list[str] = []

    class Wants:
        def __init__(self, label, events, *, fails=False):
            self._label, self._events, self._fails = label, events, fails

        def ingress(self) -> Ingress:
            return dict.fromkeys(self._events, self._handle)

        async def _handle(self, payload):
            if self._fails:
                raise RuntimeError("boom")
            received.append(f"{self._label}:{payload['n']}")

    merged = merge_ingress(
        [
            Wants("broken", ["workflow_run"], fails=True).ingress(),
            Wants("actions", ["workflow_run"]).ingress(),
            Wants("workflow", ["workflow_run", "other"]).ingress(),
            Wants("inline", []).ingress(),
        ]
    )
    assert set(merged) == {"workflow_run", "other"}

    async def deliver() -> None:
        await merged["workflow_run"]({"n": 1})
        await merged["other"]({"n": 2})

    asyncio.run(deliver())
    assert received == ["actions:1", "workflow:1", "workflow:2"]
    assert "a handler for workflow_run failed" in caplog.text


def test_run_is_available_whatever_runs_the_heavy_commands(github):
    for heavy in ("", "actions"):
        app = build_app(BASE | {"REBOT_EXECUTOR_HEAVY": heavy}, github)
        assert "/webhook" in routes(app)


def test_the_recovery_interval_is_a_setting(github):
    assert build_app(BASE | {"REBOT_RECOVERY_MINUTES": "0"}, github)
    assert build_app(BASE | {"REBOT_RECOVERY_MINUTES": "2.5"}, github)
    with pytest.raises(SettingsError, match="REBOT_RECOVERY_MINUTES"):
        build_app(BASE | {"REBOT_RECOVERY_MINUTES": "often"}, github)
