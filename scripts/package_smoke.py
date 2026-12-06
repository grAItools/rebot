"""Install one built artifact into a fresh environment and exercise it.

The environment is created outside the checkout and receives only the
artifact's declared runtime dependencies, so a missing dependency or a file
left out of the archive fails here even though the editable checkout works.

Usage: package_smoke.py <wheel-or-sdist> <expected-version>
"""

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Standard library only, apart from the installed package itself.
SMOKE = """
import importlib.resources
import sys

import rebot
from rebot.commands import REGISTRY
from rebot.config import parse_config
from rebot.frontend.app import create_app
from rebot.grammar import find_mention

assert rebot.__version__ == sys.argv[1], rebot.__version__
assert importlib.resources.files("rebot").joinpath("py.typed").is_file()
assert "rebot" not in sys.path[0], "imported from the checkout, not the installation"
mention = find_mention("@rebot review deep", "rebot")
assert mention is not None and REGISTRY[mention.command].parse_args(mention.arg_text)
parse_config("version: 1\\nagent: opencode\\nprovider: openrouter\\nmodel: m\\n")
create_app()
print("smoke: ok")
"""


def run(*argv: str, cwd: Path) -> None:
    """Run a command, echoing it first; exit on failure."""
    print("+", *argv, flush=True)
    result = subprocess.run(argv, cwd=cwd, check=False)
    if result.returncode != 0:
        sys.exit(result.returncode)


def main() -> int:
    """Install the artifact and run the smoke assertions against it."""
    artifact, version = Path(sys.argv[1]).resolve(), sys.argv[2]
    minimum_python = (ROOT / ".python-version").read_text(encoding="utf-8").strip()
    with tempfile.TemporaryDirectory() as scratch:
        outside = Path(scratch)
        environment = outside / "venv"
        run("uv", "venv", "--python", minimum_python, str(environment), cwd=outside)
        run("uv", "pip", "install", "--python", str(environment), str(artifact), cwd=outside)
        bin_dir = environment / ("Scripts" if sys.platform == "win32" else "bin")
        run(str(bin_dir / "python"), "-c", SMOKE, version, cwd=outside)
        run(str(bin_dir / "rebot-worker"), "--help", cwd=outside)
    return 0


if __name__ == "__main__":
    sys.exit(main())
