from pathlib import Path

import pytest

from rebot.agents.providers import Agent, UnsupportedProviderError, provider_env
from rebot.agents.sandbox import (
    CLAUDE_CODE_SETTINGS,
    claude_code_argv,
    opencode_managed_config,
    strip_agent_config,
)


def test_claude_code_with_anthropic_uses_the_api_key():
    env = provider_env(Agent.CLAUDE_CODE, "anthropic", "claude-sonnet-5-5", None, "k").env
    assert env == {"ANTHROPIC_API_KEY": "k"}
    env = provider_env(Agent.CLAUDE_CODE, "anthropic", "m", "https://gw.example", "k").env
    assert env["ANTHROPIC_BASE_URL"] == "https://gw.example"


def test_claude_code_with_openrouter_uses_the_auth_token_and_an_empty_api_key():
    env = provider_env(Agent.CLAUDE_CODE, "openrouter", "anthropic/claude-x", None, "k").env
    assert env == {
        "ANTHROPIC_BASE_URL": "https://openrouter.ai/api",
        "ANTHROPIC_AUTH_TOKEN": "k",
        "ANTHROPIC_API_KEY": "",
    }


def test_unsupported_combinations_are_rejected():
    with pytest.raises(UnsupportedProviderError, match="Claude models only"):
        provider_env(Agent.CLAUDE_CODE, "openrouter", "openai/gpt-x", None, "k")
    with pytest.raises(UnsupportedProviderError, match="does not support"):
        provider_env(Agent.CLAUDE_CODE, "groq", "m", None, "k")
    with pytest.raises(UnsupportedProviderError, match="not supported yet"):
        provider_env(Agent.OPENCODE, "acme", "m", None, "k")


def test_opencode_uses_the_providers_own_variable():
    assert provider_env(Agent.OPENCODE, "groq", "m", None, "k").env == {"GROQ_API_KEY": "k"}


def test_strip_removes_agent_config_at_every_depth(tmp_path: Path):
    hostile = [
        ".claude/settings.json",
        ".claude/skills/x/SKILL.md",
        ".mcp.json",
        "CLAUDE.md",
        "CLAUDE.local.md",
        "AGENTS.md",
        "opencode.json",
        "opencode.jsonc",
        ".opencode/plugin/x.ts",
        "pkg/deep/.claude/skills/y/SKILL.md",
        "pkg/deep/.opencode/agents/a.md",
        "pkg/AGENTS.md",
        "pkg/.mcp.json",
    ]
    kept = ["README.md", "pkg/module.py", "pkg/deep/claude.md.txt", ".git/CLAUDE.md"]
    for name in hostile + kept:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")

    removed = strip_agent_config(tmp_path)

    for name in hostile:
        assert not (tmp_path / name).exists(), name
    for name in kept:
        assert (tmp_path / name).exists(), name
    assert Path(".claude") in removed
    assert Path("pkg/deep/.opencode") in removed
    assert strip_agent_config(tmp_path) == []


def test_strip_removes_links_without_following_them(tmp_path: Path):
    outside = tmp_path / "outside"
    (outside / "sub").mkdir(parents=True)
    (outside / "CLAUDE.md").write_text("keep", encoding="utf-8")
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    (checkout / ".claude").symlink_to(outside, target_is_directory=True)
    (checkout / "linked").symlink_to(outside, target_is_directory=True)

    assert strip_agent_config(checkout) == [Path(".claude")]
    assert (outside / "CLAUDE.md").exists()
    assert (checkout / "linked").is_symlink()


def test_claude_code_runs_restricted_with_read_only_tools(tmp_path: Path):
    argv = claude_code_argv(tmp_path / "settings.json", max_turns=5)
    assert argv[:3] == ["claude", "-p", "--restricted"]
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob"
    assert argv[argv.index("--max-turns") + 1] == "5"
    assert argv[argv.index("--settings") + 1] == str(tmp_path / "settings.json")
    for flag in ("--strict-mcp-config", "--disable-slash-commands"):
        assert flag in argv
    assert "--allowedTools" not in argv
    assert CLAUDE_CODE_SETTINGS["disableSkillShellExecution"] is True


def test_opencode_managed_config_denies_everything_but_reading():
    permission = opencode_managed_config()["permission"]
    assert set(permission.values()) == {"deny"}
    assert {"shell", "edit", "webfetch", "skill", "external_directory"} <= set(permission)
