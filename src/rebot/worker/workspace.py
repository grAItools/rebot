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
MAX_CONFIG_BYTES = 256 * 1024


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


def _git_bytes(checkout: Path, *args: str, token: str | None = None) -> bytes:
    auth = []
    if token:
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        auth = ["-c", f"http.extraheader=AUTHORIZATION: basic {basic}"]
    completed = subprocess.run(  # noqa: S603 - fixed program, arguments built by this module
        ["git", *auth, *args],  # noqa: S607 - git is resolved from the worker's PATH
        cwd=checkout,
        capture_output=True,
        check=False,
        timeout=GIT_TIMEOUT_SECONDS,
    )
    if completed.returncode != 0:
        detail = completed.stderr.decode(errors="replace").strip()[-500:]
        raise WorkspaceError(f"git {args[0]} failed: {detail}")
    return completed.stdout


def git(checkout: Path, *args: str, token: str | None = None) -> str:
    """Run git in ``checkout`` and return its standard output as text.

    Output that is not UTF-8, such as a diff of a file in another encoding,
    is kept with the undecodable bytes replaced.

    Args:
        checkout: The repository directory.
        *args: Arguments after ``git``.
        token: If given, sent as HTTP basic credentials for this command only;
            it is never written to the repository's configuration.

    Raises:
        WorkspaceError: If git fails.
    """
    return _git_bytes(checkout, *args, token=token).decode(errors="replace")


_REGULAR_FILE_MODES = frozenset({"100644", "100755"})


def read_at(checkout: Path, commit: str, path: str, max_bytes: int) -> str:
    """Return the text of the file ``path`` as it is at ``commit``.

    The file is read from git's object store, not from the working tree, so
    what a pull request did to the file does not matter.

    Args:
        checkout: The repository directory; ``commit`` must have been fetched.
        commit: The commit to read at.
        path: Path from the repository root.
        max_bytes: Largest size accepted.

    Raises:
        WorkspaceError: If ``path`` is not a regular file at ``commit``, is
            larger than ``max_bytes`` or is not UTF-8 text. The message is a
            phrase that reads after the file's name.
    """
    # One line per entry: "<mode> <type> <object> <size>\t<path>". A directory
    # is listed as a single "tree" entry because the path has no trailing slash.
    listing = git(checkout, "ls-tree", "-l", commit, "--", path)
    if not listing.strip():
        raise WorkspaceError("is missing at the recorded commit")
    mode, kind, blob, size = listing.split("\t", 1)[0].split()
    if kind != "blob" or mode not in _REGULAR_FILE_MODES:
        raise WorkspaceError("is not a regular file")
    if int(size) > max_bytes:
        raise WorkspaceError(f"is larger than {max_bytes} bytes")
    try:
        return _git_bytes(checkout, "cat-file", "blob", blob).decode()
    except UnicodeDecodeError:
        raise WorkspaceError("is not UTF-8 text") from None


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
        config_text = read_at(checkout, job.config_sha, CONFIG_PATH, MAX_CONFIG_BYTES)
    except WorkspaceError as error:
        raise WorkspaceError(f"`{CONFIG_PATH}` {error}.") from error
    return Workspace(root=root, config_text=config_text)
