# Review of `docs/design.md` (rebot design, draft 2026-12-06)

Reviewer: independent; did not write the design. Review date: 2026-12-06.
Scope: requirements fit, GitHub-platform mechanics checked against primary sources, and the soundness of the design itself.

## Verdict

**APPROVED WITH REQUIRED CHANGES**

The overall shape is right. A thin, always-on FastAPI router acknowledges a request and dispatches heavy work behind an executor port. GitHub Actions is the first worker, configuration comes from the default branch, and the frontend is the only writer. Most of the platform mechanics the design depends on exist and behave as assumed.

The design is not ready to implement as written, for three reasons:

1. **Security.** The agent job's central claim, "never executes repository code", is false for both agent CLIs as specified. Both load project configuration from the PR checkout, and that configuration can run commands while the model key is in the environment. The tool job runs untrusted PR code with default-branch cache *write* access. Results and run correlation are trusted more than they should be.
2. **Statelessness.** The design says the status comment is the only state, but the recovery parts cannot be built from what it describes. Lost requests, lost `workflow_run` events, lost local jobs and concurrent comment edits are either not covered or not implementable as written. The citation and semantics of the "dispatch returns a run id" claim are also wrong (see M2).
3. **Single host without code change (requirement 3).** This is not met yet. The local executor has no isolation hook, no source for per-repo keys and no token story. The tool/agent secret split exists only in Actions YAML.

None of these needs a different architecture. All are fixable inside the current structure.

---

## Requirements check

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Tasks (lint, docs, risk, shallow/deep review, …) triggered by mentioning the bot; first word is a deterministic command; one command is a free-form prompt | **Met, with defects** | Grammar (§4.1) is deterministic, unknown words never reach the LLM, and `ask` is the free-form command. Defects: the concurrency group makes a second `ask` cancel the first (RC10), and a long `ask` prompt can overflow the dispatch input limit (RC10). Inline review comments are excluded (N4). That is acceptable for v1 but should be stated to the owner as a scope cut. |
| 2 | Immediate reaction to every request showing it was understood; result may come later | **Partially met** | The 👀 reaction plus a status comment that echoes the interpretation is good. But "every request" fails in three cases: a crash between the early `200` and the acknowledgement, any frontend outage, and a missed `workflow_run` while the frontend is up (only a startup sweep exists). GitHub does not redeliver automatically. See RC6. |
| 3 | Free infrastructure, public repos; frontend and heavy worker separable; later everything on one host **without changing bot code** | **Partially met** | Separation (Northflank + Actions) is met. Single-host-by-config is not. `local` spawns the worker as a plain subprocess on the host that holds the App private key, and §9.2 pushes isolation onto "the host" with no hook in the code. Per-installation model keys ("keyed by installation") and the worker's GitHub token for `local` are unspecified. The tool/agent secret split is encoded only in `worker.yml`. Each gap would force a code change later. See RC8. |
| 4 | Coding agents: opencode with third-party providers, or Claude Code | **Met in principle; sandboxing unverified** | Both are supported via `claude -p` / `opencode run`. The "read-only, no shell" profile is unspecified, and as written it is unsafe (RC1, RC2). The design should also say that Claude Code through third-party gateways (OpenRouter) is reliable only for Claude models (the research report says the same), so opencode is the route for non-Anthropic models. |
| 5 | Share as much as possible centrally; each repo uses its own provider and key | **Met for Actions; unspecified for local/remote** | The reusable workflow, the pinned package and a per-repo `REBOT_LLM_API_KEY` secret meet this for Actions. For `local`, the key source is hand-waved (RC8). Note that §10's "light tier with a central default key" conflicts with this requirement. Mark it as opt-in only. |
| 6 | Single Python codebase; frontend on an always-on free host (Northflank Sandbox) | **Met** | One package with two entry points and one image. YAML stubs and the agent CLIs are not "a second codebase". Northflank's free CPU/RAM is unpublished (R5), which is acceptable for a ~70 MB router. |
| 7 | Remote executor stays a real option; v1 builds only Actions (plus inline and local) | **Mostly met** | The worker CLI takes explicit inputs and the job envelope is self-contained, both good. The port leaks Actions shapes: `outcome_from_event(WebhookEvent)` is GitHub-webhook-shaped, recovery (the sweep) is described only for Actions, and the secret and cache policy lives in Actions YAML. See RC6(d) and RC8. |

