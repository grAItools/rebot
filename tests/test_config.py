import pytest

from rebot.agents.providers import Agent
from rebot.config import ConfigError, parse_config
from rebot.roles import Role

VALID = """
version: 1
agent: opencode
provider: openrouter
model: anthropic/claude-sonnet-5.5
limits:
  max_concurrent_jobs: 3
commands:
  lint: { run: "ruff check .", timeout_minutes: 10 }
  ask: { enabled: false, min_role: maintain }
"""


def test_valid_file_is_parsed_with_defaults():
    config = parse_config(VALID)
    assert config.agent is Agent.OPENCODE
    assert config.limits.max_concurrent_jobs == 3
    assert config.limits.agent_max_turns == 30
    assert config.command("lint").run == "ruff check ."
    assert not config.command("ask").enabled
    assert config.command("review").enabled  # omitted commands are enabled


def test_min_role_comes_from_the_file_or_the_command_default():
    config = parse_config(VALID)
    assert config.min_role("ask") is Role.MAINTAIN
    assert config.min_role("review") is Role.WRITE


def edited(old: str, new: str) -> str:
    assert old in VALID
    return VALID.replace(old, new)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (": not yaml: [", "not valid YAML"),
        ("- a\n- b", "must be a mapping"),
        (edited("version: 1", "version: 2"), "version"),
        (edited("agent: opencode", "agent: aider"), "agent"),
        (edited("provider: openrouter", "provider: acme"), "not supported"),
        (edited("lint:", "deploy:"), "unknown command 'deploy'"),
        (edited("min_role: maintain", "min_role: read"), "cannot be lower than triage"),
        (edited("min_role: maintain", "min_role: boss"), "unknown role"),
        (edited("timeout_minutes: 10", "timeout_minutes: 0"), "timeout_minutes"),
        (VALID + "extra: 1\n", "extra"),
    ],
)
def test_invalid_files_are_rejected_with_a_readable_message(text, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(text)


def test_inline_commands_cannot_be_opened_below_the_reply_floor():
    with pytest.raises(ConfigError, match="cannot be lower than triage"):
        parse_config(VALID + "  help: { min_role: read }\n")


def test_claude_code_through_openrouter_requires_a_claude_model():
    text = edited("agent: opencode", "agent: claude-code")
    assert parse_config(text).agent is Agent.CLAUDE_CODE
    with pytest.raises(ConfigError, match="Claude models only"):
        parse_config(text.replace("anthropic/claude-sonnet-5.5", "openai/gpt-x"))
