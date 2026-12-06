"""Where a worker's model key comes from.

On GitHub Actions the key is the repository's own secret and never passes
through this module. These sources serve executors that run workers on a host
the operator controls. See section 4.11 of ``docs/design.md``.
"""

from collections.abc import Mapping
from typing import Protocol


class SecretSource(Protocol):
    """Looks up per-repository secrets."""

    def model_key(self, repo: str) -> str | None:
        """Return the model API key for ``owner/name``, or ``None`` if unset."""
        ...


class MappingSecretSource:
    """A ``SecretSource`` backed by an in-memory mapping keyed by ``owner/name``."""

    def __init__(self, keys: Mapping[str, str]) -> None:
        """Store the keys, matching repository names case-insensitively."""
        self._keys = {repo.lower(): key for repo, key in keys.items()}

    def model_key(self, repo: str) -> str | None:
        """Return the model API key for ``owner/name``, or ``None`` if unset."""
        return self._keys.get(repo.lower())