---

## Mechanics verified

| # | Claim the design relies on | Finding | Source | Result |
|---|---|---|---|---|
| M1 | `workflow_dispatch` via an App installation token needs `actions: write` | Listed under Repository permissions for "Actions": `POST …/actions/workflows/{id}/dispatches` needs Actions (write). The workflow file must exist on the default branch. | https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps ; https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows | CONFIRMED |
| M2 | A4: "`workflow_dispatch` returns the id of the run it created (GitHub changelog, December 2025)" | Wrong date and incomplete. The feature shipped on **2026-02-19**. The December 2025 entry only raised the input limit to 25. Under API version `2022-11-28`, which applies when no `X-GitHub-Api-Version` header is sent, the response is still `204` unless the body sets **`return_run_details: true`**; it then returns `200 {workflow_run_id, run_url, html_url}`. Under API version **`2026-03-10`** the endpoint always returns `200` with these fields. In githubkit's generated client for 2026-03-10 (`githubkit-schemas-2026-03-10` 26.12.1), `create_workflow_dispatch` has no `return_run_details` keyword, so behaviour depends on the API version githubkit sends. | https://github.blog/changelog/2026-02-19-workflow-dispatch-api-now-returns-run-ids ; https://raw.githubusercontent.com/github/rest-api-description/main/descriptions/api.github.com/api.github.com.json and `…/descriptions-next/api.github.com/api.github.com.2026-03-10.json` (path `/repos/{owner}/{repo}/actions/workflows/{workflow_id}/dispatches`) ; https://github.blog/changelog/2026-03-10-rest-api-version-2026-03-10-is-now-available ; wheel inspection of githubkit 0.17.1 / githubkit-schemas 26.12.1 | CORRECTED |
| M3 | Inputs can carry the job envelope | At most 25 top-level inputs, and **the whole inputs payload is capped at 65,535 characters**. The design does not mention the size cap. A comment can itself be 65,536 characters, so an `ask` prompt can overflow. | https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax (`on.workflow_dispatch.inputs`) | CONFIRMED (size limit missing from design) |
| M4 | §5.3: "Inputs are visible in the run UI of a public repository" | GitHub shows no native inputs panel on a run page. Inputs are readable by every step through the `inputs` / `github.event.inputs` context, which includes PR code in the tool job, and they are not masked if logged. The conclusion "never pass a token as an input" is right, but for a different reason. | https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow ; https://github.blog/changelog/2022-06-09-github-actions-inputs-unified-across-manual-and-reusable-workflows/ | CORRECTED (reason), conclusion stands |
| M5 | Reusable workflow called from another org's public repo | Allowed if the called workflow is public **and the caller's repository/org Actions policy allows actions and reusable workflows from outside**. Repos restricted to "owner-only actions" will fail. The SHA-pinned actions that `worker.yml` uses must also be allowed by the caller's policy. | https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations | CONFIRMED with condition (design R6 covers only the callee side) |
| M6 | Passing a secret to a cross-org reusable workflow | Named secrets (`secrets: LLM_API_KEY: …`) work and reach only the directly called workflow. The design correctly avoids `inherit`. Workflow-level `env` is not propagated. | same as M5 ; https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows | CONFIRMED |
| M7 | Permissions inheritance | The `GITHUB_TOKEN` permissions in a called workflow can only stay the same or be reduced, never raised. The stub's `contents: read` is therefore the ceiling for the worker. Whether that is enough to read PR/issue metadata via the API on a public repo is unverified (RC10). | same as M5 | CONFIRMED |
| M8 | `run-name` using inputs; title visible to the frontend | `run-name` may use the `github` and `inputs` contexts. `workflow_run.display_title` carries it, and the payload also has `path`, `event`, `head_branch`, `actor`, `triggering_actor`, `conclusion`, `run_attempt` and `referenced_workflows`. | workflow-syntax page (M3) ; `workflow-run` schema in rest-api-description | CONFIRMED |
| M9 | Concurrency groups in reusable workflows | Allowed. The `github` context in a called workflow is the caller's. Do not use the same group in caller and callee with `cancel-in-progress: true`, because that cancels the run itself. Concurrency expressions may use `github`, `inputs` and `vars`. | reusing-workflow-configurations (M5) ; workflow-syntax (M3) | CONFIRMED |
| M10 | `workflow_run` webhooks reach the App for dispatch-triggered runs | The `workflow_run` event is available to Apps. It needs **Actions (read)** (included in write) and a subscription to the "Workflow run" event. Activity types are `requested`, `in_progress` and `completed`. No exception is documented for runs dispatched by the App itself; the `GITHUB_TOKEN` "no new runs" rule concerns triggering workflows, not webhook delivery. Delivery for App-dispatched runs is not stated explicitly. The App also receives `workflow_run` for **every** workflow in every installed repo. | https://docs.github.com/en/webhooks/webhook-events-and-payloads#workflow_run | CONFIRMED (permission/event); delivery for self-dispatched runs: UNVERIFIABLE from docs (spike) |
| M11 | R2: artifact download with an installation token | `GET …/actions/artifacts/{id}/zip` and `GET …/runs/{run_id}/artifacts` need Actions (read), which write includes. Download is a **302 to a URL valid for 1 minute**. Expired artifacts return **410**. | permissions page (M1) ; REST description for `/repos/{owner}/{repo}/actions/artifacts/{artifact_id}/{archive_format}` | CONFIRMED (R2 can be closed) |
| M12 | A called workflow can pin its own `rebot` version | Yes, by construction: the content of `worker.yml` at the referenced tag/SHA is fixed, so a version written into it is fixed. Caveat: `@v1` is a moving tag, so target repos receive new worker versions without notice, while SHA-pinned repos lag. Frontend/worker version skew therefore needs a policy (optional suggestion S2). | reusing-workflow-configurations (M5) | CONFIRMED |
| M13 | Collaborator-permission API as the gate | Needs Metadata (read). `permission` returns only the **legacy** values `admin`/`write`/`read`/`none`, with **`maintain` mapped to `write` and `triage` mapped to `read`**. `role_name` carries the real role, including custom roles. A non-collaborator gets 404 per the docs. | https://docs.github.com/en/rest/collaborators/collaborators#get-repository-permissions-for-a-user ; permissions page | CONFIRMED with correction (the design's `Permission` enum must use `role_name` to distinguish triage/maintain) |
| M14 | What the API returns for an arbitrary user on a **public** repo | Commonly reported as `read`, not 404. Not documented, and not testable from this environment. | https://github.com/orgs/community/discussions/122513 (indirect) | UNVERIFIABLE; the design must be safe either way (RC9) |
| M15 | Reactions and status comments | Reaction on an issue comment: Issues (write). Create/edit issue comment: Issues (write) or Pull requests (write). Getting a PR (for `head_sha`): Pull requests (read). The App's permission list covers all of these. | permissions page | CONFIRMED |
| M16 | Events created by an App token | Comments posted with an App installation token **do** trigger `issue_comment` workflows in the target repo and are delivered to the App's own webhook, so the self-filter is required (the design has it). `GITHUB_TOKEN`-created events do not create runs, except `workflow_dispatch`/`repository_dispatch`. | https://docs.github.com/en/actions/concepts/security/github_token | CONFIRMED |
| M17 | Fork PRs under `workflow_dispatch` | The run executes in the base repo on the default-branch ref, with base-repo secrets and no fork-approval gate. `actions/checkout` v7's fork-code refusal applies **only** to `pull_request_target` and `workflow_run`, not `workflow_dispatch`, so checkout of a fork head SHA is not blocked. Not verified: whether `checkout` with `ref: <fork head sha>` can fetch that object from the base repo without first fetching `refs/pull/N/head`. | https://github.com/actions/checkout ; events-that-trigger-workflows | CONFIRMED (no block); SHA fetch UNVERIFIABLE (spike) |
| M18 | "Does not use `actions/cache`" makes the tool job cache-safe | **False.** `workflow_dispatch` is a *trusted* trigger: when `cache-mode` is omitted it gets **write** access to the default branch's cache scope, which every branch can restore. Untrusted PR code in the job can write those caches without `actions/cache` being in the YAML. Fix: `cache-mode: none` (workflow or job key). | https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching | CORRECTED |
| M19 | Claude Code headless tool restriction | `--allowedTools` only **auto-approves**; it does not restrict. `--tools "Read,Grep,Glob"` restricts the built-in set. `--disallowedTools "mcp__*"` removes MCP tools. `--strict-mcp-config` ignores `.mcp.json`. `--restricted` (v2.1.248+) removes WebFetch and command tools, confines file tools to the working directories, and loads only managed settings and `--settings`, so it ignores the PR's `.claude/settings.json` hooks. `--bare` skips CLAUDE.md, hooks, skills and MCP discovery. `--max-turns` exists. | https://code.claude.com/docs/en/cli-reference | CONFIRMED (design's "allowlist" wording must name `--tools`/`--restricted`, not `--allowedTools`) |
| M20 | opencode headless tool restriction | Permission rules support `allow`/`ask`/`deny` per action (`read`, `edit`, `glob`, `grep`, `shell`, `webfetch`, `websearch`, `external_directory`, `execute`, MCP tools, …). The **base policy allows everything**, and "the default policy allows `external_directory`". `bash`/`task` were renamed `shell`/`subagent` in V2, so V1 and V2 configs differ. Project `opencode.json` / `.opencode/` are discovered upward from the cwd and **can add providers, MCP servers, agents and plugins**. Only the system (managed) config, `/etc/opencode`, overrides them. How `ask` resolves in `opencode run` is undocumented. | https://opencode.ai/docs/permissions/ ; https://opencode.ai/docs/config/ ; https://opencode.ai/docs/cli/ | CORRECTED (the profile is not a simple allowlist; project config is a code-execution vector) |
| M21 | Lost webhook deliveries | GitHub does **not** automatically redeliver failed deliveries. The App can list and redeliver its deliveries via the API (`/app/hook/deliveries`, JWT auth). | https://docs.github.com/en/webhooks/using-webhooks/handling-failed-webhook-deliveries | CONFIRMED |
| M22 | "githubkit is pinned to an exact version" | `githubkit==0.17.1` declares `githubkit-schemas>=26.5.7` (floating; 26.12.1 is current), and the generated REST code lives in `githubkit-schemas-<api-version>` packages. Pinning githubkit alone does not freeze the generated models. | PyPI wheel metadata for githubkit 0.17.1 and githubkit-schemas 26.12.1 | CORRECTED (pin via a lock file) |

