"""What the worker does for each kind of command.

A tool job runs repository code and never sees the model key. An agent job
holds the key and never runs repository code. See section 4.8 of
``docs/design.md``.
"""

import json
import os
import subprocess
from pathlib import Path

from rebot.agents.providers import Agent, provider_env
from rebot.agents.sandbox import CLAUDE_CODE_SETTINGS, claude_code_argv, strip_agent_config
from rebot.config import MAX_INSTRUCTIONS_BYTES, RepoConfig
from rebot.models import Job, Result
from rebot.worker.prompts import build_prompt
from rebot.worker.workspace import Workspace, WorkspaceError, git, read_at

# Enough of a tool's output to see what failed without flooding the comment.
MAX_OUTPUT_CHARS = 20_000

NO_KEY_MESSAGE = (
    "No model API key is configured for this repository. Add the `REBOT_LLM_API_KEY` secret."
)

# Variables a subprocess may inherit. Everything else, including the worker's
# own token and key, is withheld.
_INHERITED = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "COMSPEC", "PATHEXT")


def base_env() -> dict[str, str]:
    """Return the minimal environment for a subprocess."""
    return {name: os.environ[name] for name in _INHERITED if name in os.environ}


def _fenced(output: str) -> str:
    tail = output[-MAX_OUTPUT_CHARS:]
    fence = "```"
    while fence in tail:
        fence += "`"
    return f"{fence}text\n{tail.rstrip()}\n{fence}"


def run_tool(job: Job, config: RepoConfig, workspace: Workspace) -> Result:
    """Run the repository's configured command for a tool job.

    The command and the code it runs come from the repository, so its output
    is untrusted: on a pull request it can report anything it likes.
    """
    settings = config.command(job.command)
    assert settings.run, "the frontend only submits tool jobs that have a command"
    try:
        completed = subprocess.run(  # noqa: S602 - the repository's own configured command
            settings.run,
            shell=True,
            cwd=workspace.checkout,
            env=base_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            check=False,
            timeout=settings.timeout_minutes * 60,
        )
    except subprocess.TimeoutExpired:
        return Result(
            job_id=job.id,
            status="failure",
            summary_md=f"`{settings.run}` timed out after {settings.timeout_minutes} minutes.",
        )
    passed = completed.returncode == 0
    return Result(
        job_id=job.id,
        status="success" if passed else "failure",
        summary_md=f"`{settings.run}` {'passed' if passed else 'failed'} "
        f"(exit code {completed.returncode}).",
        details_md=_fenced(completed.stdout) if completed.stdout.strip() else None,
    )


def _write_inputs(job: Job, workspace: Workspace) -> list[str]:
    """Write the files an agent is given and return their names."""
    inputs = workspace.inputs
    described = {"pr_title", "pr_body"}
    files = {"job.json": job.model_dump_json(indent=2, exclude=described)}
    if job.is_pull_request:
        if job.pr_title is not None:
            pull = {"number": job.issue_number, "title": job.pr_title, "body": job.pr_body or ""}
            files["pr.json"] = json.dumps(pull, indent=2, ensure_ascii=False)
        files["pr.diff"] = git(workspace.checkout, "diff", f"{job.base_sha}...{job.head_sha}")
        files["pr.log"] = git(
            workspace.checkout, "log", "--no-decorate", f"{job.base_sha}..{job.head_sha}"
        )
    for name, text in files.items():
        (inputs / name).write_text(text, encoding="utf-8")
    return list(files)


def _instructions(job: Job, config: RepoConfig, workspace: Workspace) -> str | None:
    """Return the repository's own instructions for the job's command, if any.

    A file is read at ``config_sha``, the commit the configuration came from,
    so a pull request that edits the file does not change its own run.

    Raises:
        WorkspaceError: If the configured file cannot be used.
    """
    settings = config.command(job.command)
    path = settings.instructions_file
    if path is None:
        return settings.instructions
    try:
        return read_at(workspace.checkout, job.config_sha, path, MAX_INSTRUCTIONS_BYTES)
    except WorkspaceError as error:
        raise WorkspaceError(
            f"`{path}` (`commands.{job.command}.instructions_file`) {error}."
        ) from error


def _claude_code(
    prompt: str, env: dict[str, str], max_turns: int, timeout_minutes: int, cwd: Path
) -> tuple[bool, str]:
    settings_file = cwd / "claude-settings.json"
    settings_file.write_text(json.dumps(CLAUDE_CODE_SETTINGS), encoding="utf-8")
    try:
        completed = subprocess.run(  # noqa: S603 - argv built by the sandbox module
            claude_code_argv(settings_file, max_turns),
            input=prompt,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=timeout_minutes * 60,
        )
    except subprocess.TimeoutExpired:
        return False, f"The agent timed out after {timeout_minutes} minutes."
    try:
        answer = json.loads(completed.stdout)["result"]
    except (ValueError, KeyError, TypeError):
        return False, "The agent did not return a result."
    if completed.returncode != 0 or not isinstance(answer, str):
        return False, "The agent reported an error."
    return True, answer


def run_agent(job: Job, config: RepoConfig, workspace: Workspace, model_key: str | None) -> Result:
    """Run the configured coding agent, sandboxed, for an agent job.

    The key is passed to the agent subprocess only. The caller must redact the
    returned result before publishing it.
    """
    if not model_key:
        return Result(job_id=job.id, status="error", summary_md=NO_KEY_MESSAGE)
    if config.agent is not Agent.CLAUDE_CODE:
        return Result(
            job_id=job.id,
            status="error",
            summary_md=f"The `{config.agent.value}` agent is not supported by this version yet.",
        )
    try:
        instructions = _instructions(job, config, workspace)
    except WorkspaceError as error:
        return Result(job_id=job.id, status="error", summary_md=str(error))
    strip_agent_config(workspace.checkout)
    inputs = _write_inputs(job, workspace)
    provider = provider_env(config.agent, config.provider, config.model, config.base_url, model_key)
    env = {**base_env(), **provider.env, "ANTHROPIC_MODEL": config.model}
    succeeded, text = _claude_code(
        build_prompt(job, inputs, instructions),
        env,
        config.limits.agent_max_turns,
        config.command(job.command).timeout_minutes,
        workspace.root,
    )
    return Result(job_id=job.id, status="success" if succeeded else "error", summary_md=text)
