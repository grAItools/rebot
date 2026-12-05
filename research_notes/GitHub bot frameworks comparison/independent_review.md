# Independent review: "GitHub bot frameworks comparison"

Reviewer: independent agent, 2026-12-05. Sources checked live: npm registry JSON, PyPI JSON, pypistats API, npm downloads API, official docs, GitHub changelog, vendor pricing pages.

## Verdict

**APPROVED WITH REQUIRED CHANGES**

The core conclusions hold up: thin receiver plus agents on Actions runners, githubkit or modular Octokit first, Probot third. So do the hosting constraints (Render, Northflank, Oracle, Actions billing and limits) and the `pull_request_target` hardening timeline. 27 claims were checked. Most are confirmed, often word for word. The problems are a handful of factual errors (githubkit release count, the `workflow_dispatch` input limit, the Probot version that changed the localhost default), a misframed claim about third-party inference, two rating inconsistencies, and two gaps in the security advice that matter for a comment-triggered bot.

## Claims verified

| # | Claim | Report says | Verified finding | Source | Status |
|---|---|---|---|---|---|
| 1 | githubkit version/date | 0.17.1, 2026-11-06 | 0.17.1 uploaded 2026-11-06; requires Python >=3.10,<4.0 | https://pypi.org/pypi/githubkit/json | CONFIRMED |
| 2 | githubkit release cadence | "6 releases in 2026" | **16 releases in 2026** (0.14.2 on 2026-01-03 through 0.17.1 on 2026-11-06) | https://pypi.org/pypi/githubkit/json | CORRECTED |
| 3 | githubkit downloads | ~978k/month | 978,080 last month | https://pypistats.org/api/packages/githubkit/recent | CONFIRMED |
| 4 | githubkit "not stable" warning; verify/parse/parse_obj; ActionAuthStrategy | as stated | Docs: "currently not stable and may have breaking changes"; `verify`, `parse`, `parse_obj` and `GitHub(ActionAuthStrategy())` are documented | https://yanyongyu.github.io/githubkit/ ; https://yanyongyu.github.io/githubkit/usage/webhooks | CONFIRMED |
| 5 | gidgethub 6.0.1 date; maintenance-only since 6.0.0 (25 Sep 2026) | as stated | 6.0.0 uploaded 2026-09-25, 6.0.1 on 2026-11-20. Changelog 6.0.1: "maintenance-only mode … feature requests and pull requests from external contributors are not accepted … the case since the 6.0.0 release". 6.0 added managed App auth and the `manage_rate_limit` and `handle_rate_limit_error` hooks | https://pypi.org/pypi/gidgethub/json ; https://gidgethub.readthedocs.io/en/latest/changelog.html | CONFIRMED |
| 6 | gidgethub ~1.66M/month | as stated | 1,659,925 | https://pypistats.org/api/packages/gidgethub/recent | CONFIRMED |
| 7 | PyGithub 2.11.0 (2026-12-04), ~44M/month, 7.8k stars, "actively seeking maintainers", 267 issues | as stated | All match (44,109,109/month). The 267 figure is the Issues tab count | https://pypi.org/pypi/PyGithub/json ; https://github.com/PyGithub/PyGithub | CONFIRMED |
| 8 | Probot 14.3.7 (2026-11-03), ~140k/week, 7-month gap | as stated | 14.3.7 on 2026-11-03; 139,711/week; 14.3.2 (2026-04-03) to 14.3.3 (2026-10-30) is about a 7-month gap; engines `^20.18.1 \|\| >=22`; ESM | https://registry.npmjs.org/probot ; https://api.npmjs.org/downloads/point/last-week/probot | CONFIRMED |
| 9 | Probot binds to localhost "since 14.1" | since 14.1 | The v14 migration notes quoted in the cited PR put the change in **v14.0.0** ("will now listen on `localhost` by default"). The research notes themselves flag this as an unverified mirror excerpt | https://github.com/probot/example-nitro/pull/25 | CORRECTED |
| 10 | @octokit/app 16.1.5 and octokit 5.0.7 released 2026-12-02; @octokit/webhooks ~6.5M/week; Node >=20; ESM | as stated | All match (6,515,052/week). @octokit/webhooks latest is 14.3.0 (2026-11-29) | https://registry.npmjs.org/@octokit/app ; https://api.npmjs.org/downloads/point/last-week/@octokit/webhooks | CONFIRMED |
| 11 | webhooks.js `createNodeMiddleware`/`createWebMiddleware`; `receive()` skips verification | as stated | README documents both middlewares; `receive()` runs handlers, `verifyAndReceive()` verifies | https://github.com/octokit/webhooks.js | CONFIRMED |
| 12 | @probot/adapter-github-actions: 332/week, last release Oct 2025, `@actions/core ^1.10.1`, README shows node20 | as stated | 5.0.1 on 2025-10-20; 332/week; deps include `@actions/core ^1.10.1`; README `using: "node20"` | https://registry.npmjs.org/@probot/adapter-github-actions | CONFIRMED |
| 13 | Render free: 0.1 CPU/512 MB, 15 min spin-down, ~1 min wake, 750 h/workspace, no disks, jobs or shell | as stated | All match. Whether held requests reach the app is undocumented (browsers get a loading page) | https://render.com/docs/free | CONFIRMED |
| 14 | Northflank Sandbox terms | 2 services, 2 jobs, 1 addon, 2 projects, ~$20/mo, always on, card required, BYOC 12 vCPU/48 GB | All match; compute is listed only as "Limited" | https://northflank.com/pricing | CONFIRMED |
| 15 | Oracle A1 halved to 2 OCPU/12 GB on 15 June 2026 (1,500 OCPU-h, 9,000 GB-h) | as stated | Oracle docs state 1,500 OCPU-h / 9,000 GB-h, "equivalent to 2 OCPUs and 12 GB". The date and the previous 4/24 values come from InfoQ only; Oracle's page has no change note | Oracle docs; https://infoq.com/news/2026/07/oracle-cloud-free-tier-limits/ | CONFIRMED (date from secondary source) |
| 16 | Oracle idle reclamation: 7-day p95 CPU, network and memory all under 20% | as stated | Matches; the memory criterion applies to A1 shapes only. The PAYG exemption is not stated by Oracle (the report correctly calls it unconfirmed) | https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm | CONFIRMED |
| 17 | Webhook 10 s timeout; no automatic redelivery | as stated | "respond with a 2XX response within 10 seconds"; "GitHub does not automatically redeliver failed deliveries" | GitHub Docs best-practices and failed-deliveries pages | CONFIRMED |
| 18 | Redeliveries keep `X-GitHub-Delivery` | as stated | Supported by secondary sources (Hookdeck). The cited GitHub page does not say this | https://hookdeck.com/webhooks/github/guide-duplicates-ordering-retries-timeouts | CONFIRMED (secondary only) |
| 19 | Actions runners and limits: public 4 vCPU/16 GB, private 2/8; 6 h jobs; 20 concurrent jobs; GITHUB_TOKEN 1,000 req/h/repo; $12/month Free allowance; $0.006/min Linux | as stated | All match | GitHub Docs runners, limits and billing pages | CONFIRMED |
| 20 | Node 20 removed from runners in September 2026; JS actions must declare node24 | as stated | Changelog dated 2026-09-23/24: "Node 20 is no longer available"; the opt-out was removed; update `runs.using` to node24 | https://blog.github.com/changelog/2026-09-24-node-20-is-no-longer-available-in-github-actions/ | CONFIRMED |
| 21 | checkout v7 refuses fork code in `pull_request_target`; floating tags got it 20 July 2026; issue_comment out of scope | as stated | Confirmed. v7 also covers `workflow_run` triggered by `pull_request*`. Enforcement moved from July 16 to July 20. GitHub says issue_comment pwn requests are not blocked | https://blog.github.com/changelog/2026-06-18-safer-pull_request_target-defaults-for-github-actions-checkout/ | CONFIRMED |
| 22 | `pull_request_target` blocked by default in public repos from 2 Dec 2026 | as stated | Confirmed. Can be re-allowed with an Actions event policy; private and internal repos are excluded | https://blog.github.com/changelog/2026-11-02-pull_request_target-blocked-by-default-december-2/ | CONFIRMED |
| 23 | `issue_comment` runs the default-branch workflow | as stated | GITHUB_SHA is the "last commit on default branch"; the workflow must exist on the default branch | https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows | CONFIRMED |
| 24 | `workflow_dispatch` accepts at most 10 inputs | 10 | **25 inputs since 2025-12-04**. The REST endpoint now also returns `workflow_run_id`. The report's source, the slash-command-dispatch README, is stale | https://github.blog/changelog/2025-12-04-actions-workflow-dispatch-workflows-now-support-25-inputs/ ; https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event | CORRECTED |
| 25 | claude-code-action auth, trigger and `ANTHROPIC_BASE_URL`; security defaults | as stated | action.yml has `anthropic_api_key`, `claude_code_oauth_token`, `use_bedrock`, `use_vertex`, `use_foundry` and WIF inputs; `trigger_phrase` defaults to `@claude`; `ANTHROPIC_BASE_URL` is forwarded. security.md: write-access-only triggers, forks skipped by default, `restrict_untrusted_prs`, hidden-content sanitization, and the PAT "recovered … via prompt injection" quote | https://raw.githubusercontent.com/anthropics/claude-code-action/main/action.yml ; https://raw.githubusercontent.com/anthropics/claude-code-action/main/docs/security.md | CONFIRMED |
| 26 | OpenRouter + Claude Code, "only guaranteed to work with the Anthropic first-party provider" | Presented as a general caveat on third-party inference behind Claude Code | The quote is real, but it means OpenRouter's routing of **Claude models** to Anthropic's own upstream rather than to other upstreams (Bedrock, Vertex). It is not a statement about Claude Code in general. The setup also requires `ANTHROPIC_AUTH_TOKEN` and an explicitly blank `ANTHROPIC_API_KEY`, which the report omits | https://openrouter.ai/docs/guides/guides/claude-code-integration | CORRECTED (misframed) |
| 27 | opencode GitHub action `anomalyco/opencode/github@latest`, docs only for V1; V2 `@opencode/cli` 2.4.5 shipped since September 2026 | as stated | Docs say "These are the docs for OpenCode V1"; `@opencode/cli` 2.0.0 on 2026-09-11, 2.4.5 on 2026-12-04. V1 (`opencode-ai`) is still released (1.19.6 on 2026-11-17), which the report does not mention | https://opencode.ai/docs/github/ ; https://registry.npmjs.org/@opencode/cli ; https://registry.npmjs.org/opencode-ai | CONFIRMED |
| 28 | Agent SDK: 1 GiB / 1 CPU / 5 GiB per agent; Python 0.2.190, TS 0.3.337; both bundle the native CLI | as stated | All match | https://code.claude.com/docs/en/agent-sdk/hosting ; PyPI and npm JSON | CONFIRMED |
| 29 | Installation tokens expire after 1 h; create-github-app-token@v3 | as stated | Confirmed | https://github.com/actions/create-github-app-token | CONFIRMED |
| 30 | App-token comments trigger workflows; GITHUB_TOKEN events do not | as stated | GITHUB_TOKEN events "will not create a new workflow run" (except the dispatch events); docs recommend App or PAT tokens to trigger runs | https://docs.github.com/en/actions/concepts/security/github_token | CONFIRMED |
| 31 | Chat SDK GitHub adapter: slash commands unsupported, self-reply loop warning, needs a state adapter | as stated | README feature table: "Slash commands: No"; it warns the adapter "will reply to itself in a loop"; it recommends a persistent state adapter | https://registry.npmjs.org/@chat-adapter/github | CONFIRMED |
| 32 | Rejected candidates: octomachinery (Aug 2024, `anyio<2.0.0`, GPL-3), github3.py (April 2023), PR-Agent 0.51.0 (2026-11-30), MIT, ~16.9k stars | as stated | All match | PyPI JSON ; https://github.com/qodo-ai/pr-agent | CONFIRMED |
| 33 | Researcher-measured footprints (RSS, install size, import time) | as stated | Not independently reproducible here; the report discloses them as researcher-measured | n/a | UNVERIFIABLE |
| 34 | ~10–60 s comment-to-job latency on Actions | as stated | No primary source; the report discloses this | n/a | UNVERIFIABLE |

