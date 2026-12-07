"""From a comment webhook to an acknowledged, submitted job.

See section 4.4 of ``docs/design.md``. The order of the steps is part of the
security model: nothing is posted until the commenter's role has been checked.
"""

import asyncio
import functools
import logging
import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from rebot.commands import REGISTRY, CommandSpec, UsageError
from rebot.commands.registry import Args
from rebot.config import CONFIG_PATH, ConfigError, RepoConfig, parse_config
from rebot.executors import Executor, ExecutorError
from rebot.executors.inline import job_ref
from rebot.frontend.sanitize import sanitize_result
from rebot.frontend.sink import OutcomeSink
from rebot.frontend.status import Marker, MarkerError, parse_marker, render_comment
from rebot.github import ConfigFile, GitHubClient
from rebot.grammar import find_mention
from rebot.models import Job, JobOutcome, JobState, Kind, Result, Tier
from rebot.roles import REPLY_FLOOR, Role

logger = logging.getLogger(__name__)

REACTION_SEEN = "eyes"
REACTION_DENIED = "-1"

SETUP_MESSAGE = (
    f"This repository is not set up for rebot yet: add `{CONFIG_PATH}` to the default "
    "branch. See the rebot documentation for the file's format."
)
# Limits on the pull request text an agent job carries. The envelope travels as
# one workflow input, so a long description must not crowd out the rest of it.
MAX_PR_TITLE_CHARS = 300
MAX_PR_BODY_CHARS = 10_000
TRUNCATED_NOTE = "\n[shortened by rebot]"

BUSY_MESSAGE = "This repository is at its limit of running jobs. Try again when one finishes."

type Submit = Callable[[], Awaitable[None]]


class _RejectedError(Exception):
    """The command will not run; the message is the reply to post."""


@dataclass(frozen=True)
class _Request:
    repo: str
    issue_number: int
    is_pull_request: bool
    installation_id: int
    comment_id: int
    commenter: str


@dataclass(frozen=True)
class _Accepted:
    """A request that resolved to a runnable command."""

    spec: CommandSpec
    args: Args
    file: ConfigFile
    config: RepoConfig
    min_role: Role
    """The role the commenter needs; for ``run`` it is the workflow's."""


def _request_from(payload: Mapping[str, Any], bot_name: str) -> tuple[_Request, str, str] | None:
    """Extract the request, command word and argument text from a delivery.

    Returns ``None`` for deliveries that are not a new human comment
    addressing the bot.
    """
    comment, sender = payload["comment"], payload["sender"]
    if payload["action"] != "created" or sender["type"] == "Bot":
        return None
    mention = find_mention(comment["body"] or "", bot_name)
    if mention is None:
        return None
    request = _Request(
        repo=payload["repository"]["full_name"],
        issue_number=payload["issue"]["number"],
        is_pull_request="pull_request" in payload["issue"],
        installation_id=payload["installation"]["id"],
        comment_id=comment["id"],
        commenter=sender["login"],
    )
    return request, mention.command, mention.arg_text


def _plain(text: str, limit: int) -> str:
    """Prepare a pull request's title or description for the job envelope.

    Control characters other than newline and tab are dropped, so that the
    text at most doubles in length when the envelope is written as JSON, and
    the text is cut to ``limit`` characters.
    """
    kept = "".join(
        char for char in text.replace("\r\n", "\n") if char in "\n\t" or char.isprintable()
    )
    return kept if len(kept) <= limit else kept[:limit] + TRUNCATED_NOTE


def _one_line(text: str) -> str:
    """Make untrusted text safe for the status comment's single header paragraph."""
    return sanitize_result(" ".join(text.split()))


