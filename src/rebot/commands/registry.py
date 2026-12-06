"""Declarative command records and the registry that holds them.

The frontend needs only these records to parse, authorize and acknowledge a
command; handlers live with the worker. See section 4.2 of ``docs/design.md``.
"""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from rebot.models import Kind, Tier
from rebot.roles import Role

type Args = dict[str, Any]


class UsageError(Exception):
    """A command was recognised but its arguments are not valid.

    The message is shown to the user as the usage reply.
    """


@dataclass(frozen=True)
class CommandSpec:
    """What the frontend needs to know about one command."""

    name: str
    summary: str
    """One line shown by ``help``."""
    tier: Tier
    kind: Kind | None
    """Set exactly when ``tier`` is ``HEAVY``."""
    min_role: Role
    pr_only: bool
    parse_args: Callable[[str], Args]
    """Turns the text after the command word into arguments, or raises ``UsageError``."""
    describe: Callable[[Args], str]
    """Renders parsed arguments as the phrase echoed in the acknowledgement."""

    def __post_init__(self) -> None:
        """Check that ``kind`` is present exactly for heavy commands."""
        if (self.tier is Tier.HEAVY) != (self.kind is not None):
            raise ValueError(f"command {self.name!r}: kind must be set exactly for heavy commands")


class Registry(Mapping[str, CommandSpec]):
    """An immutable name-to-command mapping that rejects duplicate names."""

    def __init__(self, specs: list[CommandSpec]) -> None:
        """Build the registry, preserving the order given."""
        self._specs: dict[str, CommandSpec] = {}
        for spec in specs:
            if spec.name in self._specs:
                raise ValueError(f"duplicate command {spec.name!r}")
            self._specs[spec.name] = spec

    def __getitem__(self, name: str) -> CommandSpec:
        """Return the command called ``name``."""
        return self._specs[name]

    def __iter__(self) -> Iterator[str]:
        """Iterate command names in registration order."""
        return iter(self._specs)

    def __len__(self) -> int:
        """Return the number of commands."""
        return len(self._specs)