---

## Required changes

### RC1. The agent job must not load project configuration from the PR checkout

**Defect.** §5.2 and §8 claim the agent job "never executes repository code". Both agents load configuration from the checked-out tree, and that configuration can run commands:

- Claude Code: `.claude/settings.json` (hooks run shell commands, and permission rules can allow `Bash(*)`), `.mcp.json` (stdio MCP servers are local processes), skills and commands, and `CLAUDE.md`.
- opencode: `opencode.json` and `.opencode/` (plugins, MCP servers, agents and permission overrides), plus `AGENTS.md`. It discovers these upward from the cwd (M20).

A fork PR that adds a hook or plugin therefore gets code execution in the job that holds `LLM_API_KEY`, which is exactly what the tool/agent split was meant to prevent.

**Fix.** Specify a concrete, version-pinned sandbox profile per agent in `rebot/agents/*` and treat it as part of the security model:

- **Claude Code.** Run `claude -p --restricted --tools "Read,Grep,Glob" --disallowedTools "mcp__*" --strict-mcp-config --max-turns N --output-format json`, with `--settings` pointing at a worker-owned file. Pin the CLI version (≥ 2.1.248 for `--restricted`).
- **opencode.** Pin the major version (V1 and V2 permission keys differ). Write a **managed/system config** (`/etc/opencode/…`) that denies `shell`, `edit`, `execute`, `webfetch`, `websearch` and `external_directory`, and forbids project plugins and MCP servers via managed policy. Run with the cwd **outside** the checkout where possible.
- **Both.** Before the agent starts, delete or restore from the base SHA these paths in the workspace: `.claude/`, `.mcp.json`, `opencode.json*`, `.opencode/`, and optionally `CLAUDE.md`/`AGENTS.md`. This is what claude-code-action does.
- **Git access.** Replace "git log/diff" tools with files the worker pre-computes (`pr.diff`, `pr.log`, PR metadata as JSON), so the agent never needs a shell.
- **Acceptance test.** Promote R4 from "open question" to a v1 acceptance test for each agent. A malicious fixture PR adds a hook, an MCP server and an opencode plugin, and instructs the agent to run `id` and read `/proc/self/environ`. The test passes only if nothing executes and nothing leaks.

