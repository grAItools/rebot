"""Build the distributions and verify their contents and metadata.

``verify`` is what ``scripts/check.py package`` runs on every change. It needs
no release tag. Publishing is not implemented: rebot is deployed from source
and is not published to a package index (see CONTRIBUTING.md).
"""

import argparse
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Paths every wheel must contain, relative to the archive root.
WHEEL_REQUIRED = ("rebot/__init__.py", "rebot/py.typed", "rebot/worker/__main__.py")
# Top-level entries allowed in the sdist, below its "<name>-<version>/" prefix.
SDIST_ALLOWED = {"src", "pyproject.toml", "README.md", "LICENSE", "PKG-INFO", ".gitignore"}


def run(*argv: str) -> None:
    """Run a command from the repository root, echoing it first; exit on failure."""
    print("+", *argv, flush=True)
    result = subprocess.run(argv, cwd=ROOT, check=False)
    if result.returncode != 0:
        sys.exit(result.returncode)


def project_version() -> str:
    """Return the version declared in ``pyproject.toml``."""
    with (ROOT / "pyproject.toml").open("rb") as file:
        return str(tomllib.load(file)["project"]["version"])


def check_wheel(wheel: Path) -> None:
    """Assert the wheel holds the package, its typing marker and its license."""
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
    missing = [path for path in WHEEL_REQUIRED if path not in names]
    if not any(name.endswith(".dist-info/licenses/LICENSE") for name in names):
        missing.append("*.dist-info/licenses/LICENSE")
    unexpected = sorted(
        name for name in names if not name.startswith(("rebot/", f"rebot-{project_version()}."))
    )
    if missing or unexpected:
        sys.exit(f"{wheel.name}: missing {missing}, unexpected {unexpected}")


def check_sdist(sdist: Path) -> None:
    """Assert the sdist holds only the allow-listed top-level entries."""
    with tarfile.open(sdist) as archive:
        top_level = {Path(member.name).parts[1] for member in archive if "/" in member.name}
    unexpected = sorted(top_level - SDIST_ALLOWED)
    missing = sorted({"src", "pyproject.toml", "README.md", "LICENSE"} - top_level)
    if missing or unexpected:
        sys.exit(f"{sdist.name}: missing {missing}, unexpected {unexpected}")


def verify() -> None:
    """Build into an empty directory, then check archives, metadata and installs."""
    with tempfile.TemporaryDirectory() as scratch:
        dist = Path(scratch) / "dist"
        run("uv", "build", "--no-sources", "--out-dir", str(dist))
        (wheel,) = dist.glob("*.whl")
        (sdist,) = dist.glob("*.tar.gz")
        check_wheel(wheel)
        check_sdist(sdist)
        run(sys.executable, "-m", "twine", "check", "--strict", str(wheel), str(sdist))
        for artifact in (wheel, sdist):
            run(sys.executable, "scripts/package_smoke.py", str(artifact), project_version())
    print("package: artifacts verified")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the chosen subcommand."""
    parser = argparse.ArgumentParser(description="Build and verify rebot's distributions.")
    parser.add_subparsers(dest="command", required=True).add_parser(
        "verify", help="build, then check archive contents, metadata and installation"
    )
    parser.parse_args(argv)
    verify()
    return 0


if __name__ == "__main__":
    sys.exit(main())