## Required changes

1. **githubkit release count (table row 1).** Replace "6 releases in 2026" with "16 releases in 2026 (0.14.2 → 0.17.1, including 3 minor bumps)". The point also strengthens the "pin exactly" advice: minor versions arrive every 2–4 months.

2. **`workflow_dispatch` input limit (Recommended architecture section).** Replace "`workflow_dispatch` accepts at most 10 inputs." with: "`workflow_dispatch` accepts up to 25 inputs (raised from 10 in December 2025), and the dispatch REST call now returns the `workflow_run_id`, so the bot can link or poll the run it started ([changelog](https://github.blog/changelog/2025-12-04-actions-workflow-dispatch-workflows-now-support-25-inputs/))." Also fix the same "≤10 inputs" wording anywhere it is reused.

3. **Probot localhost default (table row 3, Cons).** Replace "since 14.1 it binds to **localhost by default**" with "since v14.0 it binds to **localhost by default** (per the v14 migration notes)".

4. **Third-party inference behind Claude Code (Assumption 7).** Reword to: "OpenRouter documents running Claude Code with `ANTHROPIC_BASE_URL=https://openrouter.ai/api`, the OpenRouter key in `ANTHROPIC_AUTH_TOKEN`, and `ANTHROPIC_API_KEY` set to an empty string. OpenRouter states this is 'only guaranteed to work with the Anthropic first-party provider', meaning Claude models served by Anthropic's own upstream. Non-Claude models through Claude Code are therefore unsupported in practice, and opencode is the primary route to non-Anthropic models." Apply the same env-var detail where the report says claude-code-action "forwards `ANTHROPIC_BASE_URL` for gateways".

