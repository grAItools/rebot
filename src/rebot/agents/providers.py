"""Which inference providers each agent can use, and how the key is passed.

See section 4.10 of ``docs/design.md``.
"""

from dataclasses import dataclass
from enum import StrEnum


class Agent(StrEnum):
    """A supported coding agent CLI."""

    CLAUDE_CODE = "claude-code"
    OPENCODE = "opencode"


class UnsupportedProviderError(ValueError):
    """The repository configured a provider or model its agent cannot use."""


@dataclass(frozen=True)
class ProviderEnv:
    """Environment variables that connect an agent subprocess to a provider."""

    env: dict[str, str]
    """Complete variables to set, with the key already substituted."""


_ANTHROPIC_MODEL_PREFIXES = ("claude-", "anthropic/")


def _claude_code_env(provider: str, model: str, base_url: str | None, key: str) -> dict[str, str]:
    if provider == "anthropic":
        env = {"ANTHROPIC_API_KEY": key}
        if base_url is not None:
            env["ANTHROPIC_BASE_URL"] = base_url
        return env
    if provider == "openrouter":
        # OpenRouter's Anthropic-compatible endpoint: the key goes in the auth
        # token and the API key must be present but empty.
        if not model.startswith(_ANTHROPIC_MODEL_PREFIXES):
            raise UnsupportedProviderError(
                "Claude Code through OpenRouter supports Claude models only; "
                "use opencode for other models."
            )
        return {
            "ANTHROPIC_BASE_URL": base_url or "https://openrouter.ai/api",
            "ANTHROPIC_AUTH_TOKEN": key,
            "ANTHROPIC_API_KEY": "",
        }
    raise UnsupportedProviderError(
        f"Claude Code does not support provider {provider!r}; use `anthropic` or `openrouter`."
    )


# opencode reads each provider's key from that provider's conventional variable.
_OPENCODE_KEY_VARIABLES = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "groq": "GROQ_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
}


def provider_env(
    agent: Agent, provider: str, model: str, base_url: str | None, key: str
) -> ProviderEnv:
    """Return the environment that lets ``agent`` reach ``provider``.

    Args:
        agent: The agent CLI that will run.
        provider: Provider name from the repository configuration.
        model: Model name from the repository configuration.
        base_url: Optional gateway URL from the repository configuration.
        key: The model API key. Pass an empty string to validate a
            configuration without a key.

    Raises:
        UnsupportedProviderError: If the agent cannot use this provider or
            model. The message is suitable for showing to the user.
    """
    if agent is Agent.CLAUDE_CODE:
        return ProviderEnv(_claude_code_env(provider, model, base_url, key))
    variable = _OPENCODE_KEY_VARIABLES.get(provider)
    if variable is None:
        supported = ", ".join(sorted(_OPENCODE_KEY_VARIABLES))
        raise UnsupportedProviderError(
            f"opencode provider {provider!r} is not supported yet; supported: {supported}."
        )
    return ProviderEnv({variable: key})
