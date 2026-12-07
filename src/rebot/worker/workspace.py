"""Preparing the directory a job runs in.

The worker fetches exactly the commit the frontend recorded, so a push after
the command was given cannot change what runs. See section 4.9 of
``docs/design.md``.
"""

import base64
import subprocess
from dataclasses import dataclass
from pathlib import Path

from rebot.agents.sandbox import CHECKOUT_DIR, INPUTS_DIR
from rebot.config import CONFIG_PATH
from rebot.models import Job

GIT_TIMEOUT_SECONDS = 300


class WorkspaceError(Exception):
    """The workspace could not be prepared. The message is shown to the user."""


@dataclass(frozen=True)
class Workspace:
    """A prepared job directory."""

    root: Path
    config_text: str
    """Contents of the repository configuration at the job's ``config_sha``."""

    @property
    def checkout(self) -> Path:
        """The checked-out repository."""
        return self.root / CHECKOUT_DIR

    @property
    def inputs(self) -> Path:
        """Pre-computed files for agents, outside the checkout."""
        return self.root / INPUTS_DIR


def git(checkout: Path, *args: str, token: str | None = None) -> str:
    """Run git in ``checkout`` and return its standard output.

    Args:
        checkout: The repository directory.
        *args: Arguments after ``git``.
        token: If given, sent as HTTP basic credentials for this command only;
            it is never written to the repository's configuration.

    Raises:
        WorkspaceError: If git fails.
    """
    auth = []
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        auth = ["-c", f"http.extraheader=AUTHORIZATION: basic {basic}"]
    completed = subprocess.run(  # noqa: S603 - fixed program, arguments built by this module
        ["git", *auth, *args],  # noqa: S607 - git is resolved from the worker's PATH
        cwd=checkout,
        capture_output=True,
        text=True,
        check=False,
        timeout=GIT_TIMEOUT_SECONDS,
    )
    if completed.returncode != 0:
        raise WorkspaceError(f"git {args[0]} failed: {completed.stderr.strip()[-500:]}")
    return completed.stdout


def prepare(job: Job, repo_url: str, token: str | None, root: Path) -> Workspace:
    """Check out the job's commit and read its configuration.

    A pull request job runs at ``head_sha``; an issue job runs at
    ``config_sha``, the default-branch commit the frontend recorded.

    Args:
        job: The job to prepare for.
        repo_url: Where to fetch the repository from.
        token: Read-only token for the fetch, if the repository needs one.
        root: An empty or missing directory to build the workspace in.

    Raises:
        WorkspaceError: If a commit cannot be fetched, for example because the
            pull request's head was force-pushed away.
    """
    workspace = Workspace(root=root, config_text="")
    workspace.checkout.mkdir(parents=True)
    workspace.inputs.mkdir()
    checkout = workspace.checkout
    git(checkout, "init", "--quiet")
    git(checkout, "remote", "add", "origin", repo_url)

    git(checkout, "fetch", "--quiet", "origin", job.config_sha, token=token)
    target = job.config_sha
    if job.is_pull_request:
        if job.head_sha is None or job.base_sha is None:
            raise WorkspaceError("the job is for a pull request but names no commits")
        git(
            checkout,
            "fetch",
            "--quiet",
            "origin",
            f"refs/pull/{job.issue_number}/head",
            job.base_sha,
            token=token,
        )
        target = job.head_sha
    try:
        git(checkout, "checkout", "--quiet", "--detach", target)
    except WorkspaceError as error:
        raise WorkspaceError(
            "The pull request's head changed after the command was given. Run the command again."
        ) from error
    if git(checkout, "rev-parse", "HEAD").strip() != target:
        raise WorkspaceError("the checkout does not match the recorded commit")

    try:
        config_text = git(checkout, "show", f"{job.config_sha}:{CONFIG_PATH}")
    except WorkspaceError as error:
        raise WorkspaceError(f"`{CONFIG_PATH}` is missing at the recorded commit.") from error
    return Workspace(root=root, config_text=config_text)