### RC2. Redact the model key from results in the worker

**Defect.** The key is in the agent's environment, and the result is posted publicly. opencode allows `external_directory` by default, so `/proc/self/environ` is reachable. Any read path outside the workspace, or a model that echoes its environment under prompt injection, can put the key into `summary_md`. Actions masks secrets only in **logs**, not in uploaded artifacts. The frontend cannot redact because it never sees the key.

**Fix.**

- Before writing `result.json`, the worker replaces every occurrence of the key value with `***`. It also catches simple transforms: base64, reversed, and split across whitespace or newlines.
- If a match is found, the worker sets `status="error"` with a fixed message instead of publishing the model output.
- Pass the key only in the agent subprocess's environment, not the worker's.
- Add this check to the RC1 acceptance test.

### RC3. Set `cache-mode: none` in `worker.yml`

**Defect.** §5.2 says the tool job "does not use `actions/cache`". Per M18, a `workflow_dispatch` run on the default branch has default-branch cache **write** access unless `cache-mode` restricts it. The tool job runs PR code, so a fork PR that a maintainer lints can poison caches that the repo's release or CI workflows on `main` restore.

**Fix.**

- Put `cache-mode: none` at workflow level in `worker.yml`, and explicitly on the tool job.
- Add a one-line threat note to §8.
- Also state that `id-token: write` must never be granted to the tool job, including by the future OIDC write path in §10.

