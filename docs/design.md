# rebot design

Status: draft for review · 2026-12-06

rebot is a GitHub App that lets developers trigger development and review tasks
(lint, docs build, PR risk evaluation, shallow and thorough reviews, free-form
questions to a coding agent) by mentioning the bot in a comment. This document
describes the architecture of the first version and the seams that later
versions rely on. Background research is in
`reports/GitHub bot frameworks comparison.md`.

## 1. Goals and non-goals

### Goals

- G1. Trigger tasks with `@rebot <command> [args]` in issue and PR comments.
- G2. Acknowledge every request within about a second, echoing how the request
  was interpreted, before any slow work starts.
- G3. Run on free infrastructure: an always-on frontend on one host, heavy work
  on another service. The first heavy-work service is GitHub Actions.
- G4. Moving heavy work to a different place (same host as the frontend, or a
  third-party host) is a configuration change, not a code change.
- G5. Share logic centrally. A target repository carries only a small workflow
  stub, a config file and its own inference API key.
- G6. Each repository chooses its own agent, inference provider, model and key.
- G7. One Python codebase.

### Non-goals for the first version

- N1. Commands that write to the repository (pushing fixes, opening PRs). All
  v1 commands read the repository and report in a comment.
- N2. A remote executor implementation. The design reserves it (section 9.3).
- N3. Private repositories. Nothing prevents them, but limits and costs were
  only analysed for public ones.
- N4. Mentions in PR review comments (inline on a diff) and review bodies. v1
  handles `issue_comment` only, which covers issues and PR conversations.
- N5. A database, queue or cache service.

## 2. Assumptions

- A1. Target repositories are public, so standard GitHub-hosted runners are
  free and unlimited for them.
- A2. The frontend host is always on (Northflank Sandbox). The design tolerates
  restarts but not routine sleeping.
- A3. A workflow run takes roughly 10–60 s to start. That is acceptable because
  the acknowledgement does not wait for it.
- A4. `workflow_dispatch` returns the id of the run it created (GitHub
  changelog, December 2025). If that proves unreliable, correlation falls back
  to the run name (section 6.3).
- A5. PR content, comment text and anything an agent reads are untrusted.

## 3. Overview

```
            GitHub
              │ issue_comment webhook
              ▼
┌──────────────────────────────────────────────┐
│ FRONTEND  (FastAPI + githubkit, always on)   │
│  verify → dedupe → parse → authorize         │
│  → acknowledge (reaction + status comment)   │
│  → build Job → executor.submit(job)          │
└───────────────┬──────────────────────────────┘
                │ Executor port (chosen by config per tier)
   ┌────────────┼─────────────────┬──────────────────┐
   ▼            ▼                 ▼                  ▼
 inline       local            actions            remote
 (in the      (subprocess on   (workflow_dispatch (reserved,
 frontend)    the same host)   to the target      not built
                               repo's stub)       in v1)
                │                 │
                ▼                 ▼
        WORKER  `python -m rebot.worker`
        runs the command handler, produces a Result
                │
                ▼ Reporter port
        result reaches the status comment
```

One Python package, `rebot`, has two entry points: the frontend (an ASGI app)
and the worker (a CLI). They share the command registry, the job and result
models and the GitHub client wrapper. One Docker image contains both.

## 4. Components

### 4.1 Mention and command grammar

```
@rebot <command> [args...]
```

- The mention must be the first token on a line. Lines inside fenced code
  blocks and quoted lines (`>`) are ignored.
- Only `issue_comment` events with action `created` are processed. Edits are
  ignored, so editing a comment never re-runs a command.
- Comments authored by the bot itself, or by any `Bot` account, are ignored.
- The first word after the mention must be a registered command. An unknown
  word gets a usage reply; it never falls through to an LLM.
- One command per comment in v1: the first matching line wins.

Initial commands:

