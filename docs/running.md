# Running the frontend

This page runs the frontend on your own machine against the registered App.
It is the first live check: quick commands (`help`, `status`) work end to end.
Heavy commands need an executor; see the last section.

You need the values from [registering the App](app-registration.md): the App
ID, the private key file, the webhook secret and the smee.io channel URL.

## 1. Add a configuration file to a test repository

The bot answers only in repositories that have `.github/rebot.yml` on the
default branch. A minimal file:

```yaml
version: 1
agent: claude-code
provider: anthropic
model: claude-sonnet-5-5
```

## 2. Start the frontend

```bash
export REBOT_APP_ID=123456
export REBOT_PRIVATE_KEY_FILE=/path/to/private-key.pem
export REBOT_WEBHOOK_SECRET='the secret entered on the App form'
export REBOT_BOT_NAME=grAItools-bot
uv run uvicorn --factory rebot.frontend.main:build_app --port 8000
```

`REBOT_BOT_NAME` is the App's name as it is mentioned, without `@`.

## 3. Relay webhooks to it

```bash
npx smee-client --url https://smee.io/YOUR-CHANNEL --target http://localhost:8000/webhook
```

The relay re-encodes each delivery's JSON. If the frontend answers `401` to
deliveries that GitHub signed correctly, the re-encoding changed the body;
use a tunnel that forwards bytes unchanged instead and set it as the App's
webhook URL.

## 4. Try it

Comment on an issue or pull request in the test repository:

```text
@grAItools-bot help
```

Within a few seconds the comment gets an 👀 reaction and the bot posts a
status comment that ends as **done** with the list of commands. A commenter
without at least the triage role gets a 👎 reaction and no reply.

## Settings

| Variable                 | Required | Meaning                                                            |
| ------------------------ | -------- | ------------------------------------------------------------------ |
| `REBOT_APP_ID`           | yes      | The App's id                                                       |
| `REBOT_PRIVATE_KEY_FILE` | yes      | Path to the App's private key; `REBOT_PRIVATE_KEY` holds it inline |
| `REBOT_WEBHOOK_SECRET`   | yes      | The App's webhook secret                                           |
| `REBOT_BOT_NAME`         | yes      | The mention name, without `@`                                      |
| `REBOT_EXECUTOR_HEAVY`   | no       | `local`, or unset: heavy commands are then refused                 |
| `REBOT_JOBS_DIR`         | local    | Directory for per-job files                                        |
| `REBOT_LOCAL_LAUNCHER`   | no       | Command prefix that runs the worker in a container                 |
| `REBOT_LOCAL_UNSAFE`     | no       | `1` allows commands that run repository code without a launcher    |
| `REBOT_MODEL_KEYS_FILE`  | no       | JSON file mapping `owner/repo` to that repository's model API key  |

## Heavy commands on your machine

With `REBOT_EXECUTOR_HEAVY=local` the worker runs on the frontend's host.
Without a launcher it runs as a plain subprocess, with your user's access to
the machine and the network.

- Agent commands (`review`, `risk`, `ask`) need `claude` on `PATH` and a key
    in `REBOT_MODEL_KEYS_FILE`. The agent is restricted to reading files, but
    this mode does not restrict its network.
- Tool commands (`lint`, `docs`) run the repository's configured command,
    which on a pull request is code written by the pull request's author. They
    are refused unless `REBOT_LOCAL_UNSAFE=1`. Set it only for repositories
    whose contributors you trust, and never on a public repository.

## Design spike S1

`scripts/spike_s1.py` dispatches a workflow as the App, to check that the App
then receives the run's `workflow_run` events:

```bash
uv run python scripts/spike_s1.py grAItools/preserf --ref main
```

It uses `REBOT_APP_ID` and `REBOT_PRIVATE_KEY_FILE`, and prints the workflow
file to add first if the repository does not have it. Then watch the smee.io
page for a `workflow_run` delivery with action `completed`.
