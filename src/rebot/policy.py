"""What a job may touch, decided by the command's kind.

Every executor applies these policies; the reusable workflow is their GitHub
Actions rendering. See section 4.8 of ``docs/design.md``.
"""

from dataclasses import dataclass
from enum import StrEnum

from rebot.models import Kind


class TokenScope(StrEnum):
    """GitHub access a job's token grants."""

    NONE = "none"
    READ_ONLY = "read-only"
    """Read access to contents, pull requests and issues of one repository."""


class Network(StrEnum):
    """Network access a job should get where the platform can enforce it."""

    OPEN = "open"
    MODEL_ENDPOINT_ONLY = "model-endpoint-only"


@dataclass(frozen=True)
class ExecutionPolicy:
    """Capabilities granted to a job."""

    receives_model_key: bool
    runs_repo_code: bool
    github_token: TokenScope
    network: Network
    cache_write: bool

    def __post_init__(self) -> None:
        """Reject a policy that would expose the model key to repository code."""
        if self.receives_model_key and self.runs_repo_code:
            raise ValueError("a job must not hold the model key and run repository code")


_POLICIES = {
    Kind.TOOL: ExecutionPolicy(
        receives_model_key=False,
        runs_repo_code=True,
        github_token=TokenScope.READ_ONLY,
        network=Network.OPEN,
        cache_write=False,
    ),
    Kind.AGENT: ExecutionPolicy(
        receives_model_key=True,
        runs_repo_code=False,
        github_token=TokenScope.READ_ONLY,
        network=Network.MODEL_ENDPOINT_ONLY,
        cache_write=False,
    ),
}


def policy_for(kind: Kind) -> ExecutionPolicy:
    """Return the execution policy for a heavy command kind."""
    return _POLICIES[kind]