| Command | Tier | Kind | Purpose |
|---|---|---|---|
| `help` | inline | — | List commands enabled for this repository |
| `status` | inline | — | Show running jobs for this PR |
| `cancel [job]` | inline | — | Cancel a running job |
| `lint` | heavy | tool | Run the repository's configured lint command |
| `docs` | heavy | tool | Build the docs with the configured command |
| `risk` | heavy | agent | Evaluate the risk of the PR |
| `review [shallow\|deep]` | heavy | agent | Review the PR; default `shallow` |
| `ask <prompt>` | heavy | agent | Free-form prompt to the coding agent |

### 4.2 Command registry

Each command is a declarative record plus a handler:

```python
@dataclass(frozen=True)
class CommandSpec:
    name: str
    tier: Tier                  # INLINE or HEAVY; routing key for the executor
    kind: Kind | None           # TOOL or AGENT for heavy commands
    min_permission: Permission  # WRITE by default
    pr_only: bool
    parse_args: Callable[[str], Args]   # raises UsageError
    describe: Callable[[Args], str]     # text echoed in the acknowledgement
```

The frontend uses everything except the handler body. The worker looks up the
handler by name. `tier` is the only thing the frontend uses to pick an
executor, so adding a tier later (for example a `light` tier that runs quick
LLM calls on the frontend with a central key) needs no change to commands.

### 4.3 Frontend pipeline

1. **Verify** the webhook HMAC signature (`githubkit.webhooks.verify`).
2. **Dedupe** on `X-GitHub-Delivery` with an in-memory LRU. A restart can let a
   redelivered event through twice; the per-PR concurrency group in the
   workflow (section 5.2) bounds the damage to one cancelled run.
3. **Parse** the comment body with the grammar above. No mention: return 200
   and stop.
4. **Load config** from `.github/rebot.yml` on the repository's default branch
   (section 7). Cached in memory for a short time.
5. **Authorize**: call the collaborator-permission API for the commenter and
   require the command's `min_permission` (default `write`).
   `author_association` is used only as a cheap pre-filter to skip the API call
   for obvious non-collaborators.
6. **Acknowledge** (section 4.4).
7. **Submit** the job to the executor selected for the command's tier.
8. On submit failure, edit the status comment to say so.

The HTTP handler returns 200 to GitHub right after step 1 and runs the rest as
a background task, so GitHub's 10-second delivery limit is never at risk.

### 4.4 Acknowledgement and status comment

For every accepted command the frontend adds an 👀 reaction to the triggering
comment and posts one **status comment**:

> **rebot** · thorough review of `abc1234` · agent `opencode` · requested by @user
> Status: queued → [run](…)

The status comment is the job's record. It carries a hidden HTML marker with
the job id, executor name and external run id. All later updates edit this one
comment: `queued → running → done | failed | cancelled`. The final edit
contains the result. No other state is stored anywhere.

Rejections also reply, briefly: unknown command (usage), insufficient
permission, command disabled in config, repository not set up (with the stub
snippet to add).

### 4.5 Job envelope

The only contract between frontend and worker. Versioned, JSON-serialisable,
no secrets.

```python
class Job(BaseModel):
    schema_version: Literal[1]
    id: str                    # ULID
    command: str
    args: dict[str, Any]
    repo: str                  # owner/name
    installation_id: int
    issue_number: int
    is_pull_request: bool
    head_sha: str | None       # PR head at the time of the comment
    base_sha: str | None
    requester: str
    trigger_comment_id: int
    status_comment_id: int
    created_at: datetime
```

`head_sha` is captured when the comment is processed and the worker checks out
exactly that commit, so a push after the command cannot change what is run.

### 4.6 Executor port

```python
class Executor(Protocol):
    name: str
    async def submit(self, job: Job) -> JobHandle: ...
    async def cancel(self, handle: JobHandle) -> None: ...
    async def outcome_from_event(self, event: WebhookEvent) -> JobOutcome | None: ...

@dataclass(frozen=True)
class JobHandle:
    executor: str
    external_id: str | None    # e.g. workflow run id
    url: str | None
```

`outcome_from_event` is how failure detection stays behind the port: the
frontend hands every non-comment webhook to the executors, and whichever
recognises it returns a `JobOutcome`. The rest of the bot only sees "job
finished with this result" or "job failed".

Selection is by environment variable per tier: `REBOT_EXECUTOR_INLINE=inline`
(fixed), `REBOT_EXECUTOR_HEAVY=actions | local`. A repository may not override
the executor in v1.

