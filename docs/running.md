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
| `REBOT_EXECUTOR_HEAVY`   | no       | `actions`, `local`, or unset: heavy commands are then refused      |
| `REBOT_RECOVERY_MINUTES` | no       | Minutes between recovery runs; default `10`, `0` turns them off    |
| `REBOT_JOBS_DIR`         | local    | Directory for per-job files                                        |
| `REBOT_LOCAL_LAUNCHER`   | no       | Command prefix that runs the worker in a container                 |
| `REBOT_LOCAL_UNSAFE`     | no       | `1` allows commands that run repository code without a launcher    |
| `REBOT_MODEL_KEYS_FILE`  | no       | JSON file mapping `owner/repo` to that repository's model API key  |

## Recovery

When the frontend starts, and every `REBOT_RECOVERY_MINUTES` after that, it
looks through every repository the App is installed on for jobs that were
left unfinished, and asks GitHub to send again the webhook deliveries of the
last three days that never got a success response. After a long stop this can
produce late replies to old mentions. Set `REBOT_RECOVERY_MINUTES=0` to turn
recovery off.

## Heavy commands on GitHub Actions

With `REBOT_EXECUTOR_HEAVY=actions` each heavy command runs as a workflow run
in the repository that asked. The repository needs, on its default branch:

1. `.github/rebot.yml`, as above.
1. The stub workflow: copy `deploy/stub/rebot.yml` from the rebot repository
    to `.github/workflows/rebot.yml`. Keep the file name and the input names.
1. For agent commands, a repository secret `REBOT_LLM_API_KEY` holding the
    model API key.
1. An Actions policy that allows the `grAItools/rebot` reusable workflow and
    the actions it uses.

A repository without the stub gets these steps as the reply to its first
heavy command. The stub's `permissions` block is the most a job can do in the
repository; the frontend never sees the model key.

A tool command and an agent command have each run end to end this way. See
section 14 of the [design](design.md) for what is still untested.

## Instructions for the agent

A repository can add its own instructions to `risk`, `review` and `ask`, for
example its conventions or what a review should concentrate on. Put them in
`.github/rebot.yml`, inline or in a file:

```yaml
commands:
  review: { instructions_file: .github/rebot/review.md }
  ask: { instructions: "Answer in one paragraph." }
```

- The instructions are added to rebot's own prompt; they do not replace it.
- Inline text may be up to 16,000 characters. A file may be up to 16 KiB of
    UTF-8 text, and its path is given from the repository root.
- Both the configuration and the file are read from the default branch, at
    the same commit. A pull request that edits the file does not change its
    own run; the new text applies once it is merged.
- If the file is missing or cannot be used, the command fails with a message
    that names the setting.

Do not point the agent at other files for its instructions ("follow
`CONTRIBUTING.md`"). The agent reads those files from the pull request, so
whoever opens a pull request could then instruct it. Write what the agent
should do in the instructions themselves.

## Starting your own workflows with `run`

rebot's command list is fixed; a repository cannot add commands. What it can
do is let the bot start its own GitHub Actions workflows: `@rebot run <name>`
starts a workflow that the repository has listed, and the bot's comment shows
whether the run is queued, running or finished, with a link to it.

List the workflows in `.github/rebot.yml`:

```yaml
workflows:
  typecheck: { file: typecheck.yml, summary: Type-check the pull request. }
  preview: { file: preview.yml, summary: Deploy a preview., min_role: maintain }
```

- `file` is a file name in `.github/workflows`. `summary` is shown by `help`.
- `min_role` is optional. Without it the `run` command's role applies
    (`write`, or `commands.run.min_role`). It cannot be lower than `triage`.
- `commands: { run: { enabled: false } }` turns `run` off.

`workflows:` needs a worker that knows the key. If your stub pins a rebot
release older than this feature, update the pin first; otherwise `lint`,
`review` and the other worker commands fail with a configuration error.

The workflow must accept a manual dispatch with one input called `rebot`. A
sketch (adapt the steps; this exact file has not been run):

```yaml
on:
  workflow_dispatch:
    inputs:
      rebot: { description: Set by rebot, required: false }
jobs:
  typecheck:
    runs-on: ubuntu-latest
    env:
      HEAD_SHA: ${{ fromJSON(inputs.rebot).head_sha }}
    steps:
      - uses: actions/checkout@v6
        with: { ref: "${{ env.HEAD_SHA }}", persist-credentials: false }
      - run: uv run mypy src
```

The input is a JSON object with `version`, `name`, `job_id`, `issue_number`,
`is_pull_request`, `head_sha`, `base_sha` and `requester`. The two commits are
`null` when the command was written on an issue. Nothing else from the comment
is passed on: `run` takes the name and no other argument.

What rebot guarantees, and what it does not:

- The workflow that starts is one the default branch's configuration lists,
    and its definition is the default branch's. A pull request cannot change
    either.
- Only people with the required role can start it through the bot. Anyone
    with write access can still start it from the Actions tab, so a role above
    `write` does not protect it; a role of `triage` lets people start it who
    could not do so themselves.
- The bot reports the run's conclusion in fixed words. It reads no output from
    the run. If the workflow should say more, let it post its own comment.
- **What the workflow does is yours to secure.** It runs with your
    repository's secrets and whatever permissions it declares. If it checks out
    `head_sha` and runs that code, the pull request's code runs next to those
    secrets. For a pull request from a fork, typing `run` is therefore an "ok
    to test": look at the commit first. Give such workflows no secrets and
    minimal `permissions:`.
- The limit on concurrent jobs does not count these runs. Use `concurrency:`
    in the workflow if repeated runs should replace each other.
- If the bot loses track of a run (it restarted at the wrong moment), it says
    so and does not start the workflow again.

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
