# Changelog

All notable changes to this project are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
follows [Semantic Versioning](https://semver.org/).

## Unreleased

### Added

- Architecture design and its independent review (`docs/design.md`).

- Package scaffold: job and result models, roles, execution policies, mention
    grammar, command registry, repository configuration schema, agent sandbox
    profiles, result redaction and sanitising, status-comment state machine,
    and run correlation for the GitHub Actions executor.

- Development tooling following the grAItools project blueprints.

- Webhook endpoint with signature verification, the comment pipeline
    (authorisation, acknowledgement, idempotency, concurrency limit) and the
    status-comment outcome sink.

- Inline executor (`help`, `status`) and local executor (worker as a
    subprocess or through a container launcher).

- Worker: checkout of the recorded commits, tool commands, and agent commands
    through Claude Code in the sandbox profile.

- GitHub App manifest and registration guide (`docs/app-registration.md`).

- GitHub App client, application settings from the environment, and a guide
    to running the frontend (`docs/running.md`).

- GitHub Actions executor: dispatch of the repository's stub workflow,
    `workflow_run` webhook handling, validation of runs, result artifacts,
    recovery and cancellation of runs.

- Reusable worker workflow (`.github/workflows/worker.yml`), the stub for
    target repositories (`deploy/stub/rebot.yml`) and hash-locked worker
    dependencies (`deploy/worker-requirements.txt`, `deploy/agent/`).

- Worker option `--kind`, which refuses a job of another kind than the
    environment was prepared for.

- Recovery loop: at startup and periodically, open jobs are handed back to
    their executor and failed webhook deliveries are redelivered.

- `cancel` stops a running job and marks it cancelled.

- Repository instructions for agent commands: `instructions` or
    `instructions_file` under a command in `.github/rebot.yml`, read from the
    default branch and added to the built-in prompt.

- Agent commands on a pull request receive its title and description as the
    input file `pr.json`; the job envelope gains version 2 to carry them.

- `run <name>` starts one of the repository's own workflows, listed under
    `workflows:` in `.github/rebot.yml`, and reports how the run ended. The
    command list itself stays fixed: a repository cannot define commands.

### Changed

- The built-in agent prompts tell the agent to take line numbers from the
    checked-out files, to cite code as `path:line`, and not to ask questions
    in a run nobody can answer.

- `Executor.cancel` takes the open job instead of its handle, and executors
    declare the webhook events they need through `ingress()`.

### Fixed

- Agent commands honour `timeout_minutes`; before, only the workflow's own
    limit stopped an agent.

- The local executor tells the worker which kind of command it prepared the
    environment for, as the Actions workflow already did.

- A diff or a configuration file that is not UTF-8 no longer stops the
    worker: the diff is kept with the bytes replaced, and the configuration
    is reported as invalid.