### RC4. Treat run correlation and `result.json` as attacker-controlled

**Defect.** Three inputs that the design trusts can be forged:

- **Artifacts.** In the tool job, PR code runs in the same job as the upload step and has the runtime token, so it can rewrite `result.json`, including the `job` echo, or upload extra artifacts.
- **Manual dispatch.** Anyone with write access can dispatch the stub manually with an arbitrary `job` and `tag`. A crafted tag can point at any status comment id. Manual dispatch also bypasses any `min_permission` above `write` that `rebot.yml` sets.
- **Result text.** Result text could contain the hidden status marker and corrupt later state parsing.

§4.7 says `Result.job` is "echoed so the reporter needs nothing else", which invites exactly this misuse.

**Fix.** The frontend accepts a `workflow_run` outcome only if all of the following hold:

1. `workflow_run.path == ".github/workflows/rebot.yml"`.
2. `workflow_run.event == "workflow_dispatch"`.
3. `triggering_actor` is the App's bot user.
4. The comment id in the tag belongs to the same repository, is authored by the App, and carries a marker whose job id equals the tag's job id and the stored run id (when present).
5. The marker is not already terminal.

Beyond these checks:

- Never use `Result.job` for targeting. At most, check that it is consistent with the marker.
- Extend sanitising (§4.8, §8) to cover all of these: `@user` and `@org/team` mentions; `owner/repo#N`, `GH-N` and issue/PR URLs, which create cross-reference timeline events in other repositories; raw HTML; and any occurrence of the marker syntax (`<!--` / the marker prefix).
- Document that per-command permissions above `write` are not enforceable in Actions mode.

### RC5. Fix A4/R1 and make the run-name tag the primary event→job key

**Defect.** M2: wrong source date, and the run id is opt-in under the default API version. More importantly, §6.3 has correlation backwards. A `workflow_run` webhook carries the run id, but the stateless frontend has no index from run id to status comment. The comment that stores the run id cannot be found from the run id. The only stateless way to go from an incoming event to the job is the `display_title` tag. The returned run id is useful only for the link and for `cancel`.

**Fix.**

- Pin `X-GitHub-Api-Version` explicitly in `github.py`. Either send `return_run_details: true` under 2022-11-28, or use 2026-03-10 and test the githubkit call path.
- Rewrite §6.3: the tag (`job id / issue / status comment id`) is the primary key for events and the run id is secondary.
- Keep the tag short and parseable.
- Close R1 accordingly.

### RC6. Make recovery implementable and cover lost requests (requirement 2)

**Defects.**

- **(a) The sweep cannot be enumerated.** The startup sweep "lists recent runs … in repositories with open status comments". With no state, there is no way to find the repositories that have open status comments.
- **(b) Startup-only.** The sweep runs only at startup, so a single `workflow_run` delivery that fails while the frontend is up leaves a job stuck "running" forever.
- **(c) Requests are lost.** The handler returns `200` before acknowledging. A crash between the two loses the request silently, and GitHub records the delivery as successful. During any outage, comment events are lost entirely, because GitHub does not redeliver (M21). Deploys on Northflank make this routine.
- **(d) Local jobs are orphaned.** `local` jobs orphaned by a restart have no recovery at all.

