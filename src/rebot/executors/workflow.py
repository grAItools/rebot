"""The workflow executor: ``run`` starts one of the repository's own workflows.

rebot's worker takes no part in these jobs. The executor dispatches a workflow
the repository listed in its configuration, follows the run through
``workflow_run`` webhooks and reports how it ended, in fixed words. The run id
GitHub returns for the dispatch is the only link between a run and its job.
See section 5.5 of ``docs/design.md``.
"""

import json
import logging
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from rebot.config import CONFIG_PATH
from rebot.executors.base import ExecutorError, Ingress
from rebot.executors.inline import job_ref
from rebot.frontend.sink import OutcomeSink
from rebot.frontend.status import MarkerError, parse_marker
from rebot.github import GitHubClient, WorkflowUnavailableError
from rebot.models import Job, JobHandle, JobOutcome, JobRef, JobState, OpenJob, Result

logger = logging.getLogger(__name__)

INPUT_NAME = "rebot"
"""The one ``workflow_dispatch`` input a listed workflow must declare."""

SUCCESS_MESSAGE = "The workflow finished successfully."
FAILURE_MESSAGE = "The workflow did not succeed. See the run for its logs."
# Sentences for the conclusions worth telling apart; nothing a run says is repeated.
_CONCLUSIONS = {
    "success": SUCCESS_MESSAGE,
    "timed_out": "The workflow timed out. See the run for its logs.",
    "startup_failure": "The workflow could not start. See the run for the reason.",
}
LOST_MESSAGE = (
    "The bot lost track of this run before recording it. If it was started, it is in the "
    "repository's Actions tab. It was not started again."
)
GONE_MESSAGE = "The run no longer exists."


def unavailable_message(file: str) -> str:
    """Return the reply for a workflow GitHub refused to start."""
    return (
        f"The workflow `{file}` could not be started. Check that "
        f"`.github/workflows/{file}` exists on the default branch, is enabled, and has an "
        f"`on: workflow_dispatch` trigger that declares one input called `{INPUT_NAME}`. "
        f"The file name comes from `{CONFIG_PATH}`."
    )


def dispatch_input(job: Job) -> str:
    """Return the JSON a started workflow receives in its ``rebot`` input.

    It holds only values the frontend produced or read from GitHub's API;
    nothing from the comment's text beyond the validated workflow name.
    """
    return json.dumps(
        {
            "version": 1,
            "name": job.args["name"],
            "job_id": job.id,
            "issue_number": job.issue_number,
            "is_pull_request": job.is_pull_request,
            "head_sha": job.head_sha,
            "base_sha": job.base_sha,
            "requester": job.requester,
        }
    )


