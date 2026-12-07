"""Schema and loader for a repository's ``.github/rebot.yml``.

The file is always read from the default branch, never from a pull request.
See section 7 of ``docs/design.md``.
"""

from pathlib import PurePosixPath
from typing import Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from rebot.agents.providers import Agent, UnsupportedProviderError, provider_env
from rebot.commands import REGISTRY
from rebot.models import Kind, Tier
from rebot.roles import HEAVY_COMMAND_FLOOR, REPLY_FLOOR, Role

CONFIG_PATH = ".github/rebot.yml"

# Longest instructions a repository may give an agent command, inline or in a file.
MAX_INSTRUCTIONS_CHARS = 16_000
MAX_INSTRUCTIONS_BYTES = 16 * 1024


class ConfigError(Exception):
    """The configuration file is not valid. The message is shown to the user."""


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Limits(_Model):
    """Cost controls for one repository."""

    max_concurrent_jobs: int = Field(default=2, ge=1, le=20)
    agent_max_turns: int = Field(default=30, ge=1, le=200)


class CommandConfig(_Model):
    """Per-command settings."""

    enabled: bool = True
    run: str | None = None
    """Shell command for tool commands; required for them to be usable."""
    timeout_minutes: int = Field(default=15, ge=1, le=120)
    min_role: Role | None = None
    """Overrides the command's default minimum role."""
    instructions: str | None = Field(default=None, min_length=1, max_length=MAX_INSTRUCTIONS_CHARS)
    """Extra instructions for an agent command, added to its built-in prompt."""
    instructions_file: str | None = None
    """Path, from the repository root, of a file holding such instructions. It
    is read at the commit the configuration was read at."""

    @field_validator("instructions_file")
    @classmethod
    def _repository_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        path = PurePosixPath(value)
        plain = value.isprintable() and "\\" not in value and str(path) == value
        if not plain or path.is_absolute() or ".." in path.parts or value == ".":
            raise ValueError("must be a plain path relative to the repository root")
        return value

    @model_validator(mode="after")
    def _one_source(self) -> Self:
        if self.instructions is not None and self.instructions_file is not None:
            raise ValueError("give either instructions or instructions_file, not both")
        return self

    @field_validator("min_role", mode="before")
    @classmethod
    def _role_by_name(cls, value: Any) -> Any:
        if isinstance(value, str):
            try:
                return Role[value.upper()]
            except KeyError:
                names = ", ".join(role.name.lower() for role in Role)
                raise ValueError(f"unknown role {value!r}; expected one of: {names}") from None
        return value


class RepoConfig(_Model):
    """A validated ``.github/rebot.yml``."""

    version: Literal[1]
    agent: Agent
    provider: str
    model: str
    base_url: str | None = None
    limits: Limits = Limits()
    commands: dict[str, CommandConfig] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> Self:
        try:
            provider_env(self.agent, self.provider, self.model, self.base_url, key="")
        except UnsupportedProviderError as error:
            raise ValueError(str(error)) from None
        for name, command in self.commands.items():
            spec = REGISTRY.get(name)
            if spec is None:
                raise ValueError(f"unknown command {name!r}")
            if spec.kind is not Kind.AGENT and (
                command.instructions is not None or command.instructions_file is not None
            ):
                raise ValueError(f"command {name!r}: only agent commands take instructions")
            floor = HEAVY_COMMAND_FLOOR if spec.tier is Tier.HEAVY else REPLY_FLOOR
            if command.min_role is not None and command.min_role < floor:
                raise ValueError(
                    f"command {name!r}: min_role cannot be lower than {floor.name.lower()}"
                )
        return self

    def command(self, name: str) -> CommandConfig:
        """Return the settings for a command, defaulted when the file omits it."""
        return self.commands.get(name, CommandConfig())

    def min_role(self, name: str) -> Role:
        """Return the minimum role needed to run the registered command ``name``."""
        return self.command(name).min_role or REGISTRY[name].min_role


def parse_config(text: str) -> RepoConfig:
    """Parse and validate the contents of ``.github/rebot.yml``.

    Raises:
        ConfigError: If the text is not valid YAML or does not match the schema.
    """
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as error:
        raise ConfigError(f"{CONFIG_PATH} is not valid YAML: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError(f"{CONFIG_PATH} must be a mapping.")
    try:
        return RepoConfig.model_validate(data)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in issue['loc']) or 'file'}: {issue['msg']}"
            for issue in error.errors()
        )
        raise ConfigError(f"{CONFIG_PATH} is not valid: {problems}") from error
