"""The GitHub Actions executor: jobs run in a workflow in the target repository.

The frontend dispatches the repository's stub workflow, learns of progress from
``workflow_run`` webhooks and reads the result from an artifact. Runs and
artifacts are both attacker-influenced, so one function decides whether a run
is accepted, for webhooks and for recovery alike. See sections 5 and 6 of
``docs/design.md``.
"""

import io
import logging
import zipfile
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError

from rebot.config import CONFIG_PATH
from rebot.executors.base import ExecutorError, Ingress
from rebot.executors.inline import job_ref
from rebot.frontend.sink import OutcomeSink
from rebot.frontend.status import MarkerError, parse_marker
from rebot.github import GitHubClient, WorkflowUnavailableError
from rebot.models import Job, JobHandle, JobOutcome, JobRef, JobState, OpenJob, Result

logger = logging.getLogger(__name__)

STUB_WORKFLOW_FILE = "rebot.yml"
STUB_WORKFLOW_PATH = f".github/workflows/{STUB_WORKFLOW_FILE}"
RUN_NAME_PREFIX = "rebot "
ARTIFACT_NAME = "rebot-result"
RESULT_MEMBER = "result.json"

# GitHub accepts at most 65,535 characters of inputs in one dispatch.
MAX_INPUT_CHARS = 60_000
# A result is two pieces of Markdown; anything larger is not a result.
MAX_RESULT_BYTES = 1_000_000
MAX_ARTIFACT_BYTES = 2_000_000

# How far back runs are searched for. GitHub can keep a run queued for days.
_RUN_WINDOW = timedelta(days=3)

SETUP_MESSAGE = (
    "The job could not be started in this repository. To set it up:\n\n"
    f"1. Add the stub workflow `{STUB_WORKFLOW_PATH}` and `{CONFIG_PATH}` to the default "
    "branch.\n"
    "1. Add the `REBOT_LLM_API_KEY` secret.\n"
    "1. Make sure the repository's Actions policy allows the rebot reusable workflow "
    "and the actions it uses.\n\n"
    "See the rebot documentation for the stub's contents."
)
TOO_LONG_MESSAGE = "The request is too long to pass to a workflow run. Shorten it and try again."
NO_RESULT_MESSAGE = "The run finished without a usable result. See the run for its logs."
NEVER_STARTED_MESSAGE = "The job was never started. Please run the command again."

_TAG_SEPARATOR = "."


def make_tag(ref: JobRef) -> str:
    """Return the correlation tag the frontend sets when dispatching a job.

    The tag appears in the run's title, which code inside the run cannot
    change, and is the primary key from a run back to its job.
    """
    return _TAG_SEPARATOR.join((ref.job_id, str(ref.issue_number), str(ref.status_comment_id)))


def parse_tag(repo: str, tag: str) -> JobRef | None:
    """Parse a correlation tag, returning ``None`` if it is not well formed."""
    match tag.split(_TAG_SEPARATOR):
        case [job_id, issue, comment] if job_id and issue.isdecimal() and comment.isdecimal():
            return JobRef(
                repo=repo, issue_number=int(issue), status_comment_id=int(comment), job_id=job_id
            )
        case _:
            return None


def job_ref_from_run(run: Mapping[str, Any], repo: str, bot_login: str) -> JobRef | None:
    """Return the job a ``workflow_run`` payload belongs to, if it is acceptable.

    A run is acceptable only if it is a dispatch of the stub workflow started
    by the bot itself. Anyone with write access can dispatch the stub by hand
    with a forged tag, so those runs are rejected here, before any API call.
    The caller must still check the tag against the status comment's marker.

    Args:
        run: The ``workflow_run`` object from a webhook or the REST API.
        repo: ``owner/name`` of the repository the run belongs to.
        bot_login: Login of the App's bot user, for example ``rebot[bot]``.
    """
    actor = run.get("triggering_actor") or {}
    title = run.get("display_title")
    if (
        run.get("path") != STUB_WORKFLOW_PATH
        or run.get("event") != "workflow_dispatch"
        or actor.get("login") != bot_login
        or not isinstance(title, str)
        or not title.startswith(RUN_NAME_PREFIX)
    ):
        return None
    return parse_tag(repo, title.removeprefix(RUN_NAME_PREFIX))


