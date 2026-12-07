import asyncio
import sys

import pytest

from rebot.executors.inline import InlineExecutor, job_ref
from rebot.executors.local import (
    CRASH_MESSAGE,
    LOST_MESSAGE,
    UNSAFE_MESSAGE,
    LocalExecutor,
)
from rebot.frontend.pipeline import Pipeline
from rebot.frontend.sink import StatusCommentSink
from rebot.frontend.status import Marker, parse_marker, render_comment
from rebot.github import ConfigFile, PullRequest
from rebot.models import JobHandle, JobState, OpenJob, Result, Tier
from rebot.secrets import MappingSecretSource

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="uses POSIX executables")

KEY = "sk-test-key-0123456789abcdef"
SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]


@pytest.fixture
def make(github, origin, tmp_path):
    """Build a local executor inside a running event loop."""

    def build(**options):
        options.setdefault("allow_unsafe", True)
        return LocalExecutor(
            github,
            StatusCommentSink(github),
            MappingSecretSource({"octo/repo": KEY}),
            tmp_path / "jobs",
            repo_url_template=origin.url,
            **options,
        )

    return build


def status_comment(github, job, origin):
    """Give ``job`` real commits and a queued status comment."""
    marker = Marker(job.id, job.trigger_comment_id, JobState.QUEUED, "local")
    body = render_comment("**rebot** · job", marker)
    comment_id = asyncio.run(github.create_comment(job.repo, job.issue_number, body))
    return origin.job(job, status_comment_id=comment_id)


def test_a_comment_runs_a_tool_job_end_to_end(github, origin, make, payload):
    text = (origin.path / ".github" / "rebot.yml").read_text(encoding="utf-8")
    github.config = ConfigFile(text, origin.config_sha)
    github.pull = PullRequest(origin.head_sha, origin.config_sha)

    async def scenario():
        sink = StatusCommentSink(github)
        local = make()
        executors = {Tier.INLINE: InlineExecutor(github, sink), Tier.HEAVY: local}
        submit = await Pipeline(github, sink, executors, "rebot").handle_issue_comment(
            payload("@rebot lint")
        )
        assert submit is not None
        await submit()
        assert await local.active_jobs("octo/repo") <= 1
        await local.wait()
        assert await local.active_jobs("octo/repo") == 0

    asyncio.run(scenario())
    states = [parse_marker(body).state for body in github.history]
    assert states[0] is JobState.QUEUED
    assert states[-1] is JobState.DONE
    assert states == sorted(states)
    assert "passed (exit code 0)" in github.last
    assert "```text\n1\n```" in github.last


def test_an_agent_job_gets_the_repository_key_and_a_read_token(github, origin, make, job, claude):
    claude.answer("Ship it, @bob.")
    job = status_comment(github, job, origin)

    async def scenario():
        local = make(allow_unsafe=False)
        handle = await local.submit(job)
        assert handle == JobHandle("local", job.id)
        await local.wait()

    asyncio.run(scenario())
    assert parse_marker(github.last).state is JobState.DONE
    assert "Ship it, @\u200bbob." in github.last
    env = claude.call["env"]
    assert env["ANTHROPIC_API_KEY"] == KEY
    assert "REBOT_GITHUB_TOKEN" not in env


def test_repository_code_is_not_run_without_isolation(github, origin, make, job):
    job = status_comment(github, job, origin).model_copy(update={"command": "lint", "args": {}})

    async def scenario():
        local = make(allow_unsafe=False)
        pipeline = Pipeline(github, StatusCommentSink(github), {Tier.HEAVY: local}, "rebot")
        await pipeline._submit(local, job)  # noqa: SLF001 - the step after acknowledgement

    asyncio.run(scenario())
    assert parse_marker(github.last).state is JobState.FAILED
    assert UNSAFE_MESSAGE in github.last


def test_a_launcher_runs_the_worker_and_is_told_the_job_directory(
    github, origin, make, job, tmp_path
):
    job = status_comment(github, job, origin).model_copy(update={"command": "lint", "args": {}})
    wrapper = tmp_path / "launch.py"
    wrapper.write_text(
        "import pathlib, sys\n"
        "from rebot.worker.cli import main\n"
        "pathlib.Path(sys.argv[1], 'launched').write_text(' '.join(sys.argv[2:]))\n"
        "sys.exit(main(sys.argv[2:]))\n",
        encoding="utf-8",
    )

    async def scenario():
        local = make(allow_unsafe=False, launcher=[sys.executable, str(wrapper), "{job_dir}"])
        await local.submit(job)
        await local.wait()

    asyncio.run(scenario())
    # The worker is told which kind of command its environment was built for.
    assert (tmp_path / "jobs" / job.id / "launched").read_text().endswith("--kind tool")
    assert parse_marker(github.last).state is JobState.DONE


def test_a_worker_that_dies_without_a_result_fails_the_job(github, origin, make, job):
    job = status_comment(github, job, origin)

    async def scenario():
        local = make(launcher=[sys.executable, "-c", "raise SystemExit(3)"])
        await local.submit(job)
        await local.wait()

    asyncio.run(scenario())
    assert parse_marker(github.last).state is JobState.FAILED
    assert CRASH_MESSAGE in github.last


def test_a_running_job_can_be_cancelled(github, origin, make, job):
    job = status_comment(github, job, origin)

    async def scenario():
        local = make(launcher=SLEEP)
        handle = await local.submit(job)
        assert await local.active_jobs("octo/repo") == 1
        assert await local.active_jobs("octo/other") == 0
        opened = OpenJob(job_ref(job), JobState.RUNNING, handle, 1, job.created_at)
        await local.cancel(opened)
        assert await local.active_jobs("octo/repo") == 0
        await local.cancel(opened)
        assert local.ingress() == {}

    asyncio.run(scenario())
    assert not parse_marker(github.last).state.is_terminal


def test_recovery_reports_finished_and_lost_jobs_and_leaves_running_ones(
    github, origin, make, job, tmp_path
):
    def open_job(job_id):
        copy = status_comment(github, job.model_copy(update={"id": job_id}), origin)
        updated_at = github.comments[copy.status_comment_id].updated_at
        opened = OpenJob(job_ref(copy), JobState.QUEUED, JobHandle("local", job_id), 1, updated_at)
        return copy, opened

    finished, finished_open = open_job("finished")
    lost, lost_open = open_job("lost")
    running, running_open = open_job("running")
    result = Result(job_id="finished", status="failure", summary_md="Lint found problems.")
    finished_dir = tmp_path / "jobs" / "finished"
    finished_dir.mkdir(parents=True)
    (finished_dir / "result.json").write_text(result.model_dump_json(), encoding="utf-8")

    async def scenario():
        local = make(launcher=SLEEP)
        await local.submit(running)
        await asyncio.sleep(0)
        await local.recover([finished_open, lost_open, running_open])
        await local.cancel(running_open)

    asyncio.run(scenario())
    bodies = {
        copy.id: github.comments[copy.status_comment_id].body for copy in (finished, lost, running)
    }
    assert parse_marker(bodies["finished"]).state is JobState.DONE
    assert "Lint found problems." in bodies["finished"]
    assert parse_marker(bodies["lost"]).state is JobState.FAILED
    assert LOST_MESSAGE in bodies["lost"]
    assert not parse_marker(bodies["running"]).state.is_terminal