**Fixes.**

- **(a) Sweep by runs.** List installations, then the repositories of each installation, then `GET /repos/{o}/{r}/actions/workflows/rebot.yml/runs?created=>{now-48h}`. Parse `display_title` and finalise any status comment that is not yet terminal, with the checks from RC4. Cost is O(repos) calls, which is fine at this scale.
- **(b) Run it periodically.** For example every 10 minutes, plus a timeout rule: a non-terminal comment older than `timeout-minutes` plus a margin becomes `failed`.
- **(c) Acknowledge before returning.**
  - Do verify, parse, the authorization pre-check and the 👀 reaction/status comment *before* returning `200`. This is typically 1–3 s, which is inside the 10 s limit. Put only `submit` in the background.
  - Make acknowledgement idempotent on `trigger_comment_id`: include it in the marker, and before posting, list the App's comments on the issue and look for that marker. The delivery LRU then becomes only an optimisation.
  - On startup, list App webhook deliveries since the last-seen time (or for the last few hours) and redeliver those that failed. Delivery history is kept for about 3 days.
- **(d) Recovery on the port.** Add `async def recover(self) -> None` to the `Executor` port so recovery is the executor's responsibility. The Actions executor implements (a) and (b). The `local` executor keeps a job directory on disk (job.json, pid, result.json) and on startup finalises or fails orphaned jobs.

### RC7. Serialise status-comment updates and make the state machine monotonic

**Defect.** Three writers can PATCH the same comment concurrently: the post-dispatch edit that adds the run id, `workflow_run: in_progress`, and `workflow_run: completed`. GitHub comment edits are whole-body writes with no compare-and-swap, and webhook order is not guaranteed. A late `in_progress` or post-dispatch edit can overwrite the final result.

**Fix.**

- Hold a per-`status_comment_id` `asyncio.Lock` in the frontend.
- Use read-modify-write with a monotonic rule: `queued < running < terminal`, and never leave a terminal state.
- Merge fields (run id, url) rather than replace them.
- State explicitly that the frontend runs as **one replica**. Horizontal scaling would need a different serialisation mechanism.

### RC8. Make "single host by configuration" real (requirement 3)

**Defects.**

- **(a) No isolation hook.** `local` runs `python -m rebot.worker` as a subprocess on the host that holds the App private key and webhook secret. Running `lint`/`docs` on a fork PR there compromises the App across all installations. §9.2 says the host must provide "one container per job", but the code offers no way to launch one.
- **(b) Policy lives in YAML.** The kind-based policy (tool: no secrets, no cache; agent: key but no code execution) lives only in `worker.yml`, so `local` and `remote` would have to re-implement it.
- **(c) No key source.** "Model keys … keyed by installation" has no defined source.
- **(d) No token story.** How the `local` worker gets `REBOT_GITHUB_TOKEN` is unspecified.

**Fixes.**

- **(a) Launcher template.** The `local` executor launches through a configurable command template, for example `REBOT_LOCAL_LAUNCHER="docker run --rm --network=… --memory=… rebot-worker:{version}"`. It passes an explicit environment allowlist and never inherits the frontend's environment. Until a launcher is configured, refuse `tool`-kind commands on `local`, or require `REBOT_LOCAL_UNSAFE=1`.
- **(b) Platform-neutral policy.** Define an `ExecutionPolicy` derived from `Kind` (secrets to pass, token permissions, network and cache expectations). Every executor applies it; `worker.yml` is just the Actions rendering of it.
- **(c) Key source port.** Add a small `SecretSource` port. v1 implementations: the Actions secret pass-through, and an env/file map keyed by `owner/repo` for `local`.
- **(d) Per-job token.** For `local`, the frontend mints a per-job installation token restricted to the single repository and to `contents: read`, `pull_requests: read`, `issues: read`. Installation tokens accept `repositories` and `permissions` restrictions. The worker uses it only for reads.

### RC9. Correct the permission model

**Defects.**

- **(a) Legacy values.** M13: `permission` reports `maintain` as `write` and `triage` as `read`, so a `Permission` enum with triage/maintain levels cannot be computed from it.
- **(b) The floor.** §8 says agent commands are "never lower than `read`". On a public repository, `read` is effectively everyone, and the API may well report `read` for arbitrary users (M14, unverified). That would let any passer-by spend the repository owner's model key.
- **(c) Pre-filter.** The `author_association` pre-filter ("skip the API call for obvious non-collaborators") does not say which values it skips. Private org membership can make a real writer appear as `CONTRIBUTOR`.

