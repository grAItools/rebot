# Agent integration: triggering coding agents from a GitHub bot, and prior-art review bots (as of 2026-12-05)

Method note: Versions come from the npm and PyPI registries, queried on 2026-12-05. Action inputs come from raw `action.yml` and README files on GitHub's `main`/`dev` branches, also fetched on 2026-12-05. The GitHub REST API was not reachable from this session, so GitHub release tags and dates and repo language stats could not be queried directly. Language is inferred from the build files.

## 1. anthropics/claude-code-action: triggers, auth, third-party endpoints, version, language

### Takeaway
claude-code-action `@v1` is a TypeScript/Bun composite action built on `@anthropic-ai/claude-agent-sdk` and Octokit. It is triggered by a configurable `trigger_phrase` (default `@claude`), by assignee or label triggers, or by an explicit `prompt` for automation. It authenticates with an Anthropic API key, a Claude Code OAuth token, Anthropic workload-identity federation (OIDC), Bedrock, Vertex, or Microsoft Foundry. It passes `ANTHROPIC_BASE_URL` through, and OpenRouter documents using that variable with this action. Third-party endpoints therefore work in practice, but only Anthropic first-party is guaranteed.

### Cited Findings
- The action detects its mode from workflow context: `@claude` mentions, issue assignment, or automation via an explicit `prompt` input. Its configuration is unified into the `prompt` and `claude_args` inputs, "aligned with the Claude Code SDK". It runs on your own runner. — [README](https://github.com/anthropics/claude-code-action)
- Full input list in `action.yml` (main, fetched 2026-12-05):
  - Triggers and branches: `trigger_phrase`, `assignee_trigger`, `label_trigger`, `base_branch`, `branch_prefix`, `branch_name_template`.
  - Access control: `allowed_bots`, `allowed_non_write_users`, `allow_fork_prs`, `restrict_untrusted_prs`, `include_comments_by_actor`, `exclude_comments_by_actor`.
  - Prompt and settings: `prompt`, `settings`.
  - Auth: `anthropic_api_key`, `claude_code_oauth_token`, `anthropic_federation_rule_id`, `anthropic_organization_id`, `anthropic_service_account_id`, `anthropic_workspace_id`, `anthropic_oidc_audience`, `github_token`, `use_bedrock`, `use_vertex`, `use_foundry`.
  - Execution and output: `claude_args`, `additional_permissions`, `use_sticky_comment`, `classify_inline_comments`, `use_commit_signing`, `ssh_signing_key`, `bot_id`, `bot_name`, `track_progress`, `include_fix_links`, `path_to_claude_code_executable`, `path_to_bun_executable`, `display_report`, `show_full_output`, `plugins`, `plugin_marketplaces`.
  - Outputs: `conclusion`, `execution_file`, `branch_name`, `github_token`, `structured_output`, `session_id`.

  — [action.yml](https://raw.githubusercontent.com/anthropics/claude-code-action/main/action.yml)
- `claude_code_oauth_token` is described as a "Claude Code OAuth token (alternative to anthropic_api_key)". `anthropic_federation_rule_id` (`fdrl_...`) exchanges the workflow's GitHub OIDC token for Claude API access instead of a static key, and requires `id-token: write`. — [action.yml](https://raw.githubusercontent.com/anthropics/claude-code-action/main/action.yml)
- The action supports four auth methods: direct Anthropic API, Bedrock, Vertex, and Microsoft Foundry. Bedrock, Vertex, and Foundry "use OIDC authentication exclusively". Examples reference `anthropics/claude-code-action@v1`. — [docs/cloud-providers.md](https://raw.githubusercontent.com/anthropics/claude-code-action/main/docs/cloud-providers.md)
- `action.yml` forwards `ANTHROPIC_BASE_URL: ${{ env.ANTHROPIC_BASE_URL }}`, plus `ANTHROPIC_BEDROCK_BASE_URL`, `ANTHROPIC_VERTEX_BASE_URL` and `ANTHROPIC_FOUNDRY_BASE_URL`. It installs Bun `1.4.4`. — [action.yml](https://raw.githubusercontent.com/anthropics/claude-code-action/main/action.yml)
- `package.json` (name `@anthropic-ai/claude-code-action`, version `1.0.0`):
  - Dependencies: `@actions/core ^2.0.3`, `@actions/github ^8.0.1`, `@anthropic-ai/claude-agent-sdk ^0.3.337`, `@modelcontextprotocol/sdk ^1.32.0`, `@octokit/graphql ^8.2.2`, `@octokit/rest ^21.1.1`, `@octokit/webhooks-types ^7.6.1`, `zod ^4.6.6`.
  - Dev dependencies: `@types/bun`, `typescript ^5.8.3`.
  - Tests run with `bun test`.

  — [package.json](https://raw.githubusercontent.com/anthropics/claude-code-action/main/package.json)
- OpenRouter documents Claude Code use with `ANTHROPIC_BASE_URL="https://openrouter.ai/api"` (not `/api/v1`), `ANTHROPIC_AUTH_TOKEN=$OPENROUTER_API_KEY`, and `ANTHROPIC_API_KEY=""`. For `anthropics/claude-code-action@v1`, it says to pass the OpenRouter key to `anthropic_api_key` and set `ANTHROPIC_BASE_URL`/`ANTHROPIC_AUTH_TOKEN` in the step `env`. Caveats:
  - Claude Code "is only guaranteed to work with the Anthropic first-party provider".
  - Non-Anthropic models "may not work correctly".
  - OpenRouter recommends pinning `provider.order: ["anthropic"]`.

  — [OpenRouter Claude Code guide](https://openrouter.ai/docs/guides/guides/claude-code-integration)
- Security (`docs/security.md`):
  - Only users with write access trigger the action by default. `allowed_non_write_users` is flagged as "a significant security risk".
  - Fork PRs are skipped by default (`allow_fork_prs` changed its default from true to false).
  - `restrict_untrusted_prs` (default true) denies package managers, test runners, interpreters and shells on PRs from non-write authors, and restores config files from the base branch.
  - Subprocess environments get a best-effort scrub of secrets, with bubblewrap PID isolation on Linux.
  - The action sanitizes HTML comments, invisible characters, image alt text, hidden attributes and entities, but warns that "new bypass techniques may emerge".
  - It recommends using the ephemeral `GITHUB_TOKEN`, not a PAT, because a static token "could be partially or fully recovered over time via prompt injection".

  — [docs/security.md](https://raw.githubusercontent.com/anthropics/claude-code-action/main/docs/security.md)
- `claude-code-base-action` is a lower-level building block. It does not perform actor permission checks, refuse fork PRs, or restore config from the base ref. — [docs/security.md](https://raw.githubusercontent.com/anthropics/claude-code-action/main/docs/security.md)

### Inferences
- The action's own `ANTHROPIC_BASE_URL` passthrough plus a LiteLLM proxy, or OpenRouter's Anthropic-compatible `/api` endpoint, makes cheaper or free models possible. Expect tool-use breakage with non-Claude models.
- The security model is a reusable blueprint for a custom bot: write-access gate, fork refusal, base-branch config restore, input sanitization, and an ephemeral token.
- The action is TypeScript on Bun, and uses `@octokit/rest` plus `@actions/github`. A Node bot can reuse the same libraries.

### Gaps
- Exact latest GitHub release tag and date (for example v1.0.x): the GitHub releases API was blocked, and the README releases section showed nothing. `package.json` says `1.0.0`, and docs pin `@v1`.
- Whether LiteLLM's Anthropic `/v1/messages` passthrough works fully with the current action was not verified with a primary source in this pass.

## 2. Claude Code CLI headless (`claude -p`) and the Claude Agent SDK (Python/TypeScript)

### Takeaway
Both Agent SDKs (TS `@anthropic-ai/claude-agent-sdk` 0.3.337, Python `claude-agent-sdk` 0.2.190, both released 2026-12-04) spawn a bundled native `claude` CLI subprocess over stdio. Python and Node are therefore at near parity, and no separate Node install is needed for Python. Plan on about 1 GiB RAM, 1 CPU and 5 GiB disk per concurrent agent, which is a poor fit for 512 MB free-tier web dynos.

### Cited Findings
- Latest versions on npm and PyPI (2026-12-05):
  - `@anthropic-ai/claude-code` 2.1.337 (2026-12-04)
  - `@anthropic-ai/claude-agent-sdk` 0.3.337 (2026-12-04)
  - PyPI `claude-agent-sdk` 0.2.190 (2026-12-04)

  — [npm registry](https://registry.npmjs.org/@anthropic-ai/claude-agent-sdk); [PyPI](https://pypi.org/pypi/claude-agent-sdk/json)
- The Agent SDK is "a library that runs the Claude Code binary", with built-in tools, hooks, subagents, MCP, permissions, sessions and skills. From other languages, you "run the CLI as a subprocess with the `-p` flag and `--output-format json`". — [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)
- Anthropic does not allow third-party developers to offer claude.ai login or rate limits in their products, including SDK-built agents, "unless previously approved". Use API-key auth. — [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)
- Hosting facts:
  - The SDK spawns one `claude` subprocess per session.
  - Runtime: Python 3.10+ or Node 18.14+. Both SDKs "bundle a native Claude Code binary for most installs", pinned to the SDK version.
  - Starting point per agent: "1 GiB RAM, 5 GiB disk, and 1 CPU".
  - The SDK needs outbound HTTPS to `api.anthropic.com`. `ANTHROPIC_BASE_URL` can route model calls through a key-injecting proxy.
  - Session patterns: ephemeral, long-running, hybrid with `SessionStore`, and multi-agent.
  - There is no top-level session timeout; use `maxTurns`/`max_turns`.
  - A minimal container costs about $0.05/hr; token cost dominates.
  - The hosting cookbook covers Docker, Modal and Kubernetes.

  — [Hosting the Agent SDK](https://code.claude.com/docs/en/agent-sdk/hosting)
- Multi-tenant isolation guidance:
  - Set `settingSources: []`/`setting_sources=[]`.
  - Set `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`.
  - Use a per-tenant `CLAUDE_CONFIG_DIR` and `cwd`, and per-tenant egress rules.

  — [Hosting the Agent SDK](https://code.claude.com/docs/en/agent-sdk/hosting)
- Anthropic also offers Managed Agents, a hosted agent loop with an Anthropic-managed or self-hosted sandbox, as an alternative to self-hosting the SDK. — [Agent SDK overview](https://code.claude.com/docs/en/agent-sdk/overview)

### Inferences
- A webhook server on a 512 MB free instance can safely do `claude -p` or SDK runs only one at a time, if at all. Offloading to Actions runners is more robust: about 7 GB RAM on standard Linux runners (to be verified by the infra researcher).
- Because the SDK is a subprocess wrapper in both languages, the SDK alone does not decide Python vs Node.

### Gaps
- Exact current `claude -p` flags (for example `--allowedTools`, `--max-turns`, `--output-format stream-json`) were not re-fetched from the headless page this pass. The overview confirms `-p` and `--output-format json`.

## 3. opencode (anomalyco/opencode; formerly sst/opencode)

### Takeaway
opencode is a TypeScript/Bun monorepo. V2 (`@opencode/cli`/`@opencode/sdk` 2.4.5, 2026-12-04) is current. The V1 line (`opencode-ai`/`@opencode-ai/sdk` 1.19.6, 2026-11-17) remains for the documented GitHub integration: `opencode github install`, the `anomalyco/opencode/github@latest` action, and `/opencode` or `/oc` comment triggers. It is the most provider-flexible agent here: the models.dev catalog, any OpenAI-compatible endpoint, and Ollama. It has headless `opencode run` and an embeddable/server SDK.

### Cited Findings
- GitHub integration (documented under V1 docs):
  - `opencode github install` installs the GitHub App, creates the workflow, and sets secrets.
  - The workflow uses `anomalyco/opencode/github@latest` with `model: provider/model` and an API key in `env`.
  - Triggers are `/opencode` or `/oc` (case-insensitive, configurable via `mentions`).
  - Events: `issue_comment`, `pull_request_review_comment`, `issues`, `pull_request` (defaults to reviewing the PR), `schedule`, `workflow_dispatch`.
  - Inputs: `model` (required), `agent`, `prompt`, `mentions`, `variant`, `oidc_base_url` (default `https://api.opencode.ai`), `use_github_token` (default false).
  - Default auth exchanges a GitHub OIDC token for an OpenCode GitHub App installation token. `use_github_token: true` uses the workflow `GITHUB_TOKEN` or a PAT instead.

  — [opencode.ai/docs/github](https://opencode.ai/docs/github/)
- The V1 GitHub docs state the latest docs (V2) are indexed at `opencode.ai/docs/llms.txt`. The V2 docs index contains no GitHub page. — [opencode GitHub docs](https://opencode.ai/docs/github/); [V2 llms.txt](https://opencode.ai/docs/llms.txt)
- Versions:
  - V2: `@opencode/cli` 2.4.5 (2026-12-04; package first created 2026-09-02); `@opencode/sdk` 2.4.5.
  - V1: `opencode-ai` 1.19.6 and `@opencode-ai/sdk` 1.19.6 (2026-11-17).

  — [npm @opencode/cli](https://registry.npmjs.org/@opencode/cli); [npm opencode-ai](https://registry.npmjs.org/opencode-ai)
- The root `package.json` declares `"packageManager": "bun@1.4.4"`, version 2.4.5, and Bun/TypeScript scripts (`bun run --cwd packages/cli src/index.ts`, `bun turbo typecheck`). — [package.json](https://raw.githubusercontent.com/anomalyco/opencode/dev/package.json)
- `opencode run "..."` submits a prompt without the TUI, and is "designed for scripts, CI jobs". By default the CLI starts or connects to a shared background server; `--standalone` and `--server http://localhost:4096` are options. — [CLI intro](https://opencode.ai/docs/cli/)
- `@opencode/sdk` hosts OpenCode in-process: `OpenCode.create()`, `sessions.create({location:{directory}})`, `sessions.prompt(...)`, and `events.subscribe()`. It has no HTTP listener. A network client `@opencode/client` and a Cloudflare Durable Objects guide also exist. Install via `bun add @opencode/sdk`. — [SDK overview](https://opencode.ai/docs/build/sdk/)
- Providers:
  - Catalog from models.dev, plus custom OpenAI-compatible providers (`package: "@opencode/ai/providers/openai-compatible"`, `baseURL`).
  - Docs sections for Azure, Bedrock, Vertex, Copilot, Ollama, and gateways.
  - ChatGPT Plus/Pro sign-in.
  - A "Claude Agent" provider that drives a local Claude Code (2.1.248 or later) login.
  - OpenCode Go subscription.

  — [Providers](https://opencode.ai/docs/providers/)

### Inferences
- For "cheap/free model" flexibility (OpenRouter free models, Groq, DeepSeek, Z.ai GLM, Moonshot Kimi, local Ollama), opencode is the most natural CLI to run in Actions.
- The SDK is JS/TS-only (Bun-first), so embedding opencode in-process favors Node. A Python bot would shell out to `opencode run` or talk HTTP to `opencode serve`/the server.
- The V1 to V2 transition (September to December 2026) adds churn risk. The GitHub action is documented only for V1, so pin versions.

### Gaps
- Whether the GitHub action has been ported to V2: no V2 GitHub doc was found.
- Specific per-provider docs for Groq, DeepSeek, Z.ai and Moonshot were not individually checked. They are covered generically via the models.dev catalog.

## 4. Other headless agent CLIs usable in CI

### Takeaway
Every major agent CLI now has a headless mode, and most have an official Action:
- Codex: `openai/codex-action@v1`
- Gemini CLI: `google-github-actions/run-gemini-cli`, with a comment-dispatch workflow
- Qwen Code: `qwen -p`
- Aider: `--message`
- Goose: Rust, 85+ providers

Provider flexibility is highest for opencode, Aider, Goose and Qwen Code, medium for Codex (custom `model_providers`), and lowest for Gemini CLI and Claude Code (first-party-optimized).

### Cited Findings
- Latest versions on npm and PyPI (2026-12-05):
  - `@openai/codex` 0.174.0 and `@openai/codex-sdk` 0.174.0 (2026-12-04)
  - `@google/gemini-cli` 0.72.0 (2026-12-02)
  - `@qwen-code/qwen-code` 0.29.4 (2026-12-04)
  - `aider-chat` 0.86.2 (2026-02-12; flag: no release in about 10 months)

  — [npm](https://registry.npmjs.org/@openai/codex); [PyPI aider-chat](https://pypi.org/pypi/aider-chat/json)
- `openai/codex-action@v1` runs `codex exec`.
  - Inputs: `openai-api-key`, `responses-api-endpoint` (for example Azure), `prompt`/`prompt-file`, `model`, `codex-version`, `codex-args`, `output-schema`, `permission-profile`/`sandbox`, `safety-strategy` (default `drop-sudo`; also `read-only`, `unprivileged-user`, `unsafe`), `allow-users`, `allow-bots`.
  - It requires write access by default.
  - "Protected runs reject overrides that change permissions, trust, model providers…"
  - The example posts output back via `github.rest.issues.createComment`; there is no built-in @mention trigger.

  — [codex-action README](https://raw.githubusercontent.com/openai/codex-action/main/README.md)
- The Codex CLI supports custom `model_providers.<id>` with `base_url`/`env_key` (examples: an LLM proxy, Ollama `http://localhost:11434/v1`, Mistral) and an `openai_base_url` override. — [Codex advanced config](https://developers.openai.com/codex/config-advanced)
- `run-gemini-cli` triggers on `@gemini-cli /review`, `@gemini-cli /triage`, or free-form `@gemini-cli ...`.
  - A central "Gemini Dispatch" workflow routes comments to PR-review, issue-triage, and assistant workflows.
  - Inputs include `gemini_api_key`, Vertex/Code Assist auth, and `gemini_cli_version` (default `latest`).

  — [run-gemini-cli README](https://raw.githubusercontent.com/google-github-actions/run-gemini-cli/main/README.md)
- Qwen Code:
  - Headless: `qwen -p "..."` "in scripts, CI/CD, or batch jobs".
  - Supports OpenAI, Anthropic, Gemini, and Qwen APIs, "any third-party provider or local model (Ollama / vLLM)".
  - Also offers SDKs and a daemon mode.

  — [Qwen Code README](https://raw.githubusercontent.com/QwenLM/qwen-code/main/README.md)
- Aider: `aider --message "..." file` performs one instruction and exits, together with `--yes` and `--message-file`. It is scriptable from Python. Providers include OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama, OpenRouter, Bedrock, Vertex, and OpenAI-compatible endpoints. — [Aider scripting](https://aider.chat/docs/scripting.html)
- Goose:
  - Built in Rust on "oi-kit", with Python and Kotlin bindings for providers only.
  - Connects to "over 85 providers", including Anthropic, OpenAI, Gemini, OpenRouter, and Bedrock, and to local models.
  - Can be used as an agent backend over ACP.
  - The repo now lives at `aaif-goose/goose`, moved from `block/goose`.

  — [goose README](https://raw.githubusercontent.com/block/goose/main/README.md)

### Inferences
- Gemini's dispatch-workflow pattern (one entry workflow that parses the comment and calls reusable workflows) is directly reusable for a "pure GitHub Actions" variant of the bot, with no server at all.
- Codex-action's protected mode blocks provider overrides, so for non-OpenAI models run `codex exec` directly instead of the action.

### Gaps
- Cursor CLI (`cursor-agent`) headless and GitHub Actions docs could not be fetched: the page returned no parseable content. Its status is unverified.
- Goose and Qwen official GitHub Actions were not checked.

## 5. Prior-art comment-driven review bots: languages, frameworks, architecture

### Takeaway
PR-Agent is the closest prior art for the target feature set: `/review`, `/describe`, `/ask`, and `/improve` (folded into `/review` since v0.50.0).
- It is Python: a FastAPI/Starlette webhook server under uvicorn, plus a GitHub Action, CLI, and Lambda handoff.
- It uses LiteLLM for providers.
- It is now community-owned at `The-PR-Agent/pr-agent` (pr-agent 0.51.0, 2026-11-30).

Kodus is NestJS/TypeScript with RabbitMQ under AGPL. CodeRabbit's open-source `ai-pr-reviewer` (a TS Action) is archived.

### Cited Findings
- PR-Agent:
  - Qodo donated it to the community. It now lives in the PR-Agent GitHub org with docs at docs.pr-agent.ai, and "is currently in the process of being donated to an open-source foundation".
  - Qodo Merge was rebranded and evolved into Qodo 2.0.
  - Docker images moved to `pragent/pr-agent` from 0.34.2.
  - Deployment modes: CLI, GitHub Actions (`uses: the-pr-agent/pr-agent@main`), Docker, self-hosted, webhooks.
  - Git providers: GitHub, GitLab, Bitbucket, Azure DevOps, Gitea.
  - Models: "any other model reachable through LiteLLM", including OpenRouter, Ollama, Bedrock, and Vertex.
  - "Simple `/review` and `/ask` requests can use one LLM call."
  - "After v0.50.0, `/improve` was folded into `/review`."
  - License badge: MIT per the Kodus comparison below.

  — [PR-Agent README](https://raw.githubusercontent.com/qodo-ai/pr-agent/main/README.md)
- PyPI `pr-agent` 0.51.0 was uploaded 2026-11-30. — [PyPI](https://pypi.org/pypi/pr-agent/json)
- PR-Agent's GitHub App server (`pr_agent/servers/github_app.py`) imports `uvicorn`, `fastapi` (`APIRouter, Request`), `starlette.background.BackgroundTasks`, `starlette_context`, and a `lambda_handoff` module, and exposes Prometheus metrics. Webhooks are acknowledged quickly and the work runs in background tasks, or is handed off to Lambda. — [github_app.py](https://raw.githubusercontent.com/The-PR-Agent/pr-agent/main/pr_agent/servers/github_app.py)
- Kodus:
  - The orchestrator `package.json` names it `kodus-orchestrator` and uses `@nestjs/core` 12.6.3 and `amqplib` (RabbitMQ).

    — [kodus-ai package.json](https://raw.githubusercontent.com/kodustech/kodus-ai/main/package.json)
  - It integrates via a GitHub App and is model-agnostic (any OpenAI-compatible endpoint).
  - AGPLv3, self-hostable.

    — [Kodus repo](https://github.com/kodustech/kodus-ai); [Kodus docs](https://docs.kodus.io/)
- CodeRabbit:
  - `coderabbitai/ai-pr-reviewer` (gpt-3.5/gpt-4 based) is a public archive; its last push was about February 2024 (stale).
  - The CodeRabbit SaaS itself is active and closed-source.

  — [coderabbitai org](https://github.com/coderabbitai); [ecosyste.ms](https://awesome.ecosyste.ms/projects/github.com%2Fcoderabbitai%2Fai-pr-reviewer)
- Ellipsis (YC W24): reviews PRs and converts GitHub comments into working, tested code. Closed SaaS. — [YC launch](https://www.ycombinator.com/launches/KW7-ellipsis-automated-code-reviews-bug-fixes)
- Sweep: described in 2026 comparisons as converting issues into PRs. No primary source on its current status or pivot was found. — [DEV comparison](https://dev.to/pickuma/ai-code-review-tools-compared-coderabbit-sweep-ai-and-deepsource-49a4)
- GitHub framework library versions (registries, 2026-12-05):
  - Node: `probot` 14.3.7 (2026-11-03), `@octokit/app` 16.1.5, `@octokit/webhooks` 14.3.0.
  - Python: `githubkit` 0.17.1, `PyGithub` 2.11.0, `gidgethub` 6.0.1, `fastapi` 0.165.2.

  — [npm probot](https://registry.npmjs.org/probot); [PyPI githubkit](https://pypi.org/pypi/githubkit/json)

### Inferences
- Architecture lesson from PR-Agent: a thin async webhook receiver that acks within GitHub's 10 s window, then runs the work in the background or hands it off (Lambda). The same code also ships as a GitHub Action, so users choose hosted or Actions-only.
- PR-Agent's single-LLM-call design for `/review`/`/describe` is cheap enough for a free-tier server. Heavier "thorough review" or "build docs" tasks are better dispatched to Actions runners with a full agent CLI.
- Kodus shows the Node/NestJS plus queue approach. It is heavier than needed for a "lightweight" bot.

### Gaps
- Copilot code review internals and trigger mechanics were not researched in this pass (proprietary).
- Ellipsis and CodeRabbit tech stacks are not public.

## 6. Patterns for invoking agents from a bot, and their tradeoffs

### Takeaway
There are three patterns:
- **(a) In-process/in-container on the webhook server:** simplest, but conflicts with free-tier RAM/CPU limits and puts secrets next to untrusted code.
- **(b) Dispatch to GitHub Actions:** the bot is a lightweight router, and the runner gives an ephemeral, isolated about 7 GB VM per job. This is the pattern all official agent actions are built for.
- **(c) External sandbox (Modal/E2B/Daytona/Managed Agents):** best isolation, but adds paid dependencies.

Prompt injection from PR content is the dominant risk in all three. The mitigations are an ephemeral scoped token, write-access gating, fork refusal, sanitization, and minimal tool allowlists.

### Cited Findings
- The Agent SDK recommends container sandboxing with ephemeral or long-running patterns, egress proxies that inject credentials outside the container, and per-tenant isolation. Its cookbook targets Docker, Modal and Kubernetes. — [Hosting the Agent SDK](https://code.claude.com/docs/en/agent-sdk/hosting)
- claude-code-action warns:
  - Use the ephemeral `GITHUB_TOKEN`, not a PAT, because a static token could be recovered via prompt injection.
  - Run fork tests in a separate `pull_request` workflow without secrets, and let Claude read the results.

  — [docs/security.md](https://raw.githubusercontent.com/anthropics/claude-code-action/main/docs/security.md)
- codex-action's `drop-sudo` revokes sudo and Docker socket access before running Codex, and should be the last step on disposable runners. `read-only` still exposes the API key via the proxy if process memory is reachable. — [codex-action README](https://raw.githubusercontent.com/openai/codex-action/main/README.md)
- opencode's action authenticates via an OIDC to GitHub App token exchange, so no long-lived bot key lives in the repo. — [opencode GitHub docs](https://opencode.ai/docs/github/)
- Gemini's `gemini-dispatch.yml` routes comment commands to sub-workflows, which is pattern (b) done entirely inside Actions. — [run-gemini-cli README](https://raw.githubusercontent.com/google-github-actions/run-gemini-cli/main/README.md)
- PR-Agent offers a `lambda_handoff` path from its webhook server, a variant of pattern (c) with serverless compute. — [github_app.py](https://raw.githubusercontent.com/The-PR-Agent/pr-agent/main/pr_agent/servers/github_app.py)

### Inferences
- **Recommended hybrid for this project.** The webhook server (Render/Northflank/Oracle free tier) does only these things:
  - verify the signature
  - parse the `/command` or `@mention`
  - check the commenter's permission
  - do cheap single-call LLM tasks (risk score, shallow review, `/describe`)
  - call `POST /repos/{o}/{r}/actions/workflows/{id}/dispatches` or `repository_dispatch` for heavy tasks (thorough review via claude-code-action/opencode, docs build, lint)

  Results post back from the workflow with its own `GITHUB_TOKEN`. This avoids Render free-tier sleep and RAM limits and keeps model API keys in repo or org secrets.
- **Constraint of dispatching.** `workflow_dispatch` needs `actions: write` on the App and a workflow file present in the target repo. A pure-Actions mode (`issue_comment` trigger plus a dispatcher workflow, as in Gemini's) needs no server at all.
- **Prompt-injection risk.** PR diffs, titles and comments are attacker-controlled on public repos. Give heavy agent jobs read-only tokens where possible, deny shells for untrusted authors (mirroring `restrict_untrusted_prs`), and never pass long-lived PATs.

### Gaps
- No primary-source free-tier figures for E2B, Modal or Daytona were gathered here; those belong to the infra/PaaS researcher.
- GitHub Actions runner specs and minutes limits were not re-verified in this pass.

## 7. Python vs Node alignment with agent SDKs and tools

### Takeaway
Node/TypeScript aligns more closely with the agent ecosystem:
- claude-code-action, opencode (CLI, SDK, action), Codex CLI/SDK, Gemini CLI and Qwen Code are all TS/JS.
- Probot and Octokit are the reference GitHub App stack.
- opencode's embeddable SDK is TS-only.

Python remains fully viable:
- The Claude Agent SDK has first-class Python with a bundled binary.
- PR-Agent (FastAPI plus LiteLLM) is the strongest review-bot prior art.
- LiteLLM gives broad provider coverage.

Because heavy agents are best run as CLIs in Actions, the language choice matters less than it first appears.

### Cited Findings
- claude-code-action is TS/Bun with Octokit and the TS Agent SDK. — [package.json](https://raw.githubusercontent.com/anthropics/claude-code-action/main/package.json)
- opencode is a Bun/TS monorepo, and its SDK (`@opencode/sdk`) is JS/TS. — [package.json](https://raw.githubusercontent.com/anomalyco/opencode/dev/package.json); [SDK overview](https://opencode.ai/docs/build/sdk/)
- Codex (`@openai/codex`, `@openai/codex-sdk`), Gemini CLI (`@google/gemini-cli`) and Qwen Code (`@qwen-code/qwen-code`) are distributed via npm. — [npm registry](https://registry.npmjs.org/@openai/codex-sdk)
- The Claude Agent SDK is available for both Python (3.10+) and TypeScript (Node 18.14+). Both bundle the native CLI. — [Hosting the Agent SDK](https://code.claude.com/docs/en/agent-sdk/hosting)
- PR-Agent (Python, FastAPI, LiteLLM) supports any LiteLLM model. — [PR-Agent README](https://raw.githubusercontent.com/qodo-ai/pr-agent/main/README.md)
- Goose's Python bindings cover only providers, streaming and compaction; the full runtime is Rust. — [goose README](https://raw.githubusercontent.com/block/goose/main/README.md)

### Inferences
- If the bot will embed agents in-process (opencode SDK, Codex SDK, Agent SDK streaming), choose Node/TS with Probot or `@octokit/app`.
- If the bot mainly does single-call LLM review tasks plus Actions dispatch, Python (FastAPI plus githubkit/gidgethub plus LiteLLM) is equally good, and lets you borrow PR-Agent's prompts and patterns directly. PR-Agent is MIT; verify the license before copying.
- A Python bot can still drive any npm-distributed CLI via subprocess (`claude -p --output-format json`, `opencode run`, `codex exec --json`). That requires Node in the image, except for Claude, whose binary is bundled.

### Gaps
- No benchmark of memory footprint for Probot vs FastAPI idle servers on free tiers was found in this pass.
