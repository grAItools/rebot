"""Command-line entry point of the worker: ``python -m rebot.worker``.

Inputs are explicit and platform-neutral; nothing here reads ``GITHUB_*``
variables. See section 4.9 of ``docs/design.md``.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from rebot.models import Job


def _load_job(spec: str) -> Job:
    text = Path(spec[1:]).read_text(encoding="utf-8") if spec.startswith("@") else spec
    return Job.model_validate_json(text)


def build_parser() -> argparse.ArgumentParser:
    """Return the worker's argument parser."""
    parser = argparse.ArgumentParser(prog="rebot-worker", description="Run one rebot job.")
    parser.add_argument("--job", required=True, help="job envelope as JSON, or @file")
    parser.add_argument("--result", required=True, type=Path, help="where to write the result")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run one job and write its result.

    Returns:
        ``0`` for any handled outcome, including a job that reports failure;
        non-zero when the worker itself could not do its work.
    """
    args = build_parser().parse_args(argv)
    job = _load_job(args.job)
    sys.stderr.write(f"rebot-worker: running jobs is not implemented yet (job {job.id})\n")
    return 2
