"""The inline executor: quick commands answered inside the frontend process."""

from collections.abc import Mapping, Sequence

from rebot.commands import REGISTRY
from rebot.config import ConfigError, parse_config
from rebot.executors.base import Executor, Ingress
from rebot.frontend.sink import OutcomeSink
from rebot.frontend.status import Marker, MarkerError, comment_header, parse_marker
from rebot.github import Comment, GitHubClient
from rebot.models import Job, JobHandle, JobOutcome, JobRef, JobState, OpenJob, Result

NOTHING_TO_CANCEL_MESSAGE = "There is no unfinished job to cancel here."
RESTART_MESSAGE = "The bot restarted before this command finished. Please run it again."


def job_ref(job: Job) -> JobRef:
    """Return the reference to ``job``'s status comment."""
    return JobRef(
        repo=job.repo,
        issue_number=job.issue_number,
        status_comment_id=job.status_comment_id,
        job_id=job.id,
    )


class InlineExecutor:
    """Runs ``help``, ``status`` and ``cancel`` directly and reports at once."""

    name = "inline"

    def __init__(
        self,
        client: GitHubClient,
        sink: OutcomeSink,
        cancellers: Mapping[str, Executor] | None = None,
    ) -> None:
        """Create the executor.

        Args:
            client: GitHub access, for reading.
            sink: Where outcomes are reported.
            cancellers: The executors whose jobs ``cancel`` may stop, by name.
        """
        self._client = client
        self._sink = sink
        self._cancellers = dict(cancellers or {})

    async def submit(self, job: Job) -> JobHandle:
        """Run ``job``'s command and report its result before returning."""
        handlers = {"help": self._help, "status": self._status, "cancel": self._cancel}
        summary = await handlers[job.command](job)
        result = Result(job_id=job.id, status="success", summary_md=summary)
        await self._sink.report(job_ref(job), JobOutcome(JobState.DONE, result=result))
        return JobHandle(executor=self.name)

    async def cancel(self, job: OpenJob) -> None:
        """Do nothing: an inline job has finished by the time anyone can name it."""

    def ingress(self) -> Ingress:
        """Return nothing: inline jobs report before `submit` returns."""
        return {}

    async def recover(self, open_jobs: Sequence[OpenJob]) -> None:
        """Fail open inline jobs; they do not survive a restart."""
        for job in open_jobs:
            result = Result(job_id=job.ref.job_id, status="error", summary_md=RESTART_MESSAGE)
            await self._sink.report(job.ref, JobOutcome(JobState.FAILED, result=result))

    async def active_jobs(self, repo: str) -> int:  # noqa: ARG002
        """Return zero: inline jobs finish within ``submit``."""
        return 0

    async def _help(self, job: Job) -> str:
        file = await self._client.get_config(job.repo)
        try:
            config = parse_config(file.text) if file else None
        except ConfigError:
            config = None
        lines = [
            f"- `{spec.name}`: {spec.summary}"
            for spec in REGISTRY.values()
            if config is None or config.command(spec.name).enabled
        ]
        if config is not None and config.command("run").enabled:
            lines += [
                f"- `run {name}`: {workflow.summary}" for name, workflow in config.workflows.items()
            ]
        return "Commands:\n\n" + "\n".join(lines)

    async def _status(self, job: Job) -> str:
        lines = []
        for comment in await self._client.list_bot_comments(job.repo, job.issue_number):
            try:
                marker = parse_marker(comment.body)
            except MarkerError:
                continue
            if marker.job_id != job.id and not marker.state.is_terminal:
                header = comment_header(comment.body)
                lines.append(f"- {header} ({marker.state.name.lower()}, job `{marker.job_id}`)")
        return "Running jobs:\n\n" + "\n".join(lines) if lines else "No jobs are running here."

    async def _cancel(self, job: Job) -> str:
        """Stop the named job, or the newest unfinished one on the same issue."""
        wanted: str | None = job.args.get("job_id")
        target: tuple[Comment, Marker] | None = None
        for comment in await self._client.list_bot_comments(job.repo, job.issue_number):
            try:
                marker = parse_marker(comment.body)
            except MarkerError:
                continue
            if marker.job_id == job.id or marker.state.is_terminal:
                continue
            if wanted is None or marker.job_id.startswith(wanted):
                target = comment, marker
        if target is None:
            return NOTHING_TO_CANCEL_MESSAGE
        comment, marker = target
        executor = self._cancellers.get(marker.executor)
        if executor is None:
            return f"Job `{marker.job_id}` cannot be cancelled by this deployment."
        ref = JobRef(job.repo, job.issue_number, comment.id, marker.job_id)
        handle = JobHandle(marker.executor, marker.run_id, marker.url)
        opened = OpenJob(ref, marker.state, handle, marker.attempt, comment.updated_at)
        await executor.cancel(opened)
        await self._sink.report(ref, JobOutcome(JobState.CANCELLED))
        return f"Cancelled job `{marker.job_id}`."