5. **Oracle rating is inconsistent with the report's own scale.** "Good" is defined as "fits with no special work". The text says idle reclamation "describes an idle webhook bot exactly", that capacity is often unavailable, and that you run TLS and patching yourself. Either change the Oracle column to **"OK (ARM64, self-managed; idle reclamation, capacity)"** for all five options, or add a footnote explaining why reclamation is not "special work" (for example, a documented keep-alive load or a PAYG upgrade). The first option is preferred.

6. **"Good+" is off-scale.** Either add "Good+" to the scale definition ("Good, plus no install step at run time") or change the cell to "Good" and keep the explanation in the paragraph below the table.

7. **Security: add script-injection guidance.** The single most common `issue_comment` vulnerability is missing: interpolating `${{ github.event.comment.body }}`, PR titles or branch names directly into `run:` scripts or `github-script`. Add: "Never put `${{ github.event.* }}` attacker-controlled fields (comment body, PR title or body, head ref) inline in `run:` or `script:`. Pass them through `env:` and quote them, or read them from `GITHUB_EVENT_PATH` in code ([GitHub Security Lab: untrusted input](https://securitylab.github.com/resources/github-actions-untrusted-input/))."

8. **Security: make the permission API check primary, not `author_association`.** `author_association` is a weak gate. `MEMBER` means any org member regardless of their permission on this repo, `COLLABORATOR` includes read- and triage-level collaborators, and private org membership can make real members appear as `CONTRIBUTOR`. Replace "Gate every command on `author_association` ∈ {OWNER, MEMBER, COLLABORATOR}, or on an API check for write permission" with: "Gate every command on `GET /repos/{owner}/{repo}/collaborators/{username}/permission` returning `write`, `maintain` or `admin` (as claude-code-action does). Use `author_association` only as a cheap pre-filter."

