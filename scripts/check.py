"""Shared validation and formatting commands for this repository.

This script is the one place that defines how checks run. Hooks, CI and
contributors all call it, so a check behaves the same everywhere:

    uv run --locked python scripts/check.py <subcommand>

Add ``--group docs`` before ``python`` for ``docs`` and ``check``.
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Archived research material: kept verbatim, not held to prose checks.
ARCHIVED = ("reports/", "research_notes/", "docs/design-review.md")
MAX_FILE_KB = 500
COVERAGE_HTML = "htmlcov"
# Long file lists are abbreviated when a command is echoed.
MAX_ECHOED_ARGS = 12

MDFORMAT_EXTENSIONS = ("gfm", "front_matters", "mkdocs")


class CheckFailedError(Exception):
    """A check ran and reported a problem."""


def run(*argv: str) -> None:
    """Run a tool from the repository root, echoing the command first.

    Raises:
        CheckFailedError: If the tool exits with a non-zero status.
    """
    shown = argv if len(argv) <= MAX_ECHOED_ARGS else (*argv[:MAX_ECHOED_ARGS], "...")
    print("+", *shown, flush=True)
    if subprocess.run(argv, cwd=ROOT, check=False).returncode != 0:
        raise CheckFailedError(argv[0])


def python(*argv: str) -> None:
    """Run a module or script with the active interpreter."""
    run(sys.executable, *argv)


def maintained_files(*suffixes: str) -> list[str]:
    """List tracked and untracked-but-not-ignored files, including hidden ones.

    Asking git directly means new files are checked before they are staged.

    Args:
        *suffixes: Keep only paths ending in one of these; all files if empty.
    """
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    paths = sorted({path for path in listed.split("\0") if path and (ROOT / path).is_file()})
    return [path for path in paths if not suffixes or path.endswith(suffixes)]


def prose_files() -> list[str]:
    """List maintained Markdown files, leaving archived research untouched."""
    return [path for path in maintained_files(".md") if not path.startswith(ARCHIVED)]


def _mdformat(*, check: bool) -> None:
    files = prose_files()
    extensions = [arg for name in MDFORMAT_EXTENSIONS for arg in ("--extensions", name)]
    python("-m", "mdformat", *(["--check"] if check else []), *extensions, *files)


def lint() -> None:
    """Check style, repository hygiene and configuration without changing files."""
    python("-m", "ruff", "check", ".")
    python("-m", "ruff", "format", "--check", ".")
    everything = [path for path in maintained_files() if not (ROOT / path).is_symlink()]
    text = [path for path in everything if not path.startswith(ARCHIVED) and path != "uv.lock"]
    python("-m", "pre_commit_hooks.check_merge_conflict", "--assume-in-merge", *everything)
    python("-m", "pre_commit_hooks.check_case_conflict", *everything)
    python("-m", "pre_commit_hooks.check_symlinks", *maintained_files())
    python(
        "-m",
        "pre_commit_hooks.check_added_large_files",
        "--enforce-all",
        f"--maxkb={MAX_FILE_KB}",
        *everything,
    )
    python("-m", "pre_commit_hooks.check_yaml", *maintained_files(".yml", ".yaml"))
    for path in text:
        _check_whitespace(path)
    python("-m", "validate_pyproject", "pyproject.toml")
    workflows = maintained_files(".yml", ".yaml")
    workflow_files = [path for path in workflows if path.startswith(".github/workflows/")]
    if workflow_files:
        python(
            "-m", "check_jsonschema", "--builtin-schema", "vendor.github-workflows", *workflow_files
        )
        run("zizmor", "--offline", *workflow_files)
    if (ROOT / ".github/dependabot.yml").exists():
        python(
            "-m",
            "check_jsonschema",
            "--builtin-schema",
            "vendor.dependabot",
            ".github/dependabot.yml",
        )
    shell_scripts = maintained_files(".sh")
    if shell_scripts:
        run("shellcheck", *shell_scripts)
    python("-m", "codespell_lib", *text)
    _mdformat(check=True)
    if _whitespace_problems:
        raise CheckFailedError("whitespace")


_whitespace_problems: list[str] = []


def _check_whitespace(path: str) -> None:
    """Record trailing whitespace, CRLF line endings and a missing final newline."""
    try:
        content = (ROOT / path).read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        return  # binary file
    problems = []
    if "\r\n" in content:
        problems.append("CRLF line endings")
    if any(line != line.rstrip() for line in content.split("\n")):
        problems.append("trailing whitespace")
    if content and not content.endswith("\n"):
        problems.append("no final newline")
    for problem in problems:
        print(f"{path}: {problem}")
        _whitespace_problems.append(path)


def type_() -> None:
    """Run every adopted type checker over its configured scope."""
    python("-m", "mypy")
    python("-m", "pyright")
    run("zuban", "check")
    run("pyrefly", "check")


def test() -> None:
    """Run the tests without coverage."""
    python("-m", "pytest")


def coverage() -> None:
    """Run the tests under coverage and enforce the configured threshold.

    Reports are written even when tests or the threshold fail.
    """
    failed = False
    try:
        python("-m", "coverage", "run", "-m", "pytest")
    except CheckFailedError:
        failed = True
    python("-m", "coverage", "xml", "--fail-under=0")
    python("-m", "coverage", "html", "--fail-under=0", "-d", COVERAGE_HTML)
    python("-m", "coverage", "report")
    if failed:
        raise CheckFailedError("pytest")


def test_minimum() -> None:
    """Run the tests against the lowest declared runtime dependency versions.

    Uses a disposable environment so the project's lock is not modified. Test
    tools come from the lock; only the package's own requirements are resolved
    at their floors.
    """
    with tempfile.TemporaryDirectory() as scratch:
        environment = str(Path(scratch) / "venv")
        run("uv", "venv", "--python", (ROOT / ".python-version").read_text().strip(), environment)
        pip = ("uv", "pip", "install", "--python", environment)
        run(*pip, "--resolution", "lowest-direct", "-e", ".")
        constraints = Path(scratch) / "constraints.txt"
        run(
            "uv", "export", "--locked", "--only-group", "dev", "--no-hashes", "--no-emit-project",
            "-o", str(constraints),
        )  # fmt: skip
        frozen = subprocess.run(
            ["uv", "pip", "freeze", "--python", environment, "--exclude-editable"],
            cwd=ROOT, check=True, capture_output=True, text=True,
        ).stdout  # fmt: skip
        floors = Path(scratch) / "floors.txt"
        floors.write_text(frozen, encoding="utf-8")
        # The floors file pins what was just resolved so test tools cannot upgrade it.
        run(*pip, "pytest", "httpx2", "-c", str(constraints), "--override", str(floors))
        bin_dir = "Scripts" if sys.platform == "win32" else "bin"
        run(str(Path(environment) / bin_dir / "python"), "-m", "pytest")


def docs() -> None:
    """Build the documentation, failing on warnings."""
    run("zensical", "build", "--strict", "--clean")


def package() -> None:
    """Build the distributions and verify what a user would install."""
    python("scripts/release.py", "verify")


def check() -> None:
    """Run the local completion gate: lint, type, coverage and docs."""
    for step in (lint, type_, coverage, docs):
        step()


def fmt() -> None:
    """Apply supported fixes and formatting to source and prose."""
    python("-m", "ruff", "check", "--fix", ".")
    python("-m", "ruff", "format", ".")
    _mdformat(check=False)


COMMANDS: dict[str, Callable[[], None]] = {
    "lint": lint,
    "type": type_,
    "test": test,
    "test-minimum": test_minimum,
    "coverage": coverage,
    "docs": docs,
    "check": check,
    "package": package,
    "fmt": fmt,
}


def main(argv: Sequence[str] | None = None) -> int:
    """Run the chosen subcommand and return its exit status."""
    parser = argparse.ArgumentParser(description="Run this repository's shared checks.")
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="subcommand")
    for name, function in COMMANDS.items():
        subparsers.add_parser(name, help=(function.__doc__ or "").split("\n", maxsplit=1)[0])
    command = parser.parse_args(argv).command
    if shutil.which("git") is None:
        print("git is required", file=sys.stderr)
        return 2
    try:
        COMMANDS[command]()
    except CheckFailedError as error:
        print(f"\n{command}: FAILED ({error})", file=sys.stderr)
        return 1
    print(f"\n{command}: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