| Executor | `submit` | Outcome arrives via | v1 |
|---|---|---|---|
| `inline` | Calls the handler in the frontend process | Return value | yes |
| `local` | Spawns `python -m rebot.worker` as a subprocess | Process exit + result file | yes |
| `actions` | `workflow_dispatch` on the target repo's stub | `workflow_run` webhook + artifact | yes |
| `remote` | Signed HTTP POST to a worker service | Signed callback | reserved |

`local` exists in v1 for three reasons: end-to-end tests without GitHub
Actions, proof that the worker does not depend on Actions, and it is most of
the single-host deployment.

### 4.7 Worker

```
python -m rebot.worker --job <json | @file> --result <path>
```

Inputs are explicit and platform-neutral: the job envelope, a GitHub token
(`REBOT_GITHUB_TOKEN`), the model key (`REBOT_LLM_API_KEY`) and a workspace
directory. The worker core never reads `GITHUB_*` variables; a thin Actions
wrapper in the reusable workflow maps the Actions environment onto these
inputs.

The worker:

1. Validates the job and loads the repository config (from the default branch,
   never from the PR head).
2. Prepares the workspace: checkout of `head_sha` with credentials not
   persisted.
3. Runs the handler. Tool commands run the configured shell command. Agent
   commands build a prompt and invoke the configured agent CLI headless
   (`claude -p …` or `opencode run …`).
4. Writes a `Result` to the result path and exits 0 for any handled outcome,
   including "lint found problems". A non-zero exit means the worker itself
   broke.

```python
class Result(BaseModel):
    schema_version: Literal[1]
    job: Job                   # echoed so the reporter needs nothing else
    status: Literal["success", "failure", "error"]
    summary_md: str            # shown in the status comment
    details_md: str | None     # collapsed section; truncated to fit a comment
```

### 4.8 Reporter port

How a `Result` reaches the status comment depends on where the worker ran.

- **Actions**: the workflow uploads `result.json` as an artifact. The frontend
  receives `workflow_run` (completed), downloads the artifact and edits the
  status comment. The worker needs no write token at all.
- **Local**: the frontend reads the result file when the subprocess exits and
  edits the status comment.
- **Remote** (reserved): signed callback to the frontend, same handling.

In all three the frontend does the write, as the bot identity, and treats the
result text as untrusted: it enforces a length limit and neutralises
`@mentions` so a result cannot ping people or trigger bots.

The cost is that the frontend must be reachable when a job finishes. If it
misses the `workflow_run` event, a sweep at startup lists recent runs of the
stub workflow in repositories with open status comments. Mid-run progress
updates are not possible in v1.

## 5. GitHub Actions executor

### 5.1 Stub in each target repository

```yaml
# .github/workflows/rebot.yml
name: rebot
run-name: rebot ${{ inputs.tag }}
on:
  workflow_dispatch:
    inputs:
      job: { description: Job envelope (JSON), required: true }
      tag: { description: Correlation tag, required: true }
permissions:
  contents: read
jobs:
  run:
    uses: graitools/rebot/.github/workflows/worker.yml@v1
    with:
      job: ${{ inputs.job }}
    secrets:
      LLM_API_KEY: ${{ secrets.REBOT_LLM_API_KEY }}
```

The stub pins a tag the rebot maintainers control (`v1`), so worker upgrades
need no change in target repositories. A repository that prefers strictness can
pin a commit SHA instead.

The frontend dispatches the stub on the default branch with the job envelope
and a short `tag` (`<job id>/<issue number>/<status comment id>`). The tag
appears in the run name, which is the fallback for correlating a run with its
job when no artifact was produced.

v1 does not install the stub automatically, because that would need
`contents: write` and `workflows: write` on every installation. When the stub
is missing, the bot replies with the snippet to add.

### 5.2 Central reusable workflow

`graitools/rebot/.github/workflows/worker.yml` holds all the logic. It has two
jobs and runs exactly one, chosen by the command's kind:

- **`tool`** — for commands that execute repository code (`lint`, `docs`).
  Receives no secrets. `permissions: contents: read`. Checks out `head_sha`
  with `persist-credentials: false`. Does not use `actions/cache`.
- **`agent`** — for commands that call a model (`risk`, `review`, `ask`).
  Receives `LLM_API_KEY`. Never executes repository code: the agent runs with
  an allowlist of read-only tools (read, grep, glob, git log/diff) and no shell.

Both jobs install a pinned release of the `rebot` package (the version is
written into the workflow file at release time), run the worker, and upload
`result.json`. Both set `timeout-minutes` and a concurrency group
`rebot-<repo>-<issue>-<command>` with `cancel-in-progress: true`, so repeating
a command replaces the older run.

All third-party actions are pinned to commit SHAs. Values from the job
envelope are passed to steps through `env:`, never interpolated into `run:`.

### 5.3 Why results go through an artifact

Alternatives for getting the result back, and why they were not chosen:

| Alternative | Problem |
|---|---|
| Worker posts with the run's `GITHUB_TOKEN` | Posts as `github-actions[bot]`, not the bot; requires a write token in a job that handles untrusted input |
| Frontend passes an installation token as a workflow input | Inputs are visible in the run UI of a public repository |
| App private key stored as a secret in each repo | Spreads the App's master credential |
| Worker exchanges an OIDC token with the frontend for a scoped installation token | Sound, and the route to write commands later (section 10); more moving parts than v1 needs |

## 6. Job lifecycle

### 6.1 Normal flow (heavy command, Actions executor)

1. User comments `@rebot review deep`.
2. Frontend verifies, parses, authorizes; adds 👀; posts the status comment
   (`queued`).
3. Frontend dispatches the stub; stores the returned run id and URL in the
   status comment.
4. `workflow_run` (in_progress) arrives; status becomes `running`.
5. Worker runs, uploads `result.json`.
6. `workflow_run` (completed) arrives; frontend downloads the artifact and
   writes the result into the status comment (`done` or `failed`).

### 6.2 Failure cases

| Failure | Detection | User sees |
|---|---|---|
| Stub missing or dispatch rejected | `submit` raises | Status comment: setup instructions or error |
| No API key configured | Worker returns `error` result | "No `REBOT_LLM_API_KEY` secret is configured" |
| Worker crashes or times out | `workflow_run` completed without a valid artifact | "Job failed", with a link to the run |
| Frontend down when the run completes | Startup sweep | Result appears late |
| Duplicate delivery | Delivery-id LRU; concurrency group | At most one cancelled run |
| Run cancelled by a newer command | `workflow_run` conclusion `cancelled` | Status: cancelled |

### 6.3 Correlation

Primary: the run id returned by the dispatch call, stored in the status
comment marker; and the `Result.job` echo in the artifact. Fallback: the `tag`
in the run name, which carries the issue number and status comment id.

## 7. Repository configuration

`.github/rebot.yml`, read from the **default branch only**. A PR cannot change
the provider, the base URL or the commands that run.

```yaml
version: 1
agent: opencode              # opencode | claude-code
provider: openrouter         # mapped by the worker to the agent's env vars
model: anthropic/claude-sonnet-5.5
base_url: null               # optional gateway URL
commands:
  lint: { run: "ruff check ." }
  docs: { run: "make -C docs html" }
  review: { enabled: true }
  ask: { enabled: true, min_permission: write }
```

The API key is always the Actions secret `REBOT_LLM_API_KEY`. The worker maps
`provider` to whatever variables the chosen agent expects.

A missing config file means only `help` works; the reply explains the setup.

## 8. Security model

- **Who may trigger.** Collaborator-permission API, `write` or higher by
  default, configurable per command, never lower than `read` for agent
  commands.
- **Config trust.** Read from the default branch only (section 7).
- **Untrusted code.** PR code runs only in the `tool` job, which has no
  secrets and a read-only token. This holds for fork PRs too, because the run
  is always a `workflow_dispatch` in the base repository.
- **Untrusted text.** The agent reads PR content while holding the model key.
  Mitigations: no shell tool, read-only tool allowlist, the key is passed only
  to the agent process. Residual risk: GitHub-hosted runners do not restrict
  network egress, so a tool that can fetch URLs must stay off the allowlist.
