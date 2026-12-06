"""The sandbox both agents run in.

Agent CLIs load configuration from the directory they run in, and that
configuration can execute commands. A pull request can add such files, so they
are removed before an agent starts and the agent gets a read-only tool set.
This module is part of the security model: see section 4.10 of
``docs/design.md`` before changing it.
"""

import shutil
from pathlib import Path
from typing import Any

# Workspace layout shared by both agents: the agent starts in the workspace
# root, so both subdirectories are inside its working directory.
CHECKOUT_DIR = "src"
INPUTS_DIR = "inputs"

# Removed at any depth: Claude Code discovers ``.claude/skills`` in
# subdirectories, and opencode searches for its config upward from the cwd.
_AGENT_CONFIG_DIRS = frozenset({".claude", ".opencode"})
_AGENT_CONFIG_FILES = frozenset({".mcp.json", "CLAUDE.md", "CLAUDE.local.md", "AGENTS.md"})
_AGENT_CONFIG_FILE_PREFIX = "opencode.json"  # also matches opencode.jsonc


def _is_agent_config(path: Path) -> bool:
    if path.is_dir() and not path.is_symlink():
        return path.name in _AGENT_CONFIG_DIRS
    return (
        path.name in _AGENT_CONFIG_FILES
        or path.name in _AGENT_CONFIG_DIRS
        or path.name.startswith(_AGENT_CONFIG_FILE_PREFIX)
    )


def strip_agent_config(checkout: Path) -> list[Path]:
    """Delete every agent configuration file and directory under ``checkout``.

    Nothing is restored from another commit: configuration from the default
    branch must not run next to the model key either. The ``.git`` directory is
    left alone. Symbolic links are removed, never followed.

    Args:
        checkout: Root of the checked-out repository.

    Returns:
        The removed paths, relative to ``checkout``, sorted.
    """
    removed: list[Path] = []
    pending = [checkout]
    while pending:
        directory = pending.pop()
        for entry in sorted(directory.iterdir()):
            if _is_agent_config(entry):
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
                removed.append(entry.relative_to(checkout))
            elif entry.is_dir() and not entry.is_symlink() and entry.name != ".git":
                pending.append(entry)
    return sorted(removed)


CLAUDE_CODE_MIN_VERSION = "2.1.248"  # first version with --restricted

CLAUDE_CODE_SETTINGS: dict[str, Any] = {"disableSkillShellExecution": True}


def claude_code_argv(settings_file: Path, max_turns: int) -> list[str]:
    """Return the Claude Code command line for a sandboxed headless run.

    ``--tools`` is what restricts the tool set; ``--allowedTools`` would only
    auto-approve. The prompt is supplied on standard input.

    Args:
        settings_file: A worker-owned settings file holding
            ``CLAUDE_CODE_SETTINGS``; project settings are ignored.
        max_turns: Upper bound on agent turns.
    """
    return [
        "claude",
        "-p",
        "--restricted",
        "--tools",
        "Read,Grep,Glob",
        "--disallowedTools",
        "mcp__*",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--settings",
        str(settings_file),
        "--max-turns",
        str(max_turns),
        "--output-format",
        "json",
    ]


_OPENCODE_DENIED = (
    "shell",
    "edit",
    "execute",
    "webfetch",
    "websearch",
    "skill",
    "external_directory",
)


def opencode_managed_config() -> dict[str, Any]:
    """Return the managed (system) opencode configuration for a sandboxed run.

    Only the managed configuration overrides project configuration, so this is
    written to the system location, not the workspace. Permission names are
    those of opencode V2.
    """
    return {"permission": dict.fromkeys(_OPENCODE_DENIED, "deny")}