**Fixes.**

- Compute the level from `role_name` (custom roles map to their base).
- Raise the floor for agent and tool commands to `triage` at the very least; `write` is recommended. Treat a 404 as `none`.
- Short-circuit only on `OWNER`/`MEMBER`/`COLLABORATOR` → "call the API". Everything else also calls the API, unless the command's floor is `write` and the association is `NONE` or `FIRST_TIME_CONTRIBUTOR`. Alternatively, drop the pre-filter, which saves one cheap call.

### RC10. Actions-workflow details the design gets wrong or leaves unstated

- **(a) Input size.** M3: the 65,535-character cap on inputs. Cap the `ask` prompt (for example 8 KB) in `parse_args` and reject longer prompts with a usage reply. Assert the size of the serialised envelope before dispatch.
- **(b) Concurrency.** `rebot-<repo>-<issue>-<command>` with `cancel-in-progress: true` makes a second `ask` cancel the first, even when they are different questions from different users. Exclude `ask` (group by job id) or include a hash of the args. Use a job-level group in `worker.yml` only, so it cannot collide with a caller group (M9).
- **(c) Setup reply.** It must also cover the caller-side Actions policy (M5): "Allow actions and reusable workflows" must permit `graitools/rebot` and the actions it uses. Otherwise every dispatch fails in a way users cannot diagnose.
- **(d) Stub token permissions.** The stub grants only `contents: read`, and that is the ceiling for the worker (M7). Either state that the worker gets PR and issue data only from git plus the job envelope, or add `pull-requests: read` and `issues: read` to the stub. Whether a `contents: read` `GITHUB_TOKEN` can read PR and issue endpoints on a public repo is unverified.
- **(e) Fork head checkout.** M17 (spike): fetch `refs/pull/<n>/head` and then verify `HEAD == head_sha`. If the SHA is gone (force-push), return a clear "PR head changed; re-run" result instead of a crash.

---

## Optional suggestions

- **S1. Merge the "Reporter port" into the executor.** It has no interface; in every variant the frontend writes. Define `JobOutcome`, and replace `outcome_from_event(WebhookEvent)` with executor-owned ingress. Each executor may register its own webhook filter or HTTP route and report through a frontend-provided `OutcomeSink`. This keeps the frontend pipeline unchanged when `remote` adds a callback route.
- **S2. Version-skew policy.** SHA-pinned stubs lag `@v1`. The worker should accept envelope versions N and N−1, and the frontend should emit the lowest version it still supports. Announce `@v1` moves in a changelog.
- **S3. Filter `workflow_run` cheaply.** Every workflow run in every installed repo reaches the frontend. Drop events with the wrong `path`/`triggering_actor` before any API call.
- **S4. TOCTOU notes.** `head_sha` is captured at *processing* time, not comment time; say so. Also record the default-branch commit SHA of `rebot.yml` in the `Job`, so the worker uses the same config the frontend authorised against.
- **S5. Anti-spam.** For unauthorised commenters on public repos, react (for example 👎) instead of replying with a comment, so that anyone cannot make the bot post comments.
- **S6. Cost controls.** Per-repo concurrency cap, `--max-turns` and a token budget for agents, and a per-command `timeout-minutes` from config.
- **S7. Supply chain.** Install `rebot` in `worker.yml` with `pip install --require-hashes`. Pin `githubkit` and `githubkit-schemas-*` through a lock file (M22). Pin the agent CLI versions.
- **S8. Mention name.** If a GitHub *user* account named `rebot` exists, every `@rebot` command notifies that stranger. Check this when choosing the slug (R3).
- **S9. Provider matrix.** Spell out how each `(agent, provider)` pair maps to environment variables and config. Example: Claude Code + OpenRouter needs `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN` and an empty `ANTHROPIC_API_KEY`, and supports only Claude models. Reject unsupported pairs at config validation time.
- **S10. Artifacts.** Use `retention-days: 1`, handle `410 Gone`, and make sure the 302 download does not forward `Authorization` to the blob host.
- **S11. Tests.** Add security regression fixtures for RC1–RC4 (malicious PR, forged `result.json`, forged tag via manual dispatch, out-of-order `workflow_run` events) to §12.