- **No write token in workers.** Results travel as an artifact; only the
  frontend writes to GitHub.
- **Result handling.** Length-limited, mentions neutralised, rendered as
  Markdown inside a collapsed section.
- **Workflow hygiene.** SHA-pinned actions, minimal `permissions:`, values via
  `env:`, `persist-credentials: false`, no cache in the tool job.
- **Self-trigger guard.** The bot ignores comments from `Bot` accounts.
- **Secrets held.** Frontend: App private key and webhook secret. Target
  repository: its own model key. The frontend holds no model keys.

App permissions: `metadata: read`, `contents: read`, `issues: write`,
`pull_requests: write`, `actions: write`. Events: `issue_comment`,
`workflow_run`.

## 9. Deployment topologies

### 9.1 Free split (v1 default)

Frontend on Northflank Sandbox, `REBOT_EXECUTOR_HEAVY=actions`. Heavy work on
each target repository's GitHub-hosted runners.

### 9.2 Single host

Same image on a host with enough resources (for example an Oracle Always Free
VM), `REBOT_EXECUTOR_HEAVY=local`. Model keys then come from the host's
environment, keyed by installation, instead of Actions secrets. The host must
supply the isolation that Actions gives for free: one container per job, no
shared state, restricted network.

### 9.3 Remote executor (reserved)

A `remote` executor POSTs the signed job envelope to a worker service on
another provider, which runs the same worker entry point and calls back with
the `Result`. What v1 does to keep this cheap to add:

- The worker takes all inputs explicitly and never assumes Actions.
- The job envelope is complete without calling back to the frontend.
- Failure detection and result delivery sit behind the executor and reporter
  ports.

Open points to settle when it is built: where per-repository model keys live
outside Actions secrets, how the worker gets a repository token (frontend-minted
and scoped, with a refresh path for long runs), and sandboxing.

## 10. Later extensions the design leaves room for

- Write commands (agent pushes a fix): OIDC token exchange between the Actions
  job and the frontend for a scoped installation token.
- A `light` tier with a central default key on the frontend, for results in
  seconds.
- PR review comments and review bodies as triggers.
- Automatic stub installation by PR.
- Check runs in addition to the status comment.

## 11. Package layout

```
rebot/
  commands/        registry, specs, handlers (lint, docs, risk, review, ask)
  grammar.py       mention detection and command parsing
  models.py        Job, Result, JobHandle, JobOutcome
  config.py        .github/rebot.yml schema and loader
  github.py        thin wrapper over githubkit (the only module importing it)
  frontend/        FastAPI app, pipeline, status comment rendering
  executors/       inline.py, local.py, actions.py
  worker/          CLI, workspace preparation, agent runners
  agents/          claude_code.py, opencode.py
.github/workflows/worker.yml     central reusable workflow
tests/
```

githubkit is pinned to an exact version and imported in one module only, so it
can be replaced without touching commands.

## 12. Testing

- Unit: grammar (mentions in code blocks, quotes, unknown commands), config
  validation, status comment rendering, result sanitising.
- Frontend: recorded webhook fixtures against a mocked GitHub API.
- End to end without Actions: `local` executor with a fake agent binary.
- Actions: a sandbox repository with the stub, exercised manually and by a
  scheduled smoke test.

## 13. Risks and open questions

- R1. Whether the dispatch call's returned run id is reliable enough to drop
  the run-name fallback. Verify in a spike.
- R2. Artifact download from the frontend needs `actions: read`, which
  `actions: write` includes; confirm for installation tokens.
- R3. `@rebot` may not autocomplete in GitHub's mention picker, and the App
  slug `rebot` may be taken. The mention name is configurable.
- R4. Agent tool allowlists differ between Claude Code and opencode; the
  "no shell, read-only" profile must be verified for each.
- R5. Northflank Sandbox's free CPU and RAM are unpublished; the frontend's
  footprint (about 50–70 MB) should fit, but this is unmeasured there.
- R6. A reusable workflow called across organisations must be public or
  explicitly shared; rebot's repository is assumed public.
