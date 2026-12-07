"""Command-line entry point of the worker: ``python -m rebot.worker``.

Inputs are explicit and platform-neutral; nothing here reads ``GITHUB_*``
variables. See section 4.9 of ``docs/design.md``.
"""

import argparse
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path

from rebot.commands import REGISTRY
from rebot.config import ConfigError, parse_config
from rebot.models import Job, Kind, Result
from rebot.worker.handlers import run_agent, run_tool
from rebot.worker.redaction import redact
from rebot.worker.workspace import WorkspaceError, prepare

TOKEN_VARIABLE = "REBOT_GITHUB_TOKEN"  # noqa: S105 - a variable name, not a secret
KEY_VARIABLE = "REBOT_LLM_API_KEY"


def _load_job(spec: str) -> Job:
    text = Path(spec[1:]).read_text(encoding="utf-8") if spec.startswith("@") else spec
    return Job.model_validate_json(text)


KIND_MISMATCH_MESSAGE = (
    "The job was started in an environment prepared for a different kind of command; "
    "it was not run."
)


def run_job(  # noqa: PLR0913 - explicit inputs, all named at the call site
    job: Job,
    repo_url: str,
    root: Path,
    token: str | None,
    model_key: str | None,
    *,
    expected_kind: Kind | None = None,
) -> Result:
    """Run one job in ``root`` and return its redacted result.

    Every outcome the user should hear about is returned as a ``Result``;
    only a defect in the worker itself raises.

    Args:
        job: The job to run.
        repo_url: Where to fetch the repository from.
        root: An empty or missing directory for the workspace.
        token: Read-only GitHub token for fetching, if needed.
        model_key: The model API key, for agent jobs.
        expected_kind: The kind of command the environment was prepared for.
            The job is refused if its command is of another kind: a tool
            command must never run where the model key is present.
    """
    spec = REGISTRY.get(job.command)
    if spec is None or spec.kind is None or expected_kind not in {None, spec.kind}:
        return Result(job_id=job.id, status="error", summary_md=KIND_MISMATCH_MESSAGE)
    try:
        workspace = prepare(job, repo_url, token, root)
        config = parse_config(workspace.config_text)
    except (WorkspaceError, ConfigError) as error:
        return Result(job_id=job.id, status="error", summary_md=str(error))
    if spec.kind is Kind.TOOL:
        return run_tool(job, config, workspace)
    return redact(run_agent(job, config, workspace, model_key), model_key or "")


def build_parser() -> argparse.ArgumentParser:
    """Return the worker's argument parser."""
    parser = argparse.ArgumentParser(prog="rebot-worker", description="Run one rebot job.")
    parser.add_argument("--job", required=True, help="job envelope as JSON, or @file")
    parser.add_argument("--result", required=True, type=Path, help="where to write the result")
    parser.add_argument("--workspace", type=Path, help="empty directory to work in")
    parser.add_argument("--repo-url", help="where to fetch the repository from")
    parser.add_argument(
        "--kind",
        type=Kind,
        choices=list(Kind),
        help="kind of command this environment was prepared for; other jobs are refused",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one job and write its result.

    The GitHub token and the model key are read from ``REBOT_GITHUB_TOKEN``
    and ``REBOT_LLM_API_KEY`` and removed from the environment at once, so no
    subprocess inherits them by accident.

    Returns:
        ``0`` for any handled outcome, including a job that reports failure.
    """
    token = os.environ.pop(TOKEN_VARIABLE, None)
    model_key = os.environ.pop(KEY_VARIABLE, None)
    args = build_parser().parse_args(argv)
    job = _load_job(args.job)
    repo_url = args.repo_url or f"https://github.com/{job.repo}.git"
    with tempfile.TemporaryDirectory() as scratch:
        root = args.workspace or Path(scratch) / "work"
        result = run_job(job, repo_url, root, token, model_key, expected_kind=args.kind)
    args.result.write_text(result.model_dump_json(), encoding="utf-8")
    return 0