class WorkflowExecutor:
    """Starts a workflow the repository listed and reports the run's conclusion."""

    name = "workflow"

    def __init__(
        self,
        client: GitHubClient,
        sink: OutcomeSink,
        bot_login: str,
        *,
        grace: timedelta = timedelta(minutes=10),
        max_tracked: int = 1000,
    ) -> None:
        """Create the executor.

        Args:
            client: GitHub access.
            sink: Where outcomes are reported.
            bot_login: The login the App acts under, ``<slug>[bot]``.
            grace: How long recovery waits before it gives up on a job whose
                run id was never recorded.
            max_tracked: How many unfinished runs are remembered for webhooks.
                Older ones are still settled by recovery.
        """
        self._client = client
        self._sink = sink
        self._bot_login = bot_login.lower()
        self._grace = grace
        self._max_tracked = max_tracked
        # Runs this process dispatched. It lets a webhook for any other run be
        # dropped without an API call; recovery does not depend on it.
        self._tracked: OrderedDict[str, JobRef] = OrderedDict()

    async def submit(self, job: Job) -> JobHandle:
        """Dispatch the listed workflow on the default branch.

        The run id is written to the status comment before the run is
        tracked, so a webhook is only ever matched against a marker that
        already names its run.

        Raises:
            ExecutorError: If GitHub refuses to start the workflow.
        """
        file: str = job.args["file"]
        branch = await self._client.get_default_branch(job.repo)
        try:
            run_id, url = await self._client.dispatch_workflow(
                job.repo, file, branch, {INPUT_NAME: dispatch_input(job)}
            )
        except WorkflowUnavailableError as error:
            raise ExecutorError(unavailable_message(file)) from error
        handle = JobHandle(executor=self.name, external_id=str(run_id), url=url)
        ref = job_ref(job)
        try:
            await self._sink.report(ref, JobOutcome(JobState.QUEUED, handle=handle))
        except Exception:
            # The run exists. The caller records the handle again; failing here
            # would report a started workflow as one that could not be started.
            logger.exception("recording run %s for job %s failed", run_id, job.id)
        self._tracked[str(run_id)] = ref
        while len(self._tracked) > self._max_tracked:
            self._tracked.popitem(last=False)
        return handle

    async def cancel(self, job: OpenJob) -> None:
        """Ask GitHub to cancel the job's run, if its id is known."""
        if job.handle.external_id is not None:
            await self._client.cancel_run(job.ref.repo, int(job.handle.external_id))

    async def recover(self, open_jobs: Sequence[OpenJob]) -> None:
        """Settle each open job from the run its status comment names.

        A job with no recorded run is failed after the grace period. It is
        never dispatched again: the workflow may have side effects.
        """
        now = datetime.now(UTC)
        for job in open_jobs:
            try:
                await self._recover_job(job, now)
            except Exception:
                # One job's failure must not leave the others unrecovered.
                logger.exception("recovering job %s failed", job.ref.job_id)

    async def _recover_job(self, job: OpenJob, now: datetime) -> None:
        ref, run_id = job.ref, job.handle.external_id
        if run_id is None:
            if now - job.updated_at > self._grace:
                await self._fail(ref, LOST_MESSAGE)
            return
        run = await self._client.get_run(ref.repo, int(run_id))
        if run is None:
            await self._fail(ref, GONE_MESSAGE)
        elif self._is_ours(run):
            await self._settle(ref, run)

    async def _fail(self, ref: JobRef, message: str) -> None:
        result = Result(job_id=ref.job_id, status="error", summary_md=message)
        await self._sink.report(ref, JobOutcome(JobState.FAILED, result=result))

    async def active_jobs(self, repo: str) -> int:  # noqa: ARG002
        """Return zero: the repository's own workflows are outside the job cap."""
        return 0

    def ingress(self) -> Ingress:
        """Ask for ``workflow_run`` events."""
        return {"workflow_run": self._on_workflow_run}

    def _is_ours(self, run: Mapping[str, Any]) -> bool:
        actor = run.get("triggering_actor") or {}
        return (
            run.get("event") == "workflow_dispatch"
            and str(actor.get("login", "")).lower() == self._bot_login
        )

    async def _on_workflow_run(self, payload: Mapping[str, Any]) -> None:
        """Handle a webhook, dropping any run this process did not dispatch.

        Every workflow run of every installed repository arrives here, so
        the checks before the first API call use the payload alone.
        """
        run = payload["workflow_run"]
        ref = self._tracked.get(str(run.get("id")))
        if ref is None or ref.repo != payload["repository"]["full_name"] or not self._is_ours(run):
            return
        await self._settle(ref, run)

    async def _settle(self, ref: JobRef, run: Mapping[str, Any]) -> None:
        """Report what ``run`` says about the job at ``ref``.

        The status comment must be the App's and its marker must name exactly
        this job, this executor and this run.
        """
        status = run.get("status")
        if status not in {"in_progress", "completed"}:
            return
        run_id = str(run["id"])
        comment = await self._client.get_comment(ref.repo, ref.status_comment_id)
        try:
            marker = parse_marker(comment.body)
        except MarkerError:
            marker = None
        if (
            marker is None
            or comment.author.lower() != self._bot_login
            or marker.job_id != ref.job_id
            or marker.executor != self.name
            or marker.run_id != run_id
        ):
            logger.warning("ignoring run %s in %s: it matches no job", run_id, ref.repo)
            return
        if status == "in_progress":
            await self._sink.report(ref, JobOutcome(JobState.RUNNING))
            return
        self._tracked.pop(run_id, None)
        conclusion = run.get("conclusion")
        if marker.state.is_terminal:
            return
        if conclusion == "cancelled":
            await self._sink.report(ref, JobOutcome(JobState.CANCELLED))
            return
        succeeded = conclusion == "success"
        result = Result(
            job_id=ref.job_id,
            status="success" if succeeded else "failure",
            summary_md=_CONCLUSIONS.get(str(conclusion), FAILURE_MESSAGE),
        )
        state = JobState.DONE if succeeded else JobState.FAILED
        await self._sink.report(ref, JobOutcome(state, result=result))