9. **Version-pinning contradiction.** The report recommends "pin versions" for opencode but shows `anomalyco/opencode/github@latest` and `claude-code-action@v1`. Change to "pin to a full commit SHA (or at least an exact release tag), e.g. `anomalyco/opencode/github@<sha>`". Also note that V1 (`opencode-ai`, 1.19.6 on 2026-11-17) is still being released, so pinning V1 for the GitHub action is a supported choice for now.

## Suggested (optional) improvements

- **Dispatch permissions.** The report says the App needs `actions: write`. That covers `workflow_dispatch`. `repository_dispatch` needs repository **Contents: write** per GitHub's fine-grained permission tables and the peter-evans/repository-dispatch docs; this reviewer could not confirm it from the REST page. State both, since Contents: write is a much broader grant to give an App.
- **Oracle date sourcing.** Say that the 15 June 2026 date and the previous 4 OCPU/24 GB figure come from InfoQ. Oracle's own page shows only the current allowance, with no change note.
- **`actions/checkout` v7 scope.** For completeness, v7 also refuses fork checkouts in `workflow_run` triggered by `pull_request*`, and it has an `allow-unsafe-pr-checkout` escape hatch that reviewers should grep for.
- **Cloudflare Workers.** The research notes (hosting_and_actions.md) identify it as arguably the best free fast-ack receiver: no sleep, near-zero cold start, and `createWebMiddleware` runs there. A one-line mention as a receiver alternative would help the Render cold-start problem, even though it is not one of the user's named hosts.
- **"Framework" framing.** The user asked for "well-established frameworks". The report's thesis is that a library stack beats a framework, and Probot (the only true framework) ranks third. That is defensible, but say so explicitly in the first paragraph so the user does not read it as an omission.
- **Webhook delivery history window.** When recommending "list deliveries and redeliver on startup", note that GitHub keeps delivery history for only a limited window (3 days on current docs). A Render service asleep longer than that cannot recover missed events.
- **Agent SDK Node version.** The TS Agent SDK requires Node ≥18.14 and the Python SDK requires Python ≥3.10, so both are compatible with every option; one sentence would close the loop.
- Table row 1 cites `ActionAuthStrategy` from the docs landing page. Cite the auth or usage page instead (the landing page does not mention it).

