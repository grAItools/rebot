"""The local executor: workers run on the frontend's own host.

Used for single-host deployments, for development and for end-to-end tests
without GitHub Actions. See sections 4.7 and 9.2 of ``docs/design.md``.
"""

import asyncio
import contextlib
import logging
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from rebot.commands import REGISTRY
from rebot.executors.base import ExecutorError, Ingress
from rebot.executors.inline import job_ref
from rebot.frontend.sink import OutcomeSink
from rebot.github import GitHubClient
from rebot.models import Job, JobHandle, JobOutcome, JobRef, JobState, OpenJob, Result
from rebot.policy import TokenScope, policy_for
from rebot.secrets import SecretSource
from rebot.worker.cli import KEY_VARIABLE, TOKEN_VARIABLE

logger = logging.getLogger(__name__)

UNSAFE_MESSAGE = (
    "This deployment runs jobs without isolation and refuses commands that execute "
    "repository code. An administrator must configure a container launcher."
)
CRASH_MESSAGE = "The job stopped without producing a result."
LOST_MESSAGE = "The job was lost when the bot restarted. Please run the command again."

# The worker never inherits the frontend's environment, which holds the App's
# private key. It gets these variables and the two it is explicitly given.
_INHERITED = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "COMSPEC", "PATHEXT")

_RESULT_FILE = "result.json"


@dataclass
class _Running:
    repo: str
    process: asyncio.subprocess.Process
    task: asyncio.Task[None]


class LocalExecutor:
    """Runs each job's worker as a subprocess or through a container launcher."""

    name = "local"

    def __init__(  # noqa: PLR0913 - deployment settings, all named at the call site
        self,
        client: GitHubClient,
        sink: OutcomeSink,
        secrets: SecretSource,
        jobs_dir: Path,
        *,
        launcher: Sequence[str] | None = None,
        allow_unsafe: bool = False,
        repo_url_template: str = "https://github.com/{repo}.git",
    ) -> None:
        """Create the executor.

        Args:
            client: Used to mint each job's read-only token.
            sink: Where outcomes are reported.
            secrets: Source of per-repository model keys.
            jobs_dir: Directory holding one subdirectory per job.
            launcher: Command prefix that runs the worker in isolation, for
                example a ``docker run`` invocation. ``{job_dir}`` in any
                argument is replaced with the job's directory, which the
                launcher must make available at the same path. Without a
                launcher the worker runs as a plain subprocess.
            allow_unsafe: Allow commands that execute repository code without
                a launcher. For development and tests only.
            repo_url_template: Where workers fetch repositories from;
                ``{repo}`` is replaced with ``owner/name``.
        """
        self._client = client
        self._sink = sink
        self._secrets = secrets
        self._jobs_dir = jobs_dir
        self._launcher = list(launcher) if launcher else None
        self._allow_unsafe = allow_unsafe
        self._repo_url_template = repo_url_template
        self._running: dict[str, _Running] = {}

    async def submit(self, job: Job) -> JobHandle:
        """Start a worker for ``job``.

        Raises:
            ExecutorError: If the job would run repository code without
                isolation and that has not been explicitly allowed.
        """
        kind = REGISTRY[job.command].kind
        assert kind is not None, "only heavy commands reach the local executor"
        policy = policy_for(kind)
        if policy.runs_repo_code and self._launcher is None and not self._allow_unsafe:
            raise ExecutorError(UNSAFE_MESSAGE)

        job_dir = (self._jobs_dir / job.id).resolve()
        job_dir.mkdir(parents=True)
        job_file = job_dir / "job.json"
        job_file.write_text(job.model_dump_json(), encoding="utf-8")

        env = {name: os.environ[name] for name in _INHERITED if name in os.environ}
        if policy.github_token is TokenScope.READ_ONLY:
            env[TOKEN_VARIABLE] = await self._client.mint_read_token(job.repo)
        key = self._secrets.model_key(job.repo) if policy.receives_model_key else None
        if key:
            env[KEY_VARIABLE] = key

        prefix = (
            [part.replace("{job_dir}", str(job_dir)) for part in self._launcher]
            if self._launcher
            else [sys.executable, "-m", "rebot.worker"]
        )
        process = await asyncio.create_subprocess_exec(
            *prefix,
            "--job",
            f"@{job_file}",
            "--result",
            str(job_dir / _RESULT_FILE),
            "--workspace",
            str(job_dir / "work"),
            "--repo-url",
            self._repo_url_template.replace("{repo}", job.repo),
            # The environment above was built for this kind; the worker
            # refuses a job of another kind, so a tool command can never run
            # where the model key is.
            "--kind",
            kind.value,
            env=env,
            cwd=job_dir,
        )
        ref = job_ref(job)
        task = asyncio.create_task(self._watch(ref, job_dir, process))
        self._running[job.id] = _Running(job.repo, process, task)
        return JobHandle(executor=self.name, external_id=job.id)

    async def _watch(self, ref: JobRef, job_dir: Path, process: asyncio.subprocess.Process) -> None:
        """Report a job as running, wait for its worker, then report the outcome."""
        try:
            await self._sink.report(ref, JobOutcome(JobState.RUNNING))
            await process.wait()
            await self._sink.report(ref, _outcome(ref.job_id, job_dir))
        finally:
            self._running.pop(ref.job_id, None)

    async def wait(self) -> None:
        """Wait until every job started so far has been reported."""
        tasks = [running.task for running in self._running.values()]
        await asyncio.gather(*tasks, return_exceptions=True)

    async def cancel(self, job: OpenJob) -> None:
        """Kill the job's worker, if it is still running."""
        running = self._running.get(job.ref.job_id)
        if running is None:
            return
        running.task.cancel()
        with contextlib.suppress(ProcessLookupError):
            running.process.kill()
        await running.process.wait()
        self._running.pop(job.ref.job_id, None)

    async def recover(self, open_jobs: Sequence[OpenJob]) -> None:
        """Report jobs that finished or were lost while nothing was watching."""
        for job in open_jobs:
            if job.ref.job_id in self._running:
                continue
            job_dir = self._jobs_dir / job.ref.job_id
            outcome = _outcome(job.ref.job_id, job_dir)
            if outcome.result is not None and outcome.result.summary_md == CRASH_MESSAGE:
                lost = Result(job_id=job.ref.job_id, status="error", summary_md=LOST_MESSAGE)
                outcome = JobOutcome(JobState.FAILED, result=lost)
            await self._sink.report(job.ref, outcome)

    async def active_jobs(self, repo: str) -> int:
        """Return how many workers are running for ``owner/name``."""
        return sum(running.repo == repo for running in self._running.values())

    def ingress(self) -> Ingress:
        """Return nothing: the executor waits for its own workers."""
        return {}


def _outcome(job_id: str, job_dir: Path) -> JobOutcome:
    """Read a finished worker's result file, or describe its absence."""
    try:
        text = (job_dir / _RESULT_FILE).read_text(encoding="utf-8")
        result = Result.model_validate_json(text)
    except (OSError, ValidationError):
        result = Result(job_id=job_id, status="error", summary_md=CRASH_MESSAGE)
    state = JobState.FAILED if result.status == "error" else JobState.DONE
    return JobOutcome(state, result=result)
