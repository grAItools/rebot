"""The commands rebot ships with. See the table in section 4.1 of ``docs/design.md``."""

import re

from rebot.commands.registry import Args, CommandSpec, Registry, UsageError
from rebot.models import Kind, Tier
from rebot.roles import Role

# A dispatch's whole input payload is capped at 65,535 characters; the prompt
# is the only unbounded part of a job, so it is capped well below that.
MAX_ASK_PROMPT_BYTES = 8 * 1024

# Longest prompt excerpt echoed in an acknowledgement.
MAX_ECHOED_PROMPT_CHARS = 200

REVIEW_DEPTHS = ("shallow", "deep")

# What a repository may call a workflow it lists for `run`.
WORKFLOW_NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


def _no_args(command: str) -> "_NoArgs":
    return _NoArgs(command)


class _NoArgs:
    """Argument parser for commands that take none."""

    def __init__(self, command: str) -> None:
        self._command = command

    def __call__(self, text: str) -> Args:
        if text:
            raise UsageError(f"`{self._command}` takes no arguments.")
        return {}


def _parse_cancel(text: str) -> Args:
    words = text.split()
    if len(words) > 1:
        raise UsageError("Usage: `cancel [job id]`.")
    return {"job_id": words[0] if words else None}


def _describe_cancel(args: Args) -> str:
    job_id = args["job_id"]
    return f"cancel job {job_id}" if job_id else "cancel the latest job"


def _parse_review(text: str) -> Args:
    depth = text.lower() or REVIEW_DEPTHS[0]
    if depth not in REVIEW_DEPTHS:
        raise UsageError("Usage: `review [shallow|deep]`.")
    return {"depth": depth}


def _parse_ask(text: str) -> Args:
    if not text:
        raise UsageError("Usage: `ask <prompt>`.")
    if len(text.encode()) > MAX_ASK_PROMPT_BYTES:
        raise UsageError(f"The prompt is too long; the limit is {MAX_ASK_PROMPT_BYTES // 1024} KB.")
    return {"prompt": text}


def _parse_run(text: str) -> Args:
    name = text.lower()
    if WORKFLOW_NAME.fullmatch(name) is None:
        raise UsageError("Usage: `run <name>`, with a name listed by `help`.")
    return {"name": name}


def _describe_ask(args: Args) -> str:
    prompt: str = args["prompt"]
    shown = (
        prompt if len(prompt) <= MAX_ECHOED_PROMPT_CHARS else prompt[:MAX_ECHOED_PROMPT_CHARS] + "…"
    )
    return f"ask the agent: {shown}"


REGISTRY = Registry(
    [
        CommandSpec(
            name="help",
            summary="List the commands enabled for this repository.",
            tier=Tier.INLINE,
            kind=None,
            min_role=Role.TRIAGE,
            pr_only=False,
            parse_args=_no_args("help"),
            describe=lambda _: "list commands",
        ),
        CommandSpec(
            name="status",
            summary="Show running jobs for this issue or pull request.",
            tier=Tier.INLINE,
            kind=None,
            min_role=Role.TRIAGE,
            pr_only=False,
            parse_args=_no_args("status"),
            describe=lambda _: "show running jobs",
        ),
        CommandSpec(
            name="cancel",
            summary="Cancel a running job: `cancel [job id]`.",
            tier=Tier.INLINE,
            kind=None,
            # The job's requester may also cancel; the pipeline checks that.
            min_role=Role.WRITE,
            pr_only=False,
            parse_args=_parse_cancel,
            describe=_describe_cancel,
        ),
        CommandSpec(
            name="lint",
            summary="Run the repository's configured lint command.",
            tier=Tier.HEAVY,
            kind=Kind.TOOL,
            min_role=Role.WRITE,
            pr_only=True,
            parse_args=_no_args("lint"),
            describe=lambda _: "lint",
        ),
        CommandSpec(
            name="docs",
            summary="Build the documentation with the configured command.",
            tier=Tier.HEAVY,
            kind=Kind.TOOL,
            min_role=Role.WRITE,
            pr_only=True,
            parse_args=_no_args("docs"),
            describe=lambda _: "docs build",
        ),
        CommandSpec(
            name="risk",
            summary="Evaluate the risk of the pull request.",
            tier=Tier.HEAVY,
            kind=Kind.AGENT,
            min_role=Role.WRITE,
            pr_only=True,
            parse_args=_no_args("risk"),
            describe=lambda _: "risk evaluation",
        ),
        CommandSpec(
            name="review",
            summary="Review the pull request: `review [shallow|deep]`.",
            tier=Tier.HEAVY,
            kind=Kind.AGENT,
            min_role=Role.WRITE,
            pr_only=True,
            parse_args=_parse_review,
            describe=lambda args: f"{args['depth']} review",
        ),
        CommandSpec(
            name="ask",
            summary="Send a free-form prompt to the coding agent: `ask PROMPT`.",
            tier=Tier.HEAVY,
            kind=Kind.AGENT,
            min_role=Role.WRITE,
            pr_only=False,
            parse_args=_parse_ask,
            describe=_describe_ask,
        ),
        CommandSpec(
            name="run",
            summary="Start a workflow this repository has listed: `run NAME`.",
            tier=Tier.WORKFLOW,
            kind=None,
            min_role=Role.WRITE,
            pr_only=False,
            parse_args=_parse_run,
            describe=lambda args: f"workflow `{args['name']}`",
        ),
    ]
)
