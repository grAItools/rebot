"""rebot: a GitHub App that runs development and review tasks from comment mentions."""

from importlib.metadata import PackageNotFoundError, version

__all__ = ["__version__"]

try:
    __version__ = version("rebot")
except PackageNotFoundError:  # pragma: no cover - only when run from a source checkout
    # The reusable workflow runs the worker straight from a checkout.
    __version__ = "0+source"
