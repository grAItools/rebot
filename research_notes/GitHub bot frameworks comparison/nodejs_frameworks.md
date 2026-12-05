# Node.js / TypeScript frameworks for GitHub Apps and bots (state as of 2026-12-05)

Method note: npm versions, publish dates, dependency counts and weekly downloads came straight from the npm registry API (`registry.npmjs.org`, `api.npmjs.org/downloads/point/last-week/<pkg>`, week 2026-11-28 to 2026-12-04) on 2026-12-05. Install-footprint and cold-import numbers were **measured locally by the researcher** on Node v22.23.5 / Linux in a clean `npm i` per stack (they are first-party measurements, not from a published source; reproduce with `npm i <pkgs>` + `node -e "await import(...)"`). The GitHub REST API was blocked from this sandbox, so star and issue counts come from fetching the repo web pages and may be rounded ("9.7k").

## 1. Maintenance health (release, activity, stars, downloads, backing org)

### Takeaway
All main candidates are actively maintained in late 2026. Octokit (GitHub-backed) and @actions/* have by far the largest usage. Probot is alive (v14.3.7, Nov 2026, 9.7k stars) but has about 1/30th of Octokit's downloads. Its GitHub Actions adapter is barely used (332 downloads/week, last release Oct 2025). Vercel's Chat SDK is a newer serious contender with a first-party GitHub adapter.

### Cited Findings
**Raw registry data (npm, retrieved 2026-12-05):**

| Package | Latest | Published | Direct deps | Module type / engines | Weekly downloads |
|---|---|---|---|---|---|
| probot | 14.3.7 | 2026-11-03 | 22 | ESM; node `^20.18.1 \|\| >=22` | 139,711 |
| @probot/adapter-github-actions | 5.0.1 | 2025-10-20 | 4 | ESM; none declared | 332 |
| @probot/adapter-aws-lambda-serverless | 5.0.1 | 2026-11-30 | 3 | ESM; node `>=22` | 26,292 |
| octokit | 5.0.7 | 2026-12-02 | 11 | ESM; node `>=20` | 4,194,355 |
| @octokit/app | 16.1.5 | 2026-12-02 | 7 | ESM; node `>=20` | 4,970,873 |
| @octokit/webhooks | 14.3.0 | 2026-11-29 | 3 | ESM; node `>=20` | 6,515,052 |
| @octokit/webhooks-methods | 6.0.0 | 2025-05-20 | 0 | ESM; node `>=20` | 6,535,228 |
| @octokit/rest | 22.0.1 | 2025-10-31 | 4 | ESM; node `>=20` | 28,492,596 |
| @octokit/auth-app | 8.3.1 | 2026-09-01 | 8 | ESM; node `>=20` | 11,035,836 |
| @octokit/plugin-retry | 8.1.1 | 2026-08-01 | 3 | ESM | 11,700,908 |
| @octokit/plugin-throttling | 11.0.5 | 2026-08-01 | 2 | ESM | 9,603,935 |
| @actions/github | 9.1.1 | 2026-04-21 | 7 | ESM | 13,185,873 |
| @actions/core | 3.0.1 | 2026-04-21 | 2 | ESM | 23,675,845 |
| smee-client | 5.0.0 | 2025-11-13 | 2 | ESM; node `^20.18 \|\| >=22` | 223,626 |
| hono | 4.13.23 | 2026-11-26 | 0 | ESM; node `>=16.9` | 120,820,324 |
| fastify | 5.12.8 | 2026-11-02 | 15 | CJS | 25,038,095 |
| express | 5.3.0 | 2026-10-09 | 28 | node `>=18` | 218,777,388 |
| chat (Vercel Chat SDK) | 4.45.0 | 2026-11-13 | 8 | ESM; node `>=20` | 7,657,666 |
| @chat-adapter/github | 4.45.0 | 2026-11-13 | 4 | ESM; node `>=20` | 288,389 |

Sources: [npm registry probot](https://registry.npmjs.org/probot), [npm probot page](https://www.npmjs.com/package/probot), [npm octokit](https://www.npmjs.com/package/octokit), [npm @octokit/app](https://www.npmjs.com/package/@octokit/app), [npm @octokit/webhooks](https://www.npmjs.com/package/@octokit/webhooks), [npm @actions/github](https://www.npmjs.com/package/@actions/github), [npm @probot/adapter-github-actions](https://www.npmjs.com/package/@probot/adapter-github-actions), [npm @probot/adapter-aws-lambda-serverless](https://www.npmjs.com/package/@probot/adapter-aws-lambda-serverless), [npm chat](https://www.npmjs.com/package/chat), [npm @chat-adapter/github](https://www.npmjs.com/package/@chat-adapter/github), [npm smee-client](https://www.npmjs.com/package/smee-client), [npm downloads API](https://api.npmjs.org/downloads/point/last-week/probot)

**Probot**
- Release cadence 2026: 14.3.0 (2026-03-16), 14.3.1 (03-20), 14.3.2 (04-03), then nothing for about 7 months, then a burst of 14.3.3 to 14.3.7 (2026-10-30 to 11-03) — [npm registry](https://registry.npmjs.org/probot)
- v14.3.3 to v14.3.7 changes: Octokit monorepo major update, GHES server URL auth fix, rejecting aborted request streams, validating app ID and numeric CLI/env options. v14.3.0 replaced dotenv with Node's native `parseEnv` and requires Deno >2.7.0 for Deno runtime. v14.3.2 was a `yaml` security bump. — [Probot releases](https://github.com/probot/probot/releases)
- Repo page: about 9.7k stars, 1.0k forks, 38 open issues, 12 open PRs, 1,886 commits on master. The README makes no maintenance-status statement. — [github.com/probot/probot](https://github.com/probot/probot)
- Socket.dev reports 6 maintainers on the npm package (14.1.0 page, undated) — [socket.dev probot 14.1.0](https://socket.dev/npm/package/probot/overview/14.1.0)
- An older (around 2020-21) Probot repo audit recommended archiving many satellite Probot apps/extensions, with notes like "build this with actions instead" — [Lightrun mirror of Probot audit issue](https://lightrun.com/answers/probot-probot-follow-ups-from-repository-audit) (STALE, pre-2025)
- I found no 2025-2026 official statement on Probot's roadmap or maintenance — see Gaps.

**Octokit**
- octokit.js repo: about 7.9k stars, 39 open issues, 14 open PRs. The README says it works in browsers, Node.js and Deno. — [github.com/octokit/octokit.js](https://github.com/octokit/octokit.js)
- `octokit` 5.0.6 and 5.0.7 and `@octokit/app` 16.1.5 shipped 2026-12-02. `@octokit/webhooks` 14.2.1 and 14.3.0 shipped 2026-11-29. — [npm registry octokit](https://registry.npmjs.org/octokit), [npm registry @octokit/webhooks](https://registry.npmjs.org/@octokit%2fwebhooks)

**actions/github-script**
- About 5.1k stars. The README says the project is "not currently accepting contributions" (bugs can still be reported). — [github.com/actions/github-script](https://github.com/actions/github-script)

### Inferences
- Octokit is effectively the de facto GitHub SDK: about 4-11M weekly downloads per core package, releases days before this research, and GitHub's own docs use it (see section 2). It is the lowest-risk dependency.
- Probot is maintained in bursts by a small volunteer team. It is fine to depend on, but expect slower fixes. The 7-month release gap in 2026 shows this.
- @probot/adapter-github-actions is effectively a niche package: 332 downloads/week and 13+ months since its last release. It is roughly 50 lines of code and easy to vendor or reimplement.
- `chat` has about 7.7M weekly downloads, but that figure covers all its adapters (Slack, Teams, etc.). The GitHub adapter specifically sees about 288k/week, which is still roughly 2x Probot core.

### Gaps
- Exact star counts for octokit/app.js, octokit/webhooks.js, vercel/chat, probot/adapter-*: the GitHub API was blocked in this sandbox and those pages were not fetched.
- Commit-activity graphs and contributor counts were not retrievable.
- No 2025-2026 primary source (blog/discussion) on Probot's governance or future was found.

## 2. Features: signature verification, App auth, retries/throttling, typed payloads, testing, local dev

### Takeaway
Octokit's `App` class (via `octokit` or `@octokit/app`) covers everything a slash-command bot needs: HMAC verification, JWT-to-installation-token auth, default-on retry and throttling, typed events, plus Node and Web-standard middleware. Probot wraps the same Octokit pieces and adds conventions: `context` helpers, a config-file loader, pino logging, a built-in smee proxy, and a testing recipe. Chat SDK adds a higher-level thread/mention abstraction but has no slash-command concept on GitHub.

### Cited Findings
**Octokit stack**
- GitHub's official tutorial "Building a GitHub App that responds to webhook events" uses `import {App} from "octokit"`, plus `dotenv` and `smee-client` (dev). It does not use Express: it uses Node's built-in `http`, with `createNodeMiddleware(app.webhooks, {path})` and `http.createServer(middleware).listen(port)` on `/api/webhook`. It requires Node 20+. Handlers are registered with `app.webhooks.on("pull_request.opened", ...)`. The middleware checks the signature against the webhook secret passed as `webhooks: {secret}`. — [GitHub Docs tutorial](https://docs.github.com/en/apps/creating-github-apps/writing-code-for-a-github-app/building-a-github-app-that-responds-to-webhook-events)
- Local forwarding in the tutorial: `npx smee -u WEBHOOK_PROXY_URL -t http://localhost:3000/api/webhook` — [GitHub Docs tutorial](https://docs.github.com/en/apps/creating-github-apps/writing-code-for-a-github-app/building-a-github-app-that-responds-to-webhook-events)
- `octokit` turns on throttling (`@octokit/plugin-throttling`; retries once on primary/secondary rate limit by default) and retries (`@octokit/plugin-retry`) by default. Opt out with `throttle: {enabled:false}` / `retry: {enabled:false}`. For serverless, use `app.webhooks.verifyAndReceive(...)`. The App also provides `getInstallationOctokit` and `eachRepository.iterator()`. — [octokit.js README](https://github.com/octokit/octokit.js)
- TypeScript: "extensive TypeScript declarations". Node TS users need `"module": "node16"` and `"moduleResolution": "node16"` because of conditional exports. — [octokit.js README](https://github.com/octokit/octokit.js)
- `@octokit/webhooks` exposes `verifyAndReceive()`, `receive({id, name, payload})` (no verification), `createNodeMiddleware()` and `createWebMiddleware()`. The README gives `Deno.serve({port:3000}, middleware)` as an example and says the Web middleware "can also be used in serverless environments like AWS Lambda, Cloudflare Workers, and Vercel". It also documents receiving webhooks via EventSource plus smee.io. — [@octokit/webhooks README](https://github.com/octokit/webhooks.js) (read from the installed 14.3.0 package)
- `@octokit/webhooks` 14.3.0 depends on `@octokit/openapi-webhooks-types` 12.2.0 for typed payloads, plus `@octokit/webhooks-methods` (zero-dep sign/verify) — [npm registry @octokit/webhooks](https://registry.npmjs.org/@octokit%2fwebhooks)
- `@octokit/app` README: "not meant for browser usage". Its `createNodeMiddleware(app)` serves webhook and OAuth routes. — [@octokit/app README](https://github.com/octokit/app.js)

**Probot**
- Probot 14.3.7 direct deps include `@octokit/core`, `@octokit/webhooks`, `@octokit/plugin-retry`, `@octokit/plugin-throttling`, `@octokit/plugin-paginate-rest`, `@octokit/plugin-rest-endpoint-methods`, `@octokit/plugin-enterprise-compatibility`, `octokit-auth-probot`, `@probot/octokit-plugin-config` (reads `.github/*.yml` config), `pino`, `pino-http`, `bottleneck`, `yaml`, `@fastify/deepmerge`. There is no `express` dependency. — [npm registry probot](https://registry.npmjs.org/probot)
- v14 breaking changes, as reported in release-note excerpts on mirrors (verify against the official changelog): ESM-only; the built-in Express server was removed (users install Express themselves and use `createNodeMiddleware`); Node 21 and Node ≤20.17 dropped; webhook types now come from GitHub's OpenAPI spec; the legacy non-`rest` Octokit methods were removed in favor of `octokit.rest.*`; `createNodeMiddleware()` became async. v14.1.0 made `@sentry/node` and `ioredis` optional installs and made the server listen on localhost instead of 0.0.0.0. — [search summary of probot release notes, e.g. probot/example-nitro PR #25](https://github.com/probot/example-nitro/pull/25), [probot discussion #1971](https://github.com/probot/probot/discussions/1971)
- Testing recipe: Jest (others possible), `nock` with `nock.disableNetConnect()`, JSON fixtures (`import payload from "./fixtures/issues.opened.json" with { type: "json" }`), a `Probot` instance with `ProbotOctokit.defaults({retry:{enabled:false}, throttle:{enabled:false}})`, and `await probot.receive({ name: "issues", payload })`. Logs can be captured with a custom pino transport. — [Probot testing docs](https://probot.github.io/docs/testing/)
- Probot 14.2.3 (2025-11-13) bumped its smee-client dependency to v5 — [Probot releases](https://github.com/probot/probot/releases)
- nock 14 added native `fetch` interception (it was experimental at first, and fetch-recording fixes continued into 14.0.x). This matters because current Octokit uses native fetch. — [nock issue #2397](https://www.github.com/nock/nock/issues/2397), [nock 14.0.5 release](https://newreleases.io/project/npm/nock/release/14.0.5), [blog: nock fails to intercept fetch on Node 18-22 (pre-v14)](https://codewithhugo.com/nock-node-18-20-22-fails-to-intercept-fetch/)

**Vercel Chat SDK + @chat-adapter/github**
- "Respond to @mentions in PR and issue comment threads." It treats issue/PR comments as messages and issues/PRs as threads. Scaffold with `npx create-chat-sdk@latest my-bot --adapter github memory`. API: `bot.onNewMention(async (thread, message) => thread.post(...))`. — [@chat-adapter/github README](https://www.npmjs.com/package/@chat-adapter/github)
- Auth options: PAT (`GITHUB_TOKEN`), GitHub App (`GITHUB_APP_ID` + `GITHUB_PRIVATE_KEY`, single- or multi-tenant), or Vercel Connect (`installationToken` resolver plus OIDC `webhookVerifier`). A webhook secret or verifier is required. Supports GHES via `GITHUB_API_URL`. — [@chat-adapter/github README](https://www.npmjs.com/package/@chat-adapter/github)
- Features table: Slash commands **No**; Mentions Yes; reactions Yes; edit/delete Yes; streaming "Buffered"; no typing indicator, buttons or modals. Thread IDs distinguish PR-level, review-comment (`:rc:{commentId}`) and issue threads. Subscribed events: Issue comment and Pull request review comment. Content type must be `application/json`. The underlying Octokit is reachable via `.octokit`. — [@chat-adapter/github README](https://www.npmjs.com/package/@chat-adapter/github)
- The core `chat` package requires a `state` adapter "for subscriptions, locking, and dedup" (memory, Redis, ioredis, PostgreSQL). Quick-start is a Next.js app. — [chat README](https://www.npmjs.com/package/chat)
- Pitfall from the README: in Connect mode without `botUserId`, the bot "can't tell its own comments apart from users' and will reply to itself in a loop". Serverless instances lose the in-memory bot ID. There is no built-in delivery-ID dedup in OIDC mode. — [@chat-adapter/github README](https://www.npmjs.com/package/@chat-adapter/github)

**Hono / Fastify / Express + Octokit**
- No official GitHub/Octokit Hono template was found. A community Fiberplane tutorial builds a GitHub webhook endpoint in Hono using `Webhooks.verifyAndReceive` inside custom middleware. — [DEV: Fiberplane Hono + GitHub webhooks](https://dev.to/fiberplane/building-a-community-database-with-github-a-guide-to-webhook-and-api-integration-with-honojs-1m8h)
- The Cloudflare Worker + GitHub App example repo by gr2m (Octokit maintainer) exists — [gr2m/cloudflare-worker-github-app-example](https://github.com/gr2m/cloudflare-worker-github-app-example) (date not checked; possibly stale)

### Inferences
- For "/lint", "/docs", "/review deep", "/risk", none of the frameworks parses slash commands natively. The Chat SDK explicitly lists slash commands as unsupported on GitHub. You would match `issue_comment.created` and `pull_request_review_comment.created`, then regex the body (for example `^/(\w+)(?:\s+(.*))?$` or `@bot-name cmd`). This is about 20 lines of code in any stack.
- Octokit's `createWebMiddleware` (Request→Response) plugs straight into Hono (`app.all('/api/webhook', c => middleware(c.req.raw))`), Deno, Bun and Workers. This is the most portable server shape.
- Probot's unique value for this project: `context.issue()`/`context.repo()` helpers, config-from-repo (`context.config()`), pino logging, and an established testing recipe. None of these is essential for a small bot.

### Gaps
- Whether `createWebMiddleware` is also exposed at the `@octokit/app`/`octokit` level (rather than only `@octokit/webhooks`) was not confirmed.
- No official Hono, Fastify or Express template from GitHub or Octokit was found.

## 3. Footprint: dependencies, install size, cold-start, memory

### Takeaway
Measured on Node 22. The bare `@octokit/webhooks` plus `auth-app` stack is the leanest: about 24 packages, 11 MB, roughly 10 ms import, about 40 MB RSS. Probot is the heaviest: 83 packages, 46 MB, roughly 130-150 ms import, about 65 MB RSS. Every option is far below a 512 MB limit. Cold start on sleeping free instances will be dominated by platform wake-up, not framework load.

### Cited Findings
Researcher-measured on 2026-12-05 (Node v22.23.5, Linux, fresh `npm i`, 3 runs of `await import(pkg)`). These are not externally sourced; treat them as indicative. Baseline empty Node RSS was 36 MB.

| Stack installed | Packages in tree | node_modules size | Import time | RSS after import |
|---|---|---|---|---|
| `@octokit/webhooks @octokit/auth-app @octokit/core` (import webhooks) | 24 | 11 MB | 8-11 ms | 40 MB |
| `@octokit/app` | 29 | 12 MB | 27-33 ms | 47 MB |
| `octokit` (all batteries) | 41 | 30 MB | 36-47 ms | 49 MB |
| `hono @hono/node-server` | 3 | 4.0 MB | 33-37 ms | 46-47 MB |
| `@actions/github @actions/core` | 27 | 21 MB | 89-102 ms | 58-59 MB |
| `chat @chat-adapter/github` | 104 | 27 MB | 88-93 ms | 60-61 MB |
| `probot` | 83 | 46 MB | 127-153 ms | 63-68 MB |

- Probot's tree includes pino, pino-pretty, pino-http, bottleneck, yaml, smee-related and `npx-import-light` packages (from `ls node_modules`). Direct deps listed by the registry: 22. — [npm registry probot](https://registry.npmjs.org/probot)
- `@octokit/webhooks-methods` has 0 dependencies. `hono` has 0 dependencies. — [npm registry](https://registry.npmjs.org/@octokit%2fwebhooks-methods)

### Inferences
- On Render's free tier, the instance sleeps after inactivity and wake-up takes tens of seconds (another researcher should confirm platform numbers). The 10-150 ms framework import difference is irrelevant there. GitHub webhook delivery times out at about 10 s, though, so the server must acknowledge quickly and process asynchronously. A sleeping instance may make GitHub record a failed delivery.
- For a GitHub Action, each run reinstalls or loads the bundle, so a smaller dependency set (Octokit core or @actions/github) speeds up bundling with ncc/esbuild. Probot's dynamic imports (`npx-import-light`, `import-meta-resolve`) may complicate single-file bundling. This is unverified.

### Gaps
- No published third-party benchmark of cold-start or memory for Probot vs Octokit was found. The numbers above are the researcher's own.
- Steady-state memory under load (pino, throttling queues) was not measured.

## 4. Running the same code inside GitHub Actions (issue_comment / pull_request_review_comment)

### Takeaway
Yes, with either Probot or raw Octokit. In an Action, the event payload is a JSON file at `$GITHUB_EVENT_PATH` and the event name is in `$GITHUB_EVENT_NAME`. You feed these into the same handler registry without signature verification, authenticated with `GITHUB_TOKEN` instead of App JWT. Probot packages this as `@probot/adapter-github-actions`. With Octokit, `webhooks.receive({id, name, payload})` does the same thing in a few lines. JS actions must now declare `runs.using: node24`, because Node 20 was removed from runners in September 2026.

### Cited Findings
- `@probot/adapter-github-actions` 5.0.1: `run(app)` reads `GITHUB_TOKEN` (or `INPUT_GITHUB_TOKEN`/`INPUT_TOKEN`), requires `GITHUB_RUN_ID`, `GITHUB_EVENT_NAME` and `GITHUB_EVENT_PATH`, calls `createProbot({overrides:{githubToken, log}})`, then `probot.receive({id: GITHUB_RUN_ID, name: GITHUB_EVENT_NAME, payload: JSON.parse(readFileSync(GITHUB_EVENT_PATH))})`. Its deps are `@actions/core ^1.10.1`, `pino ^10`, `probot ^14.0.2`, `through2`. — [adapter-github-actions source/README](https://github.com/probot/adapter-github-actions) (read from the installed 5.0.1 package)
- Adapter limitations, per its README: you cannot authenticate as the app (no APP_ID or private key, so you cannot mint or renew tokens). `GITHUB_TOKEN` expires when the job ends or after 6 hours, and is scoped to the current repo. No `WEBHOOK_SECRET` is needed. Dependencies are not installed, so you must commit `node_modules` or compile to a single file. The README example still shows `using: "node20"`. — [adapter-github-actions README](https://github.com/probot/adapter-github-actions)
- GitHub changelog: "Node 20 is no longer available in GitHub Actions". Runners use Node 24 for JS actions, and the `ACTIONS_ALLOW_USE_UNSECURE_NODE_VERSION` opt-out was removed. Maintainers must set `runs.using: node24`. Sources disagree on exact dates (default switch around June 2-16, 2026; removal around September 16-23, 2026). — [GitHub changelog 2026-09-24](https://github.blog/changelog/2026-09-24-node-20-is-no-longer-available-in-github-actions/), [GitHub changelog 2025-09-19](https://github.blog/changelog/2025-09-19-deprecation-of-node-20-on-github-actions-runners/)
- `@octokit/webhooks` `receive({ id, name, payload })` dispatches without verification, alongside `verifyAndReceive` for HTTP — [@octokit/webhooks README](https://github.com/octokit/webhooks.js)
- `actions/github-script`: v8 moved to Node 24 (needs runner ≥ v2.327.1). v9 adopted `@actions/github` v9, which is ESM-only, so `require('@actions/github')` no longer works in scripts. `getOctokit` is now injected (redeclaring it with const/let throws SyntaxError). Injected globals are `github`, `context`, `core`, `glob`, `io`, `exec`, `getOctokit` and a wrapped `require`. ESM files need an absolute path plus `"type":"module"` and are loaded with `await import(...)`. — [actions/github-script README](https://github.com/actions/github-script)
- `@actions/github` 9.1.1 and `@actions/core` 3.0.1 (both 2026-04-21) are ESM. — [npm @actions/github](https://www.npmjs.com/package/@actions/github), [npm @actions/core](https://www.npmjs.com/package/@actions/core)

### Inferences
- Recommended "one codebase, two runtimes" pattern with plain Octokit:
  - Core: `registerHandlers(webhooks)` binds `issue_comment.created` and `pull_request_review_comment.created` to a slash-command dispatcher.
  - Server entry: `new App({appId, privateKey, webhooks:{secret}})` plus `createNodeMiddleware` or `createWebMiddleware`. Handlers get an installation-scoped `octokit`.
  - Action entry: `new Webhooks({secret: "unused"})` with the same handlers, then `await webhooks.receive({id: GITHUB_RUN_ID, name: GITHUB_EVENT_NAME, payload})`. Here the handler's Octokit must be injected separately: `new Octokit({auth: GITHUB_TOKEN})` or `@actions/github.getOctokit`. Design the handler to take an `octokit` argument instead of relying on `event.octokit`. This mirrors exactly what the Probot adapter does internally.
- Alternatively, skip a custom action and run the shared module from `actions/github-script@v9` via `await import('${{ github.workspace }}/dist/action.js')`. That avoids `action.yml` and bundling, but it couples you to github-script's injected globals.
- In Actions mode, comments are posted as `github-actions[bot]` unless you mint an App installation token in the workflow (for example with `actions/create-github-app-token`, not researched here). Also, `GITHUB_TOKEN`-authored comments do not trigger further workflows, which is good for loop-avoidance.
- Long agent runs (Claude Code or opencode) fit the Actions model better than free PaaS. A job can run up to 6 hours, versus a webhook handler that must answer within about 10 s and then work in the background on a 512 MB box.

### Gaps
- Not confirmed: whether `@probot/adapter-github-actions` 5.0.1 works unmodified under `node24` (it likely does, since Probot 14 supports Node ≥22). Its pinned `@actions/core ^1.10.1` predates the ESM-only `@actions/core` 3.x.
- `actions/github-script` latest release tag and date were not visible on the fetched page.

## 5. Edge runtimes (Cloudflare Workers, Deno)

### Takeaway
Octokit runs on Deno and Web-standard runtimes: `createWebMiddleware`, and Probot 14.3 explicitly supports Deno >2.7. The main Workers pitfall is the App private key. GitHub issues a PKCS#1 key, but WebCrypto requires PKCS#8, so you must convert it.

### Cited Findings
- `universal-github-app-jwt` (used by `@octokit/auth-app`) needs a PKCS#8 key under WebCrypto. GitHub's downloaded key is PKCS#1, so convert it with `openssl` or Node crypto before storing it as a Worker secret. Historical issues include #70 (`ERR_OSSL_ASN1_HEADER_TOO_LONG`) and #109 (closed). — [universal-github-app-jwt npm](https://npmjs.com/package/universal-github-app-jwt), [gr2m Cloudflare Worker example](https://github.com/gr2m/cloudflare-worker-github-app-example), [ecosyste.ms issue list](https://issues.ecosyste.ms/hosts/GitHub/repositories/gr2m%2Funiversal-github-app-jwt/issues)
- Probot 14.3.0: "Deno runtime now requires Deno >2.7.0" — [Probot releases](https://github.com/probot/probot/releases)
- Octokit README: works in browsers, Node and Deno (esm.sh). It does not mention Cloudflare Workers. Node proxies need a custom fetch (undici ProxyAgent). — [octokit.js README](https://github.com/octokit/octokit.js)

### Inferences
- Edge or serverless is a poor fit for the agent-dispatch part (long-running CLI processes). It is only suitable as a thin webhook receiver that enqueues work, for example by triggering a `workflow_dispatch` or `repository_dispatch` in GitHub Actions. This hybrid is cheap and avoids free-tier sleep issues.
- Note for PaaS proxies: Node's native fetch does not honor `HTTPS_PROXY` without a custom dispatcher. This is relevant if you deploy behind corporate or egress proxies.

### Gaps
- No current (2026) confirmation that Octokit App auth works end-to-end on Workers. The gr2m example's last-update date was not checked.

## 6. Cons, pain points, breaking changes, complaints

### Takeaway
The recurring pain is ESM-only plus Node-floor churn: Probot v14, Octokit v5/v20+, @actions/* v9/v3 and github-script v9 all broke `require` users. Probot additionally removed its built-in Express server in v14, had a long release gap in 2026, and has a near-unused Actions adapter. The Chat SDK carries Vercel/Next.js and state-store assumptions and has no slash-command support.

### Cited Findings
- Probot v14: ESM-only; Express removed; Node ≤20.17 and 21 dropped; legacy Octokit method access removed; `createNodeMiddleware` became async; and (v14.1) the server binds to localhost by default. That last change matters on PaaS, where you must bind 0.0.0.0 (for example via `HOST`). — [probot/example-nitro PR #25 / release-note excerpts](https://github.com/probot/example-nitro/pull/25) (mirrored excerpts; verify against official changelog)
- github-script v9 breaks `require('@actions/github')` and `const getOctokit` declarations. v5 earlier moved REST methods under `github.rest.*`. — [actions/github-script README](https://github.com/actions/github-script)
- Octokit TS users must use `node16`/`nodenext` module resolution — [octokit.js README](https://github.com/octokit/octokit.js)
- Pre-nock-14 test suites fail to intercept Octokit's native fetch — [codewithhugo blog](https://codewithhugo.com/nock-node-18-20-22-fails-to-intercept-fetch/)
- Chat SDK GitHub adapter: no slash commands, buffered streaming only, requires a persistent state adapter for multi-tenant installation mapping, and risks self-reply loops without `botUserId` on serverless — [@chat-adapter/github README](https://www.npmjs.com/package/@chat-adapter/github)
- The Probot Actions adapter README still documents `node20`, which GitHub has since removed — [adapter README](https://github.com/probot/adapter-github-actions), [GitHub changelog](https://github.blog/changelog/2026-09-24-node-20-is-no-longer-available-in-github-actions/)

### Inferences
- **Recommendation for this project (lightweight, dual-mode):** use the modular Octokit stack: `@octokit/webhooks` + `@octokit/auth-app` (or `@octokit/app`) + the retry and throttling plugins, behind Hono (`createWebMiddleware`) or plain `node:http` (`createNodeMiddleware`). Add a tiny Actions entrypoint that calls `webhooks.receive()` with the event file. This gets the smallest footprint, GitHub-backed maintenance, and identical handler code in both runtimes. Bundle it with esbuild or ncc into `dist/` for `runs.using: node24`.
- Choose Probot only if you value its conventions (testing harness, `context` helpers, repo config) enough to take on about 4x the dependency weight and a lightly maintained Actions adapter.
- The Chat SDK is attractive if the bot will also serve Slack, Discord or Teams. For a GitHub-only slash-command dispatcher, its state-adapter requirement and missing slash-command support add complexity without benefit.

### Gaps
- No quantitative community-sentiment data (for example, survey results) on Probot vs Octokit was found.
- smee.io reliability or limits in 2026 were not researched. smee-client 5.0.0 (2025-11-13) is current.
