"""The command registry: what users can ask the bot to do."""

from rebot.commands.builtin import REGISTRY
from rebot.commands.registry import CommandSpec, Registry, UsageError

__all__ = ["REGISTRY", "CommandSpec", "Registry", "UsageError"]