def read_result(archive: bytes) -> Result | None:
    """Read the result from an artifact's zip archive, if it holds a valid one.

    The archive comes from a run that may have executed hostile code, so only
    the one expected member is read, and only up to a fixed size.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
            info = bundle.getinfo(RESULT_MEMBER)
            if info.file_size > MAX_RESULT_BYTES:
                return None
            # Reading stops at the size the archive declares, checked above,
            # so a member that expands further cannot exhaust memory.
            text = bundle.read(info)
        return Result.model_validate_json(text)
    except (zipfile.BadZipFile, KeyError, ValidationError, OSError, ValueError):
        return None


class ActionsExecutor:
    """Runs each job as a ``workflow_dispatch`` run of the target repository's stub."""

    name = "actions"

    def __init__(
        self,
        client: GitHubClient,
        sink: OutcomeSink,
        bot_login: str,
        *,
        grace: timedelta = timedelta(minutes=10),
    ) -> None:
        """Create the executor.

        Args:
            client: GitHub access.
            sink: Where outcomes are reported.
            bot_login: The login the App acts under, ``<slug>[bot]``.
            grace: How long recovery waits for a run to appear before it
                reports a job as never started.
        """
        self._client = client
        self._sink = sink
        self._bot_login = bot_login.lower()
        self._grace = grace

    async def submit(self, job: Job) -> JobHandle:
        """Dispatch the stub workflow for ``job``.

        Raises:
            ExecutorError: If the envelope does not fit in a dispatch or the
                repository is not set up to run the stub.
        """
        inputs = {"job": job.model_dump_json(), "tag": make_tag(job_ref(job))}
        if sum(map(len, inputs.values())) > MAX_INPUT_CHARS:
            raise ExecutorError(TOO_LONG_MESSAGE)
        branch = await self._client.get_default_branch(job.repo)
        try:
            run_id, url = await self._client.dispatch_workflow(
                job.repo, STUB_WORKFLOW_FILE, branch, inputs
            )
        except WorkflowUnavailableError as error:
            raise ExecutorError(SETUP_MESSAGE) from error
        return JobHandle(executor=self.name, external_id=str(run_id), url=url)

    async def cancel(self, job: OpenJob) -> None:
        """Ask GitHub to cancel the job's run, if it has one.

        The run is looked up by job id when its id was never recorded, so a
        job cancelled right after its dispatch does not keep running.
        """
        run_id = job.handle.external_id
        if run_id is None:
            since = job.updated_at - _RUN_WINDOW
            runs = await self._client.list_workflow_runs(job.ref.repo, STUB_WORKFLOW_FILE, since)
            run = self._own_runs(job.ref.repo, runs).get(job.ref.job_id)
            run_id = str(run["id"]) if run is not None else None
        if run_id is not None:
            await self._client.cancel_run(job.ref.repo, int(run_id))

    async def recover(self, open_jobs: Sequence[OpenJob]) -> None:
        """Join open jobs with the stub's recent runs and settle each one.

        A job whose run finished is reported; one whose run is queued or
        running is left alone however old it is; one with no run after the
        grace period is reported as never started. Jobs are matched by the job
        id in the run title, so a dispatch whose run id was never recorded is
        still found.
        """
        by_repo: defaultdict[str, list[OpenJob]] = defaultdict(list)
        for job in open_jobs:
            by_repo[job.ref.repo].append(job)
        now = datetime.now(UTC)
        for repo, jobs in by_repo.items():
            since = min(job.updated_at for job in jobs) - _RUN_WINDOW
            runs = self._own_runs(
                repo, await self._client.list_workflow_runs(repo, STUB_WORKFLOW_FILE, since)
            )
            for job in jobs:
                try:
                    await self._recover_job(job, runs.get(job.ref.job_id), now)
                except Exception:
                    # One job's failure must not leave the others unrecovered.
                    logger.exception("recovering job %s failed", job.ref.job_id)

    async def _recover_job(
        self, job: OpenJob, run: Mapping[str, Any] | None, now: datetime
    ) -> None:
        if run is not None:
            await self._accept(job.ref.repo, run)
        elif now - job.updated_at > self._grace:
            lost = Result(job_id=job.ref.job_id, status="error", summary_md=NEVER_STARTED_MESSAGE)
            await self._sink.report(job.ref, JobOutcome(JobState.FAILED, result=lost))

    async def active_jobs(self, repo: str) -> int:
        """Return how many of the bot's runs in ``owner/name`` have not finished."""
        since = datetime.now(UTC) - _RUN_WINDOW
        runs = await self._client.list_workflow_runs(repo, STUB_WORKFLOW_FILE, since)
        return sum(run.get("status") != "completed" for run in self._own_runs(repo, runs).values())

    def ingress(self) -> Ingress:
        """Ask for ``workflow_run`` events."""
        return {"workflow_run": self._on_workflow_run}

    def _own_runs(
        self, repo: str, runs: Sequence[Mapping[str, Any]]
    ) -> dict[str, Mapping[str, Any]]:
        """Return the acceptable runs by job id, keeping the newest for each job."""
        found: dict[str, Mapping[str, Any]] = {}
        for run in runs:
            ref = job_ref_from_run(run, repo, self._bot_login)
            if ref is not None:
                found.setdefault(ref.job_id, run)
        return found

    async def _on_workflow_run(self, payload: Mapping[str, Any]) -> None:
        await self._accept(payload["repository"]["full_name"], payload["workflow_run"])

    async def _accept(self, repo: str, run: Mapping[str, Any]) -> None:
        """Report what ``run`` says about its job, if the run is acceptable.

        The checks of section 5.4 run in order, so that an unrelated run is
        dropped before any API call. They decide where a result goes; what
        the result says stays untrusted.
        """
        ref = job_ref_from_run(run, repo, self._bot_login)
        status = run.get("status")
        if ref is None or status not in {"in_progress", "completed"}:
            return
        comment = await self._client.get_comment(repo, ref.status_comment_id)
        try:
            marker = parse_marker(comment.body)
        except MarkerError:
            marker = None
        run_id = str(run["id"])
        if (
            marker is None
            or comment.author.lower() != self._bot_login
            or marker.job_id != ref.job_id
            or marker.executor != self.name
            or marker.run_id not in {None, run_id}
        ):
            logger.warning("ignoring run %s in %s: it matches no job", run_id, repo)
            return
        # Every outcome carries the handle, so the run id is recorded by
        # whichever update reaches the comment first.
        handle = JobHandle(executor=self.name, external_id=run_id, url=run.get("html_url"))
        if status == "in_progress":
            await self._sink.report(ref, JobOutcome(JobState.RUNNING, handle=handle))
        elif marker.state.is_terminal:
            return
        elif run.get("conclusion") == "cancelled":
            await self._sink.report(ref, JobOutcome(JobState.CANCELLED, handle=handle))
        else:
            archive = await self._client.download_artifact(
                repo, int(run_id), ARTIFACT_NAME, MAX_ARTIFACT_BYTES
            )
            result = read_result(archive) if archive is not None else None
            if result is None:
                result = Result(job_id=ref.job_id, status="error", summary_md=NO_RESULT_MESSAGE)
            state = JobState.FAILED if result.status == "error" else JobState.DONE
            await self._sink.report(ref, JobOutcome(state, result=result, handle=handle))