class Pipeline:
    """Turns ``issue_comment`` webhooks into acknowledged jobs."""

    def __init__(
        self,
        client: GitHubClient,
        sink: OutcomeSink,
        executors: Mapping[Tier, Executor],
        bot_name: str,
    ) -> None:
        """Create the pipeline.

        Args:
            client: GitHub access.
            sink: Where submit failures are reported.
            executors: The executor that handles each tier.
            bot_name: The mention name, without ``@``.
        """
        self._client = client
        self._sink = sink
        self._executors = executors
        self._bot_name = bot_name
        self._ack_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def handle_issue_comment(self, payload: Mapping[str, Any]) -> Submit | None:
        """Process one ``issue_comment`` delivery up to the acknowledgement.

        Everything the user sees immediately happens before this returns, so
        the caller can answer GitHub afterwards and still be well inside the
        delivery timeout.

        Args:
            payload: The webhook payload.

        Returns:
            A coroutine function that submits the job, to be run after the
            webhook has been answered; ``None`` when there is nothing to run.
        """
        found = _request_from(payload, self._bot_name)
        if found is None:
            return None
        request, command, arg_text = found

        # Decide what the request is before deciding whether to answer it: a
        # rejection is only posted once the commenter's role allows a reply.
        accepted: _Accepted | None = None
        rejection = ""
        try:
            accepted = await self._interpret(request, command, arg_text)
        except _RejectedError as error:
            rejection = str(error)

        role = await self._client.get_role(request.repo, request.commenter)
        required = accepted.min_role if accepted else REPLY_FLOOR
        if role < max(required, REPLY_FLOOR):
            await self._client.add_reaction(request.repo, request.comment_id, REACTION_DENIED)
            return None
        if accepted is None:
            await self._client.create_comment(request.repo, request.issue_number, rejection)
            return None

        executor = self._executors[accepted.spec.tier]
        if accepted.spec.tier is Tier.HEAVY:
            active = await executor.active_jobs(request.repo)
            if active >= accepted.config.limits.max_concurrent_jobs:
                await self._client.create_comment(request.repo, request.issue_number, BUSY_MESSAGE)
                return None

        job = await self._acknowledge(request, accepted, executor.name)
        if job is None:
            return None
        # A partial, not a lambda: the web framework must be able to see that
        # the callable is a coroutine function, or it would never be awaited.
        return functools.partial(self._submit, executor, job)

    async def _interpret(self, request: _Request, command: str, arg_text: str) -> _Accepted:
        """Resolve a mention to a runnable command, or raise ``_RejectedError``."""
        spec = REGISTRY.get(command)
        if spec is None:
            names = ", ".join(f"`{name}`" for name in REGISTRY)
            raise _RejectedError(f"Unknown command. Available commands: {names}.")
        try:
            args = spec.parse_args(arg_text)
        except UsageError as error:
            raise _RejectedError(str(error)) from error
        if spec.pr_only and not request.is_pull_request:
            raise _RejectedError(f"`{spec.name}` only works on pull requests.")
        file = await self._client.get_config(request.repo)
        if file is None:
            raise _RejectedError(SETUP_MESSAGE)
        try:
            config = parse_config(file.text)
        except ConfigError as error:
            raise _RejectedError(str(error)) from error
        settings = config.command(spec.name)
        if not settings.enabled:
            raise _RejectedError(f"`{spec.name}` is disabled in this repository.")
        if spec.kind is Kind.TOOL and not settings.run:
            raise _RejectedError(
                f"`{spec.name}` has no command configured: set `commands.{spec.name}.run` "
                f"in `{CONFIG_PATH}`."
            )
        min_role = config.min_role(spec.name)
        if spec.tier is Tier.WORKFLOW:
            name = args["name"]
            workflow = config.workflows.get(name)
            if workflow is None:
                listed = ", ".join(f"`{known}`" for known in config.workflows) or "none"
                raise _RejectedError(
                    f"No workflow called `{name}` is listed in `{CONFIG_PATH}`. Listed: {listed}."
                )
            # The file name comes from the configuration, never from the comment.
            args = {"name": name, "file": workflow.file}
            min_role = config.workflow_role(name)
        return _Accepted(spec, args, file, config, min_role)

    async def _acknowledge(
        self, request: _Request, accepted: _Accepted, executor_name: str
    ) -> Job | None:
        """React, post the status comment and build the job, exactly once.

        Returns ``None`` when this comment was acknowledged before (a
        redelivered webhook), so that no second job is created.
        """
        async with self._ack_locks[request.comment_id]:
            for existing in await self._client.list_bot_comments(
                request.repo, request.issue_number
            ):
                try:
                    if parse_marker(existing.body).trigger_comment_id == request.comment_id:
                        return None
                except MarkerError:
                    continue

            await self._client.add_reaction(request.repo, request.comment_id, REACTION_SEEN)
            spec, args, config = accepted.spec, accepted.args, accepted.config
            head_sha = base_sha = None
            described: dict[str, Any] = {}
            if request.is_pull_request:
                pull = await self._client.get_pull_request(request.repo, request.issue_number)
                head_sha, base_sha = pull.head_sha, pull.base_sha
                if spec.kind is Kind.AGENT:
                    described = {
                        "schema_version": 2,
                        "pr_title": _plain(pull.title, MAX_PR_TITLE_CHARS),
                        "pr_body": _plain(pull.body, MAX_PR_BODY_CHARS),
                    }
            job_id = uuid.uuid4().hex
            what = _one_line(spec.describe(args))
            if head_sha and spec.tier is not Tier.INLINE:
                what += f" of `{head_sha[:7]}`"
            if spec.kind is Kind.AGENT:
                what += f" · agent `{config.agent.value}`"
            header = f"**rebot** · {what} · requested by @{request.commenter}"
            marker = Marker(job_id, request.comment_id, JobState.QUEUED, executor_name)
            status_comment_id = await self._client.create_comment(
                request.repo, request.issue_number, render_comment(header, marker)
            )
            return Job(
                id=job_id,
                command=spec.name,
                args=args,
                repo=request.repo,
                installation_id=request.installation_id,
                issue_number=request.issue_number,
                is_pull_request=request.is_pull_request,
                head_sha=head_sha,
                base_sha=base_sha,
                config_sha=accepted.file.sha,
                requester=request.commenter,
                trigger_comment_id=request.comment_id,
                status_comment_id=status_comment_id,
                created_at=datetime.now(UTC),
                **described,
            )

    async def _submit(self, executor: Executor, job: Job) -> None:
        """Hand ``job`` to its executor and record the handle or the failure."""
        ref = job_ref(job)
        try:
            handle = await executor.submit(job)
        except ExecutorError as error:
            message = str(error)
        except Exception:
            logger.exception("submitting job %s failed", job.id)
            message = "The job could not be started because of an internal error."
        else:
            await self._sink.report(ref, JobOutcome(JobState.QUEUED, handle=handle))
            return
        result = Result(job_id=job.id, status="error", summary_md=message)
        await self._sink.report(ref, JobOutcome(JobState.FAILED, result=result))
