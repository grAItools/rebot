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


WORKFLOWS = VALID + "workflows:\n"


def test_workflows_are_listed_for_run_with_their_own_role():
    config = parse_config(
        WORKFLOWS
        + "  typecheck: { file: typecheck.yml, summary: Type-check. }\n"
        + "  preview: { file: preview.yaml, summary: Preview., min_role: maintain }\n"
        + "  quick: { file: quick.yml, summary: Quick., min_role: triage }\n"
    )
    assert config.workflows["typecheck"].file == "typecheck.yml"
    assert config.workflow_role("typecheck") is Role.WRITE
    assert config.workflow_role("preview") is Role.MAINTAIN
    assert config.workflow_role("quick") is Role.TRIAGE
    assert parse_config(VALID).workflows == {}
    raised = parse_config(VALID.replace("commands:", "commands:\n  run: { min_role: admin }"))
    assert raised.min_role("run") is Role.ADMIN


@pytest.mark.parametrize(
    ("entry", "message"),
    [
        ("x: { file: rebot.yml, summary: s }", "cannot be listed"),
        ("x: { file: Rebot.YML, summary: s }", "name of a .yml"),
        ("x: { file: REBOT.yml, summary: s }", "cannot be listed"),
        ("x: { file: ../ci.yml, summary: s }", "name of a .yml"),
        ("x: { file: sub/ci.yml, summary: s }", "name of a .yml"),
        ("x: { file: ci.txt, summary: s }", "name of a .yml"),
        ("x: { file: .yml, summary: s }", "name of a .yml"),
        ("x: { file: ci.yml }", "summary"),
        ("x: { file: ci.yml, summary: s, min_role: read }", "cannot be lower than triage"),
        ("x: { file: ci.yml, summary: s, min_role: boss }", "unknown role"),
        ("x: { file: ci.yml, summary: s, run: make }", "run"),
        ("Bad Name: { file: ci.yml, summary: s }", "workflow 'Bad Name'"),
        ("-x: { file: ci.yml, summary: s }", "workflow '-x'"),
    ],
)
def test_bad_workflow_entries_are_rejected(entry, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(WORKFLOWS + f"  {entry}\n")


def test_run_cannot_be_opened_below_the_heavy_floor():
    with pytest.raises(ConfigError, match="cannot be lower than triage"):
        parse_config(VALID.replace("commands:", "commands:\n  run: { min_role: read }"))


def test_inline_commands_cannot_be_opened_below_the_reply_floor():
    with pytest.raises(ConfigError, match="cannot be lower than triage"):
        parse_config(VALID + "  help: { min_role: read }\n")


def test_claude_code_through_openrouter_requires_a_claude_model():
    text = edited("agent: opencode", "agent: claude-code")
    assert parse_config(text).agent is Agent.CLAUDE_CODE
    with pytest.raises(ConfigError, match="Claude models only"):
        parse_config(text.replace("anthropic/claude-sonnet-5.5", "openai/gpt-x"))


BASE = "version: 1\nagent: claude-code\nprovider: anthropic\nmodel: claude-x\ncommands:\n"


def test_agent_commands_take_instructions_inline_or_from_a_file():
    config = parse_config(
        BASE + "  review: { instructions: Flag raw SQL. }\n"
        "  ask: { instructions_file: .github/rebot/ask.md }\n"
    )
    assert config.command("review").instructions == "Flag raw SQL."
    assert config.command("ask").instructions_file == ".github/rebot/ask.md"
    assert config.command("risk").instructions is None


@pytest.mark.parametrize(
    ("settings", "message"),
    [
        ("lint: { run: x, instructions: y }", "only agent commands take instructions"),
        ("help: { instructions_file: a.md }", "only agent commands take instructions"),
        ("review: { instructions: y, instructions_file: a.md }", "not both"),
        ("review: { instructions: '' }", "at least 1 character"),
        (f"review: {{ instructions: {'y' * 16_001} }}", "at most 16000 characters"),
        ("review: { instructions_file: /etc/passwd }", "plain path relative"),
        ("review: { instructions_file: ../other/a.md }", "plain path relative"),
        ("review: { instructions_file: docs/../../a.md }", "plain path relative"),
        ("review: { instructions_file: 'docs\\\\a.md' }", "plain path relative"),
        ("review: { instructions_file: docs//a.md }", "plain path relative"),
        ("review: { instructions_file: . }", "plain path relative"),
        ('review: { instructions_file: "a\\nb.md" }', "plain path relative"),
    ],
)
def test_bad_instructions_settings_are_rejected(settings, message):
    with pytest.raises(ConfigError, match=message):
        parse_config(BASE + f"  {settings}\n")
