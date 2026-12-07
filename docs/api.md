# API reference

rebot is an application, so this API is for contributors, not for downstream
users, and may change without notice while the project is pre-alpha. Each
module's docstrings are the detailed reference.

## Contracts

| Module                | Contents                                                                                                                  |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| `rebot.models`        | `Job` and `Result` (versioned JSON contracts), `JobState`, `JobHandle`, `JobRef`, `JobOutcome`, `OpenJob`, `Tier`, `Kind` |
| `rebot.roles`         | `Role`, `role_from_api`, `REPLY_FLOOR`, `HEAVY_COMMAND_FLOOR`                                                             |
| `rebot.policy`        | `ExecutionPolicy`, `policy_for`, `TokenScope`, `Network`                                                                  |
| `rebot.executors`     | `Executor`, the port every executor implements; `ExecutorError`                                                           |
| `rebot.github`        | `GitHubClient`, the port to GitHub's API; `AppClient`; `verify_signature`                                                 |
| `rebot.frontend.sink` | `OutcomeSink`, the port executors report to                                                                               |
| `rebot.secrets`       | `SecretSource`, `MappingSecretSource`                                                                                     |

## Commands and configuration

| Module           | Contents                                                               |
| ---------------- | ---------------------------------------------------------------------- |
| `rebot.grammar`  | `find_mention`, `Mention`                                              |
| `rebot.commands` | `REGISTRY`, `CommandSpec`, `Registry`, `UsageError`                    |
| `rebot.config`   | `parse_config`, `RepoConfig`, `CommandConfig`, `Limits`, `ConfigError` |

## Security boundary

| Module                    | Contents                                                            |
| ------------------------- | ------------------------------------------------------------------- |
| `rebot.agents.sandbox`    | `strip_agent_config`, `claude_code_argv`, `opencode_managed_config` |
| `rebot.agents.providers`  | `Agent`, `provider_env`, `UnsupportedProviderError`                 |
| `rebot.worker.redaction`  | `contains_secret`, `redact`                                         |
| `rebot.frontend.sanitize` | `sanitize_result`                                                   |
| `rebot.frontend.status`   | `Marker`, `parse_marker`, `MarkerError`, `render_comment`           |
| `rebot.executors.actions` | `make_tag`, `parse_tag`, `job_ref_from_run`                         |

## Entry points

| Entry point                              | Purpose                                                    |
| ---------------------------------------- | ---------------------------------------------------------- |
| `rebot.frontend.main:build_app`          | The deployed application, built from environment variables |
| `rebot.frontend.app:create_app`          | ASGI application factory: `/healthz` and `POST /webhook`   |
| `rebot-worker`, `python -m rebot.worker` | Worker command line: runs one job and writes its result    |

## Frontend and executors

| Module                    | Contents                                                       |
| ------------------------- | -------------------------------------------------------------- |
| `rebot.frontend.pipeline` | `Pipeline`: from a comment webhook to an acknowledged job      |
| `rebot.frontend.sink`     | `StatusCommentSink`: the only writer of job outcomes           |
| `rebot.executors.inline`  | `InlineExecutor`: `help`, `status`, `cancel`                   |
| `rebot.executors.local`   | `LocalExecutor`: workers as subprocesses or through a launcher |
| `rebot.worker.workspace`  | `prepare`: check out the recorded commits                      |
| `rebot.worker.handlers`   | `run_tool`, `run_agent`                                        |
| `rebot.worker.prompts`    | `build_prompt`                                                 |
