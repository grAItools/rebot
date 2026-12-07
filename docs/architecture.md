# Architecture

This page is a one-page map. The [design](design.md) is the authority and
explains the reasons.

## Shape

rebot is one Python package with two entry points.

- The **frontend** is an always-on web service. It receives GitHub webhooks,
    parses `@rebot <command>`, checks the commenter's role, posts a status
    comment, and hands the job to an executor.
- The **worker** is a command-line program that runs one job and writes a
    result. It runs wherever the executor puts it.

An **executor** is the port between them. Which executor handles heavy work is
a deployment setting, so moving that work needs no code change.

| Executor  | Where the worker runs                               |
| --------- | --------------------------------------------------- |
| `inline`  | Inside the frontend process, for quick commands     |
| `actions` | On GitHub Actions, in the repository that asked     |
| `local`   | In a container or subprocess on the frontend's host |
| `remote`  | On another provider; reserved, not built            |

## What is implemented

| Area                                                        | State           |
| ----------------------------------------------------------- | --------------- |
| Job and result contracts, roles, execution policies         | Implemented     |
| Mention grammar, command registry, repository configuration | Implemented     |
| Agent sandbox profiles, result redaction and sanitising     | Implemented     |
| Status-comment marker and state machine                     | Implemented     |
| Run correlation and validation for the Actions executor     | Implemented     |
| Webhook endpoint, pipeline, outcome sink                    | Implemented     |
| Inline and local executors                                  | Implemented     |
| GitHub App client, settings from the environment            | Implemented     |
| Worker: checkout, tool commands, Claude Code runner         | Implemented     |
| Actions executor, reusable workflow and repository stub     | Untested live   |
| Recovery loop, `cancel`                                     | Implemented     |
| opencode runner                                             | Not implemented |

## Rules the code keeps

- The status comment is a job's only record. There is no database.
- No job holds both the model key and the ability to run repository code.
- Only the frontend writes to GitHub; workers hold read-only tokens.
- A worker's result is untrusted: it is redacted by the worker, then validated
    and sanitised by the frontend.
- Repository configuration is read from the default branch only.
