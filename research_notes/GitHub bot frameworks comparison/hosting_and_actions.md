# Hosting options for a lightweight GitHub App webhook bot (free tiers) vs. GitHub Actions as sole runtime — state as of Dec 2026

Research date: 2026-12-05. Items flagged "(older)" or "(unverified)" where currency could not be confirmed.

## Part A1 — Render free web services: constraints for a webhook receiver

### Takeaway
Render free is viable only as a thin receiver: 0.1 CPU / 512 MB, spins down after 15 idle minutes and takes ~1 minute to wake, so the first webhook after idleness will blow GitHub's 10-second timeout and GitHub does NOT auto-redeliver it. No one-off jobs, ephemeral disk, single instance.

### Cited Findings
- Free web service compute: 0.1 CPU and 512 MB RAM (glossary "free" plan) — [Render docs: Deploy for free](https://render.com/docs/free)
- Spins down after 15 minutes with no inbound HTTP requests or WebSocket messages; spin-up takes "about one minute" — [Render docs](https://render.com/docs/free)
- 750 free instance hours per workspace per calendar month; spun-down time doesn't count; no rollover; when exhausted all free web services are suspended until next month — [Render docs](https://render.com/docs/free)
- Bandwidth/build minutes count against monthly included amounts; without a payment method services are suspended for the rest of the month on overage; a third-party check (Dec 2, 2026) puts free bandwidth at 5 GB and says no card is needed — [Render docs](https://render.com/docs/free); [flaviocopes, checked 2026-12-02](https://flaviocopes.com/hosting-free-tiers.md)
- Ephemeral filesystem (lost on redeploy/restart/spin-down), no persistent disks, single instance only, Render "may restart the service at any time", no one-off jobs, no shell/SSH, no edge caching — [Render docs](https://render.com/docs/free)
- Free services can't receive private-network traffic; outbound SMTP ports blocked; may be suspended for unusually high service-initiated traffic — [Render docs](https://render.com/docs/free)
- Background workers on free tier: the free docs page lists only web services (plus Postgres/Key Value); it does not list background workers as free — [Render docs](https://render.com/docs/free) (absence, see Gaps)
- GitHub requires a 2XX response within 10 seconds or "GitHub ends the connection and counts the delivery as a failure"; recommended pattern is respond immediately and process asynchronously via a queue — [GitHub Docs: Best practices for using webhooks](https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks)
- "GitHub does not automatically redeliver failed deliveries"; GitHub Apps can list deliveries via the REST "list deliveries for an app webhook" endpoint and redeliver those whose status isn't OK — [GitHub Docs: Handling failed webhook deliveries](https://docs.github.com/en/webhooks/using-webhooks/handling-failed-webhook-deliveries)
- Redeliveries keep the same `X-GitHub-Delivery` header, so dedupe on it — [GitHub Docs best practices](https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks)

### Inferences
- Cold-start (~60 s) >> 10 s timeout: the waking request is logged as failed on GitHub's side. Whether the Render proxy still forwards the held request to the app after wake (so the app processes it even though GitHub marked it failed) is not documented; design must assume the event may be lost or double-processed. Mitigations: (a) a startup job that calls the "list app webhook deliveries" API and redelivers failures since last seen ID; (b) an external pinger (cron/UptimeRobot/GitHub Actions schedule) to keep it warm — but keeping it warm 24/7 uses ~720–744 h/month, nearly the whole 750 h workspace pool, leaving nothing for a second service.
- 0.1 CPU / 512 MB cannot run Claude Code/opencode agents for minutes; must dispatch heavy work elsewhere (Actions).
- No persistent disk: dedupe/state must live in an external store (e.g., free Postgres, which expires after 30 days per flaviocopes, or GitHub itself — labels/comments).

### Gaps
- Render docs do not state Docker support on free explicitly in the free page (Render generally supports Docker-based web services; not verified for the free plan here).
- Render docs give no explicit statement on whether a request arriving during spin-down is queued and delivered post-wake.

## Part A2 — Northflank free "Developer Sandbox"

### Takeaway
Northflank's free Sandbox is the most bot-friendly free PaaS found: always-on (no sleep), 2 services + 2 jobs + 1 addon, but a payment card is required and compute is "Limited"; BYOC (one cluster up to 12 vCPU/48 GB) lets you run on your own cloud credits.

### Cited Findings
- Free Sandbox: 2 services, 2 jobs, 1 addon (database), 2 projects; unlimited secret groups, pipelines, users — [Northflank pricing](https://northflank.com/pricing)
- "A valid payment method is required to help prevent abuse"; "No unexpected charges" — [Northflank pricing](https://northflank.com/pricing)
- Northflank Cloud: up to $20/mo of resources, compute marked "Limited"; workloads are always on and do not sleep — [Northflank pricing](https://northflank.com/pricing)
- BYOC: one cluster, capped at 12 vCPU and 48 GB; infra billed by your cloud provider — [Northflank pricing](https://northflank.com/pricing)
- Not included on Sandbox: horizontal/autoscaling, custom compute plans, HA, load balancing, egress gateway, log sinks, alerting/notifications; vertical scaling limited — [Northflank pricing](https://northflank.com/pricing)
- Smallest paid plan nf-compute-50 (0.5 vCPU, 1 GB): $0.01667/h ≈ $12/month — [Northflank pricing](https://northflank.com/pricing)

### Inferences
- "Jobs" (cron or manual) are a natural fit for dispatching agent runs triggered by the receiver service (one service = webhook receiver, one job = agent runner), within the "Limited" compute envelope.
- No sleep means no cold-start problem with GitHub's 10 s timeout.

### Gaps
- Exact per-service CPU/RAM of the free "Limited" compute plan and job runtime limits were not shown on the pricing page.

## Part A3 — Oracle Cloud Always Free

### Takeaway
Oracle's Ampere A1 Always Free allowance was halved in mid-2026 to 2 OCPU / 12 GB (from the widely quoted 4 OCPU / 24 GB); it's a full VM (you run TLS/reverse proxy yourself), with idle-reclamation rules and chronic "out of host capacity" in popular home regions.

### Cited Findings
- A1 (VM.Standard.A1.Flex) allowance now: 1,500 OCPU-hours and 9,000 GB-hours/month = 2 OCPUs and 12 GB for Always Free tenancies; one instance or up to two 1-OCPU instances — [Oracle Docs: Always Free Resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- Cut from 4 OCPU / 24 GB to 2 OCPU / 12 GB effective June 15, 2026; free-only accounts over the limit get instances shut down until resized — [InfoQ, July 2026](https://infoq.com/news/2026/07/oracle-cloud-free-tier-limits/); [Linuxiac](https://linuxiac.com/oracle-quietly-cuts-free-tier-ampere-a1-resources-in-half/). Some secondary sources claim Pay-As-You-Go accounts may still get 4/24 free — unconfirmed by Oracle — [fullmetalbrackets](https://fullmetalbrackets.com/blog/oci-free-tier-breakdown)
- **Older info flag:** any guide citing "4 OCPU / 24 GB" / 3,000 OCPU-hours / 18,000 GB-hours predates June 2026 — [Linuxiac](https://linuxiac.com/oracle-quietly-cuts-free-tier-ampere-a1-resources-in-half/)
- AMD micro (VM.Standard.E2.1.Micro): up to 2 instances, 1/8 OCPU (burstable), 1 GB RAM, 50 Mbps internet bandwidth, one AD only — [Oracle Docs](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- Idle reclamation: instance is idle if over 7 days 95th-percentile CPU < 20%, network < 20%, and (A1 only) memory < 20% — [Oracle Docs](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- Must be created in the home region; "out of host capacity" = temporary shortage of Always Free shapes; options: other AD, retry, or upgrade to paid (Always Free resources stay free after upgrade) — [Oracle Docs](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- 200 GB total boot+block storage, 10 TB/month outbound — [Oracle Docs](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)
- Images: Oracle Linux, Ubuntu (A1 and Micro) — [Oracle Docs](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm)

### Inferences
- A lightweight webhook bot will almost always be "idle" by Oracle's definition (CPU/net/mem all < 20%), so reclamation is a real risk on free-only accounts; the common workaround is upgrading to PAYG (still $0 within limits) which reportedly exempts from reclamation — not verified in this pass.
- You must manage TLS (Caddy/nginx + Let's Encrypt), firewall (OCI security lists + host iptables), OS patching, process supervision (systemd). The E2 micro (1 GB) is too small for coding agents; A1 2 OCPU/12 GB can run one agent at a time.
- ARM64: Node.js and Python have first-class linux-arm64 builds; Claude Code is distributed via npm/native installer with linux-arm64 support and opencode ships arm64 binaries (from general knowledge — see Gaps).

### Gaps
- Did not fetch Claude Code / opencode release pages to confirm current linux-arm64 artifacts.
- Oracle's docs don't say what notice is given before reclamation, or confirm PAYG exemption.

## Part A4 — Other platforms (brief) and serverless execution limits

### Takeaway
In late 2026: Fly.io re-introduced a Free plan ($5/mo usage, card required, announced 2026-11-23); Koyeb's pricing page shows no free compute (only free Postgres); Cloudflare Workers / Vercel / Netlify / Deno Deploy free tiers exist but are request-scoped with tight CPU/duration budgets, so they can only host the fast-ack receiver, never inline agent runs; Cloud Run has an always-free quota but needs a card.

### Cited Findings
- Fly.io Free plan (2026-11-23): $5 of usage every month covering Machines, Postgres, Sprites, volumes, bandwidth; e.g. a hobby app on shared-cpu-1x all month "no sleeping!"; going over moves you to PAYG — [Fly.io changelog](https://fly.io/changelog/introducing-the-free-plan.md). Card required for the $5 plan; without card a one-time $1 credit expiring in 7 days; up to 3 shared-CPU Machines — [flaviocopes, checked 2026-12-02](https://flaviocopes.com/hosting-free-tiers.md)
- **Older info flag:** Fly.io Hobby plan was deprecated and free allowances ended for new accounts (~Oct 2024); guides saying "Fly has no free tier" predate Nov 2026 — [Fly.io discontinued plans](https://fly.io/docs/about/discontinued-plans/)
- Koyeb pricing page lists only a free Postgres ("Free 5h", 0.25 vCPU, 1 GB) and a $29/mo Pro plan with $10 compute; no free compute instance shown — [Koyeb pricing](https://www.koyeb.com/pricing). Secondary sources conflict (some still list one free "Eco" service) — [agentdeals](https://agentdeals.dev/hosting-free-tier-comparison-2026)
- Cloudflare Workers free: 100,000 requests/day, 10 ms CPU per request, no card — [flaviocopes](https://flaviocopes.com/hosting-free-tiers.md)
- Vercel Hobby: 1M function invocations, 4 CPU-hours/month, non-commercial use only; features pause when allowance is exhausted — [flaviocopes](https://flaviocopes.com/hosting-free-tiers.md)
- Netlify Free: 300 credits/month; 1 GB-hour of function compute = 10 credits; production deploy = 15 credits — [flaviocopes](https://flaviocopes.com/hosting-free-tiers.md)
- Google Cloud Run always free: 2M requests, 180,000 vCPU-seconds, 360,000 GB-seconds/month; card required — [flaviocopes](https://flaviocopes.com/hosting-free-tiers.md)
- Deno Deploy free: 1M requests, 10 CPU-hours, 150 GiB-h memory; idle apps shut down after 20–30 s — [flaviocopes](https://flaviocopes.com/hosting-free-tiers.md)

### Inferences
- Cloudflare Workers (10 ms CPU but I/O wait not counted, near-zero cold start) is arguably the best free fast-ack receiver: verify HMAC, mint an installation token, call `workflow_dispatch`/`repository_dispatch`, return 202 — all I/O-bound. Can use `ctx.waitUntil` for small follow-ups.
- Cloud Run scale-to-zero cold starts for a small container are typically seconds, within 10 s, but not guaranteed (unverified).
- None of the serverless options can run multi-minute coding agents inline on free tiers.

### Gaps
- Did not verify current Vercel/Netlify max function duration values or Cloudflare Workers wall-clock limits from primary docs in this pass.
- Northflank/Koyeb/Fly exact free CPU/RAM per instance not confirmed from primary docs.

## Part A5 — Pattern: thin receiver + dispatch heavy work to GitHub Actions

### Takeaway
A thin receiver that verifies the signature, dedupes on `X-GitHub-Delivery`, reacts (👀), and fires `workflow_dispatch`/`repository_dispatch` with an installation token cleanly separates the 10-second ack from minutes-long agent runs, at the cost of two moving parts and Actions minutes/limits.

### Cited Findings
- Respond within 10 s, process asynchronously; dedupe on `X-GitHub-Delivery`; validate with webhook secret — [GitHub Docs best practices](https://docs.github.com/en/webhooks/using-webhooks/best-practices-for-using-webhooks)
- `workflow_dispatch` and `repository_dispatch` are the exceptions that CAN be triggered by `GITHUB_TOKEN`; `repository_dispatch` runs on the default branch with `client_payload` in `github.event`; `workflow_dispatch` runs on any branch/tag given — [GitHub Docs: Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- `workflow_dispatch` supports at most 10 inputs and no `client_payload`; `repository_dispatch` gives no immediate validation feedback and runs default branch only — [peter-evans/slash-command-dispatch README](https://github.com/peter-evans/slash-command-dispatch)
- Workflow trigger events rate limit: 1,500 per 10 s per repo; 500 queued runs per 10 s — [GitHub Docs: Actions limits](https://docs.github.com/en/actions/reference/limits)

### Inferences
- Pros: receiver needs tiny compute (fits Workers/Render/Northflank free); heavy jobs get 4 vCPU/16 GB free on public repos, 6 h timeout, secrets in Actions; bot identity preserved because the receiver posts acks with the App token and the workflow mints its own App token.
- Cons: dispatch target workflow must exist in the target repo (or a central "runner" repo, using `repository_dispatch` cross-repo, which keeps agent secrets in one place); private repo minutes consumed; extra latency of workflow queue; cold-start receivers still risk missed deliveries.
- A central runner repo pattern avoids installing workflow files in every target repo and keeps fork-untrusted code out of privileged contexts, but the runner needs an App token scoped to the target repo.

### Gaps
- No primary measurement of end-to-end dispatch-to-job-start latency found.

## Part B1 — GitHub Actions as sole runtime: triggering, filtering, reacting, posting

### Takeaway
`issue_comment` (covers both issue and PR conversation comments) plus `pull_request_review_comment`/`pull_request_review` can implement slash commands entirely in Actions; filter with `if:` on `github.event.comment.body` and `github.event.issue.pull_request`. Key caveats: `issue_comment` always runs the default-branch workflow (privileged context), and review-comment events on fork PRs get no secrets.

### Cited Findings
- `issue_comment` triggers only if the workflow file exists on the default branch; `GITHUB_SHA` = last commit on default branch — [GitHub Docs: Events that trigger workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- Distinguish PR comments via `github.event.issue.pull_request` in a conditional — [GitHub Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- `pull_request_review_comment` / `pull_request_review`: run on PR merge ref; for forks, secrets not passed and `GITHUB_TOKEN` is read-only; first-time contributors may need approval — [GitHub Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
- Events created with `GITHUB_TOKEN` (other than dispatch events) don't create new workflow runs — [GitHub Docs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)

### Inferences
- Reacting/posting: use `actions/github-script` or `gh api` to add a reaction (`POST /repos/{o}/{r}/issues/comments/{id}/reactions`) and comment. If posted with a GitHub App token, the bot's own comments WILL trigger `issue_comment` runs again (unlike `GITHUB_TOKEN`), so guard with `github.event.comment.user.type != 'Bot'` or a sender check to avoid loops.
- `pull_request_review_comment` on fork PRs without secrets cannot call an LLM API → slash commands in inline review comments from forks don't work unless re-routed via `workflow_run`.

### Gaps
- Docs text fetched did not explicitly restate issue_comment secret availability; see B2.

## Part B2 — Security: pull_request_target, issue_comment on forks, pwn requests

### Takeaway
Late-2026 GitHub hardened `pull_request_target` heavily (checkout refuses fork code since July 2026; event blocked by default in public repos from Dec 2, 2026) but explicitly left `issue_comment` out of scope — so a comment-triggered bot that checks out PR head code is now the main pwn-request vector and must enforce `author_association`/permission checks and never execute PR code with secrets.

### Cited Findings
- Core risk: `pull_request_target` + explicit checkout of untrusted PR code can compromise the repo; npm pre/postinstall can run attacker code; `pull_request_target` has write token + secrets; `actions/checkout` `persist-credentials` defaults true (token on disk) — [GitHub Security Lab, "Preventing pwn requests", Aug 3, 2021 (older but still canonical)](https://securitylab.github.com/resources/github-actions-preventing-pwn-requests/)
- Mitigations: prefer `pull_request`; split into unprivileged `pull_request` build + privileged `workflow_run` commenter; scope `permissions:` per job; treat artifacts as data; label gating is only temporary (TOCTOU) — [GitHub Security Lab](https://securitylab.github.com/resources/github-actions-preventing-pwn-requests/)
- Nov 2025: `pull_request_target` workflows always run from the default branch — [GitHub changelog 2025-11-07](https://github.blog/changelog/2025-11-07-actions-pull_request_target-and-environment-branch-protections-changes/)
- actions/checkout v7 (announced 2026-06-18) refuses fork PR code in `pull_request_target` and in `workflow_run` (when triggered by `pull_request*`) — e.g. `ref: ${{ github.event.pull_request.head.sha }}`, `refs/pull/N/merge`, or fork `repository:`; backported to all supported majors (floating tags like `@v4`) on July 20, 2026 (moved from July 16); v1 excluded; SHA/minor pins unaffected; opt-out via `allow-unsafe-pr-checkout` — [GitHub changelog 2026-06-18](https://blog.github.com/changelog/2026-06-18-safer-pull_request_target-defaults-for-github-actions-checkout/)
- Explicitly out of scope: pwn requests via other events such as `issue_comment`, or via `git`/`gh` in `run` steps — [GitHub changelog 2026-06-18](https://blog.github.com/changelog/2026-06-18-safer-pull_request_target-defaults-for-github-actions-checkout/); Wiz calls this gap inconsistent — [Wiz](https://www.wiz.io/es-es/blog/github-actions-security-pwn-request-reckoning)
- From Dec 2, 2026, `pull_request_target` is blocked by default in all public repos (Free/Team/GHEC, not GHES) unless an Actions event policy explicitly allows it (per-workflow targeting possible); brownouts Nov 9 and Nov 16, 2026 16:00–18:00 UTC; originally scheduled Nov 2 — [GitHub changelog 2026-11-02](https://blog.github.com/changelog/2026-11-02-pull_request_target-blocked-by-default-december-2/)

### Inferences
- `issue_comment` on a fork PR runs the base repo's default-branch workflow with full secrets and (configurable) write `GITHUB_TOKEN` — any commenter on a public repo can trigger it. Required guards: `if: contains(fromJSON('["OWNER","MEMBER","COLLABORATOR"]'), github.event.comment.author_association)` (or an API permission check like slash-command-dispatch's `permission: write`), minimal `permissions:`, `persist-credentials: false`.
- Checking out PR head under `issue_comment`: v7 checkout does not block it; to run linters/agents on PR code, either (a) check out as data only and run tools that don't execute repo code, or (b) run agent in a job with no secrets (but agents need API keys — inherent tension), or (c) require maintainer trigger + pin the head SHA at comment time to avoid TOCTOU pushes.
- Prompt injection: agent reading PR content with a write-capable token is a pwn-request variant; scope App token permissions (`permission-*` inputs) per job.
- Because `pull_request_target` is now default-blocked in public repos, bots that relied on it for fork auto-review need an explicit allow policy — favour `issue_comment`/`workflow_run` designs.

### Gaps
- GitHub docs page on `author_association` semantics for Actions not fetched; secret availability for `issue_comment` on forks is stated here as inference (consistent with documented "runs on default branch" behaviour and THN/Wiz coverage).

## Part B3 — Identity: GitHub App tokens in Actions and @mention detection

### Takeaway
`actions/create-github-app-token@v3` mints a 1-hour installation token so comments/commits appear as `<app-slug>[bot]`, not `github-actions[bot]`. An @mention of the app can be detected in Actions only by string-matching the comment body — no App server needed, but you lose events from repos where the workflow isn't installed and you pay a workflow run per comment.

### Cited Findings
- Inputs: `client-id` (recommended; `app-id` legacy), `private-key`, optional `owner`, `repositories`, `permission-<name>` (otherwise inherits all installation permissions); outputs `token`, `installation-id`, `app-slug`; token expires after 1 hour; current major v3 — [actions/create-github-app-token](https://github.com/actions/create-github-app-token)
- Bot git identity: `<app-slug>[bot] <USER_ID+<app-slug>[bot]@users.noreply.github.com>`, ID via `gh api "/users/<slug>[bot]" --jq .id` — [actions/create-github-app-token](https://github.com/actions/create-github-app-token)

### Inferences
- 1-hour token lifetime matters for long agent runs: re-mint a token before posting final results if the run exceeds ~55 min.
- `@my-app` in a comment: App bot accounts aren't mentionable users in the notification sense, but `contains(github.event.comment.body, '@my-app')` works in an `if:`. Requires the workflow file (and App private key secret) in every repo — or org-level required workflows / a reusable workflow.

### Gaps
- Not verified whether GitHub now offers native "app mention" events to Actions.

## Part B4 — Existing actions for slash commands

### Takeaway
peter-evans/slash-command-dispatch (v5) is the mature dispatcher but needs a PAT (GITHUB_TOKEN doesn't work), parses only the first line, and doesn't handle edits by default; github-script is the flexible DIY route.

### Cited Findings
- slash-command-dispatch: runs on `issue_comment`, checks first line for `/command`, emits `repository_dispatch` (default branch only) or `workflow_dispatch` (≤10 inputs, no client_payload); `token` must be a `repo`-scoped PAT ("GITHUB_TOKEN does not work here"), `public_repo` for public-only; `permission` default `write`; reactions 👀/🚀 by default (via GITHUB_TOKEN → github-actions bot); `allow-edits` default false; body truncated at 1,000 chars in payload; examples use `@v5` — [peter-evans/slash-command-dispatch](https://github.com/peter-evans/slash-command-dispatch)

### Inferences
- An App installation token from create-github-app-token can likely substitute for the PAT (it can call dispatch APIs), avoiding a personal token (not stated in README).
- github/command (IssueOps, branch-deploy family) offers command parsing with permission/allowlist checks; not re-verified this pass.

### Gaps
- github/command README and current version not fetched.

## Part B5 — Cost, limits, runner specs, latency

### Takeaway
Public repos: standard runners are free and unlimited (ubuntu-latest = 4 vCPU/16 GB/14 GB SSD). Private repos: allowance is now expressed in dollars ($12/mo on Free ≈ 2,000 Linux minutes at $0.006/min after the Jan 1, 2026 price cut). The proposed $0.002/min self-hosted platform fee (planned Mar 1, 2026) was postponed with no new date. Job timeout 6 h; Free plan 20 concurrent jobs.

### Cited Findings
- Included compute: GitHub Free $12/mo, Pro $18, Free orgs $12, Team $18, Enterprise Cloud $300 (= 50,000 Linux minutes at $0.006) — [GitHub Docs: Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- Rates: Linux 1-core (`ubuntu-slim`) $0.002/min, Linux 2-core x64 $0.006, Linux 2-core arm64 $0.005, Windows $0.010, macOS $0.062 — [GitHub Docs billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- Standard runners in public repos free; larger runners billed even for public repos — [GitHub Docs billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- Hosted-runner prices cut up to 39% on Jan 1, 2026; $0.002/min self-hosted "cloud platform charge" planned for Mar 1, 2026 was postponed, no new date — [GitHub changelog 2025-12-16](https://blog.github.com/changelog/2025-12-16-coming-soon-simpler-pricing-and-a-better-experience-for-github-actions/); [The Register](https://www.theregister.com/2025/12/17/github_charge_dev_own_hardware/). Current billing docs say self-hosted runners remain free — [GitHub Docs billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
- Runner specs: `ubuntu-latest`/24.04/22.04/26.04 = 4 CPU/16 GB/14 GB SSD on public repos vs 2 CPU/8 GB/14 GB on private; `ubuntu-slim` 1 CPU/5 GB (container on shared VM); arm64 Linux same as x64 — [GitHub Docs: Choosing the runner](https://docs.github.com/en/actions/how-tos/write-workflows/choose-where-workflows-run/choose-the-runner-for-a-job)
- Limits: 6 h per job (hosted), 5 days (self-hosted), 35 days per workflow run; concurrency Free 20 / Pro 40 / Team 60 jobs; `GITHUB_TOKEN` 1,000 API requests/hour/repo — [GitHub Docs: Actions limits](https://docs.github.com/en/actions/reference/limits)

### Inferences
- `ubuntu-slim` at $0.002/min (1 vCPU/5 GB) is a cheap target for the "router/ack" job in private repos; agents should use `ubuntu-latest`.
- A 10-min agent run on a private repo ≈ $0.06; the $12 free allowance ≈ 200 such runs/month.
- Latency: an Actions run typically takes on the order of 10–60 s from comment to job start (queue + runner provisioning), versus sub-second for an always-on webhook server — general experience, not sourced.

### Gaps
- No primary-source measurement of Actions job start latency found.
- Whether the self-hosted platform charge has been rescheduled after Jan 2026 — none found as of Dec 2026.
