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
| `rebot.executors`     | `Executor`, the port every executor implements                                                                            |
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
| `rebot.frontend.status`   | `Marker`, `parse_marker`, `MarkerError`                             |
| `rebot.executors.actions` | `make_tag`, `parse_tag`, `job_ref_from_run`                         |

## Entry points

| Entry point                              | Purpose                                                                  |
| ---------------------------------------- | ------------------------------------------------------------------------ |
| `rebot.frontend.app:create_app`          | ASGI application factory (health endpoint only so far)                   |
| `rebot-worker`, `python -m rebot.worker` | Worker command line (parses its inputs; running jobs is not implemented) |