## Re-review (2026-12-05, revised report)

**Final verdict: APPROVED.** I read the whole revised report. All 9 required changes are applied correctly, and the revision adds no factual errors. One wording inconsistency and two citation nits remain. None of them changes a rating or a recommendation, so they do not block sign-off.

### Required changes

| # | Required change | Where | Status |
|---|---|---|---|
| 1 | githubkit release count | Table row 1: "16 releases in 2026 (0.14.2 → 0.17.1, including 3 minor bumps)" | Applied |
| 2 | `workflow_dispatch` limit 25 and `workflow_run_id` | Architecture section, with changelog and REST citations. No leftover "10 inputs" anywhere | Applied |
| 3 | Probot localhost default since v14.0 | Table row 3 | Applied |
| 4 | OpenRouter framing, `ANTHROPIC_AUTH_TOKEN`, empty `ANTHROPIC_API_KEY` | Assumption 7 and the agent-runner paragraph | Applied |
| 5 | Oracle rating consistent with the scale | All five Oracle cells are "OK (ARM64, self-managed; idle reclamation, capacity)". The legend's "OK" now includes "ongoing operator effort", and the paragraph after the table explains it. Legend, table and hosting section agree | Applied |
| 6 | No off-scale rating | "Good+" removed; option 2's Actions edge is explained in prose only | Applied |
| 7 | Script-injection guidance | Security section: `${{ github.event.* }}` → `env:` or `GITHUB_EVENT_PATH`, with a Security Lab citation | Applied |
| 8 | Permission API as the primary gate | Security section: `GET …/collaborators/{username}/permission` returning write, maintain or admin; `author_association` only as a pre-filter. I confirmed that claude-code-action really does this: it calls `octokit.repos.getCollaboratorPermissionLevel` in `src/github/validation/permissions.ts` | Applied |
| 9 | SHA pinning; opencode V1 still being released | Agent-runner paragraph | Applied |

### New claims added in the revision, checked

| Claim | Finding | Source | Status |
|---|---|---|---|
| `repository_dispatch` needs `contents: write`; `workflow_dispatch` needs `actions: write` | GitHub App permissions page lists `POST /repos/{o}/{r}/dispatches` under Contents (write) and workflow dispatches under Actions (write) | https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps | CONFIRMED |
| Cloudflare Workers Free: 100,000 requests/day, 10 ms CPU per request | Matches Cloudflare's limits page | https://developers.cloudflare.com/workers/platform/limits/ | CONFIRMED |
| GitHub keeps webhook delivery history for about 3 days | Matches current GitHub docs (via search) | GitHub Docs "viewing webhook deliveries" | CONFIRMED |
| "Independent review" section: 34 checked, 26 confirmed, 2 confirmed by secondary sources only, 4 corrected, 2 unverifiable | Matches this review's table | this file | CONFIRMED |

### Remaining issues (non-blocking)

1. **Wording inconsistency in the Conclusion.** The last paragraph says "build the author-association and SHA-pinning guards now". After change 8, the primary guard is the collaborator-permission check, and `author_association` is only a pre-filter. Suggested text: "build the permission-check and SHA-pinning guards now".
2. **Citation nit.** The Cloudflare Workers limits cite a secondary blog (flaviocopes). Cite https://developers.cloudflare.com/workers/platform/limits/ instead. The figures themselves are correct.
3. **Citation nit.** The `contents: write` / `actions: write` sentence has no citation. Add https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps.
