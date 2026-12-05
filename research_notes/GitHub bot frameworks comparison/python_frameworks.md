# Python frameworks and libraries for GitHub Apps and bots (state as of 2026-12-05)

Scope: a lightweight GitHub App that reacts to PR/issue comments and @mentions (slash-commands such as `/lint`, `/docs`, `/review deep`, `/risk`) and hands work to coding agents (Claude Code, opencode). It must run as a long-running webhook server on free-tier PaaS (512 MB instances that sleep) and also inside GitHub Actions with no external server.

Method notes. Data was collected on 2026-12-05:
- PyPI JSON API (`https://pypi.org/pypi/<pkg>/json`) for versions, release dates, Python requirements and dependencies.
- pypistats.org API (`https://pypistats.org/api/packages/<pkg>/recent`) for downloads.
- GitHub repo pages for stars. The GitHub REST API was not reachable from this session, so contributor counts and commit-activity graphs could not be pulled; see Gaps.
- Footprint numbers are **local measurements** I made on Linux / CPython 3.13.18. For each library I created a fresh venv, ran `pip install <pkg>`, ran `du` on site-packages (the empty-venv baseline with pip is 13 MB), then timed the imports and read `ru_maxrss` in a fresh interpreter (bare interpreter = 10 MB RSS). These are reproducible estimates, not published figures. Cited as "[local measurement]".

---

## 1. Maintenance health of each candidate

### Takeaway
PyGithub and githubkit are the actively developed, healthy options. Both shipped releases in Nov/Dec 2026, and githubkit has the most modern typed/async design. gidgethub (used by CPython's bots) moved to **maintenance-only mode at v6.0.0 (25 Sep 2026)**. octomachinery is effectively dormant (last release Aug 2024), and github3.py is stale (last release Apr 2023).

### Cited Findings

**githubkit (yanyongyu/githubkit)**
- Latest release 0.17.1, uploaded 2026-11-06. Recent cadence: 0.15.4 (2026-04-19), 0.15.5 (2026-05-01), 0.16.0 (2026-06-14), 0.16.1 (2026-08-14), 0.17.0 (2026-10-28), 0.17.1 (2026-11-06). 97 releases in total. Requires Python `>=3.10,<4.0`. — [PyPI githubkit](https://pypi.org/project/githubkit/)
- Downloads: about 978k last month, 192k last week, 30.6k last day. — [pypistats githubkit](https://pypistats.org/packages/githubkit)
- 358 stars, 49 forks, 639 commits on master, 5 open issues, 1 open PR, MIT license. — [GitHub yanyongyu/githubkit](https://github.com/yanyongyu/githubkit)
- Single listed PyPI maintainer: `yanyongyu`. — [PyPI githubkit](https://pypi.org/project/githubkit/)
- Docs say the project is "currently not stable". Minor versions may carry breaking changes, upstream GitHub schema changes can rename models or change field types, and the docs recommend pinning the version with poetry/pdm/uv. — [githubkit docs](https://yanyongyu.github.io/githubkit/)

**gidgethub (gidgethub/gidgethub)**
- Latest release 6.0.1, uploaded 2026-11-20. Before that: 6.0.0 (2026-09-25), 5.4.0 (2025-06-03), 5.3.0 (2023-05-30). Long gaps between releases. Requires Python >=3.10. Author: Brett Cannon. PyPI classifier: "Development Status :: 6 - Mature". — [PyPI gidgethub](https://pypi.org/project/gidgethub/)
- Downloads: about 1.66M last month, 417k last week. — [pypistats gidgethub](https://pypistats.org/packages/gidgethub). This is high for a niche async library and may be inflated by CI/mirror traffic. Treat it with caution.
- 428 stars, 60 forks, 368 commits on main. — [GitHub gidgethub/gidgethub](https://github.com/gidgethub/gidgethub)
- **The README states that as of v6.0.0 (September 25, 2026) the project is "in maintenance-only mode".** Bug reports are accepted and fixed on a best-effort basis. Feature requests and external pull requests are not accepted. — [GitHub gidgethub/gidgethub](https://github.com/gidgethub/gidgethub); [gidgethub changelog](https://gidgethub.readthedocs.io/en/latest/changelog.html)
- CPython's bots still pin it. python/bedevere `requirements.txt` pins `gidgethub==6.0.1` with `aiohttp==3.14.5`, `cachetools`, `sentry-sdk==3.0.0`. python/miss-islington pins `gidgethub==6.0.0` with `aiohttp`, `celery==5.7.0`, `redis==8.1.0`, `cherry_picker==2.8.0`, `stamina`. — [bedevere requirements.txt](https://raw.githubusercontent.com/python/bedevere/main/requirements.txt); [miss-islington requirements.txt](https://raw.githubusercontent.com/python/miss-islington/main/requirements.txt)

**PyGithub (PyGithub/PyGithub)**
- Latest release 2.11.0, uploaded 2026-12-04 (one day before this research). Before that: 2.10.0 (2026-08-20), 2.9.1 (2026-04-14), 2.9.0 (2026-03-22), 2.8.1 (2025-09-02). 110 releases. Requires Python >=3.10. — [PyPI PyGithub](https://pypi.org/project/PyGithub/)
- Downloads: about 44.1M last month, 10.0M last week. By far the most-used Python GitHub client. — [pypistats pygithub](https://pypistats.org/packages/pygithub)
- 7.8k stars, 1.9k forks, 2,592 commits, 267 open issues, 130 open PRs. The README says the project is "actively seeking maintainers". — [GitHub PyGithub/PyGithub](https://github.com/PyGithub/PyGithub)

**octomachinery (sanitizers/octomachinery)**
- Latest release 0.3.11, uploaded 2024-08-26. Versions 0.3.8–0.3.11 were all pushed on 2024-08-25/26, and the previous release was 0.3.7 (2023-06-17). The PyPI metadata still says Python >=3.7. Author: Sviatoslav Sydorenko (@webknjaz). — [PyPI octomachinery](https://pypi.org/project/octomachinery/) — **STALE (no release in more than 2 years)**
- Downloads: about 279/month. — [pypistats octomachinery](https://pypistats.org/packages/octomachinery)
- 59 stars, 13 forks, 690 commits, 29 open issues, 9 open PRs. GPL-3.0 license. There is no explicit deprecation notice. — [GitHub sanitizers/octomachinery](https://github.com/sanitizers/octomachinery)
- Pins `anyio<2.0.0`, an anyio major version from roughly 2020. It also depends on `aiohttp`, `gidgethub>=4.2.0`, `sentry-sdk`, `setuptools-scm`, `click`, `envparse` and `environ-config`. — [PyPI octomachinery](https://pypi.org/project/octomachinery/)

**ghapi (AnswerDotAI/ghapi, formerly fastai)**
- Latest release 2.1.6, uploaded 2026-11-29. Monthly-ish releases through 2026 (2.1.1 on 2026-08-10 through 2.1.6). Requires Python >=3.11. Author: Jeremy Howard. — [PyPI ghapi](https://pypi.org/project/ghapi/)
- Downloads: about 18.2M last month. — [pypistats ghapi](https://pypistats.org/packages/ghapi). This is probably mostly transitive pulls from the fast.ai/nbdev ecosystem rather than direct bot use (inference).
- Dependencies in the 2.x line changed to `fastcore>=2.2.23`, `fastspec`, `fasttransport`. — [PyPI ghapi](https://pypi.org/project/ghapi/)

**github3.py (sigmavirus24/github3.py)**
- Latest release 4.0.1, uploaded 2023-04-26. Python >=3.7. — [PyPI github3.py](https://pypi.org/project/github3.py/) — **STALE (no release since April 2023)**
- Still about 6.0M downloads/month, mostly through legacy dependents. — [pypistats github3-py](https://pypistats.org/packages/github3-py)

**flask-githubapp (bradshjg/flask-githubapp), the "Probot spirit" Flask extension**
- Releases: 0.1.0 (2018-12-28), 0.2.0 (2019-02-11), 0.3.0 (2021-01-17), 0.4.0 (2025-08-27). Depends on `flask` and `github3.py`, which is stale. — [PyPI flask-githubapp](https://pypi.org/project/flask-githubapp/)
- About 2.1k downloads/month. — [pypistats flask-githubapp](https://pypistats.org/packages/flask-githubapp)
- Describes itself as a "Flask extension for rapid Github app development in Python, in the spirit of probot". — [GitHub bradshjg/flask-githubapp](https://github.com/bradshjg/flask-githubapp)

**"Probot for Python"**
- A search turned up no mature Python equivalent of Probot. The closest are flask-githubapp and octomachinery. Probot itself is Node-only. A Rust analogue (octofer) exists. — [flask-githubapp](https://github.com/bradshjg/flask-githubapp); [octofer docs.rs](https://docs.rs/crate/octofer/latest)
- No PyPI package named `githubapp` exists (the PyPI JSON API returned 404). — [PyPI](https://pypi.org/project/githubapp/)

### Inferences
- **Bus factor.** githubkit is effectively one maintainer (yanyongyu), although release cadence is high. gidgethub is now formally maintenance-only, so new GitHub features (new webhook events, auth changes) will not be added. PyGithub has the most contributors but publicly says it is short on maintainers. All three carry some long-term risk. PyGithub's risk is the lowest because of its sheer adoption (44M downloads a month), including adoption by PR-Agent.
- octomachinery, github3.py and flask-githubapp (which is built on github3.py) should not be chosen for a new project in 2026.

### Gaps
- Stars for ghapi and github3.py, contributor counts, and commit-frequency graphs for all repos were not collected. The GitHub API was blocked in this session and the repo pages did not render contributor counts.
- I did not verify the date of the last commit to octomachinery's default branch (the repo page did not show it). The "dormant" call rests on PyPI release dates.

---

## 2. Feature comparison (webhook verification, App JWT + installation tokens, typed payloads, async, retry/rate limits, GraphQL, testing)

### Takeaway
githubkit is the only candidate that offers all of these in one package: webhook verify plus typed Pydantic event parsing, App JWT and installation tokens with caching, sync and async, auto-retry, throttling, GraphQL and a GitHub Actions auth strategy. gidgethub gives a minimal async core with an event router and App helpers. Since 6.0.0 it also manages App JWTs, but payloads stay untyped dicts. PyGithub has strong sync REST, App auth and retry support, but no webhook handling and no async.

### Cited Findings

**githubkit 0.17.1** (verified by reading the installed package source [local measurement]; feature list from [githubkit docs](https://yanyongyu.github.io/githubkit/) and the [README](https://github.com/yanyongyu/githubkit))
- **Auth strategies** in `githubkit/auth/`: `TokenAuthStrategy`, `AppAuthStrategy`, `AppInstallationAuthStrategy`, `ActionAuthStrategy`, `OAuthAppAuthStrategy`, `OAuthTokenAuthStrategy`, `OAuthWebAuthStrategy`, `OAuthDeviceAuthStrategy`, `UnauthAuthStrategy`. App auth needs the `auth-app` extra, which pulls in `pyjwt[crypto]`. — [PyPI githubkit](https://pypi.org/project/githubkit/)
- **Token caching.** The App JWT is backdated 1 minute, expires after 10 minutes and is cached for 8 minutes. The installation token is cached until its `expires_at`, minus a safety margin. Both use the configurable `cache_strategy` (in-memory by default, Redis is possible). [local measurement: `githubkit/auth/app.py`]
- **Webhooks.** `githubkit.webhooks` exports `verify`, `sign`, `parse`, `parse_obj`, `parse_without_name` and `normalize_payload`. These delegate to `githubkit_schemas.latest.webhooks.WebhookNamespace`. Event models such as `IssueCommentEvent` are Pydantic models. The README describes webhook Pydantic validation as optional. [local measurement]; [GitHub README](https://github.com/yanyongyu/githubkit)
- **Async.** Both sync and async calls, fully typed. Built on httpx (with httpx2 support mentioned in the docs) and anyio. — [githubkit docs](https://yanyongyu.github.io/githubkit/)
- **Retry and rate limits.** `auto_retry=True` is the default. It uses `RetryRateLimit`, which honours `retry_after`, and `RetryServerError`, and accepts a custom `RetryDecisionFunc`. A `LocalThrottler(max_concurrency)` limits request concurrency. [local measurement: `githubkit/retry.py`, `throttling.py`, `config.py`]
- **GraphQL.** `github.graphql(...)` and `github.async_graphql(...)`, plus a GraphQL paginator. [local measurement: `githubkit/github.py`, `githubkit/graphql/`]
- **HTTP caching** through Hishel (ETag / conditional requests). — [githubkit docs](https://yanyongyu.github.io/githubkit/)
- **REST API versioning.** Pydantic models were split into a separate package, `githubkit-schemas`, with versioned subpackages. The installed version is `githubkit-schemas 26.12.1` with `latest` and `v2026_03_10`. Importing `githubkit.versions.latest` now raises a DeprecationWarning saying to use `githubkit_schemas.latest`, so the import path moved recently. [local measurement]

**gidgethub 6.0.1** (source: [changelog](https://gidgethub.readthedocs.io/en/latest/changelog.html); installed source [local measurement])
- Sans-I/O core (`gidgethub.sansio`). Backends for aiohttp, tornado and httpx. **The `httpx` extra now installs `httpx2`**, and a separate `httpx2` extra exists. — [changelog](https://gidgethub.readthedocs.io/en/latest/changelog.html); [PyPI](https://pypi.org/project/gidgethub/)
- `gidgethub.routing.Router` dispatches webhook events by event name and action. `sansio.Event.from_http(headers, body, secret=...)` verifies the HMAC signature. Payloads are plain dicts, not typed models. [local measurement: module list `routing.py`, `sansio.py`]
- `gidgethub.apps.get_jwt(app_id=, private_key=, expiration=)` and `get_installation_access_token(...)`. **New in 6.0.0:** `GitHubAPI(app_id=..., private_key=...)` provides managed App auth in which "JWTs are generated, cached, and refreshed automatically". JWT issue time is backdated 60 s for clock drift. The changelog does not mention installation-token caching; bedevere layers `cachetools` on top for that. — [changelog](https://gidgethub.readthedocs.io/en/latest/changelog.html); [bedevere requirements.txt](https://raw.githubusercontent.com/python/bedevere/main/requirements.txt)
- **Rate limits (6.0.0).** New overridable hooks `manage_rate_limit()` and `requests_in_flight` for throttling/backpressure, and `handle_rate_limit_error()` for retries. `HTTPException.headers` was added. There is no built-in automatic retry; you override the hooks. — [changelog](https://gidgethub.readthedocs.io/en/latest/changelog.html)
- `graphql()` is supported and returns the `"data"` value. — [changelog](https://gidgethub.readthedocs.io/en/latest/changelog.html)
- Optional `cache` argument (a mapping, e.g. cachetools) for ETag caching. [local measurement: `gidgethub/abc.py`]
- **Breaking changes in 6.0.0.** Python 3.8/3.9 dropped (min 3.10). The httpx extra switched to httpx2. `format_url()` slash normalization changed. A 422 with string `errors` now raises `ValidationError` instead of `TypeError`. — [changelog](https://gidgethub.readthedocs.io/en/latest/changelog.html)

**PyGithub 2.11.0** (installed source [local measurement]; [GitHub](https://github.com/PyGithub/PyGithub))
- `github.Auth` classes: `Token`, `Login`, `JWT`, `AppAuth`, `AppAuthToken`, `AppInstallationAuth`, `AppUserAuth`, `NetrcAuth`. `AppInstallationAuth` refreshes the installation token automatically when it is within `TOKEN_REFRESH_THRESHOLD_TIMEDELTA` of `expires_at`. `GithubIntegration` provides `get_github_for_installation`, `get_access_token`, `get_repo_installation`, `get_org_installation` and similar. [local measurement: `github/Auth.py`, `github/GithubIntegration.py`]
- **Retry.** `Github(retry=GithubRetry())` is the default. `GithubRetry` subclasses `urllib3.Retry` and handles secondary rate limits. `seconds_between_requests` throttles requests. [local measurement: `github/MainClass.py`, `github/GithubRetry.py`]
- GraphQL: the Requester has a GraphQL URL and helpers used by some objects. This is not a first-class typed GraphQL client. [local measurement: `github/Requester.py`]
- **No webhook verification or parsing, and no async.** Sync only, built on `requests`/`urllib3`. — [PyPI PyGithub](https://pypi.org/project/PyGithub/) deps: `pynacl, requests, pyjwt[crypto], typing-extensions, urllib3`

**ghapi 2.1.6**
- Thin, dynamically generated client from the OpenAPI spec. Auth is by `token`/`GITHUB_TOKEN`, or by a pre-made JWT through `jwt_token`/`GITHUB_JWT_TOKEN`. It **does not generate App JWTs or exchange installation tokens itself**, and has no webhook verification. [local measurement: `ghapi/core.py`]
- GraphQL module (`ghapi/graphql.py`, `gql_spec.py`). [local measurement]

**github3.py 4.0.1**
- `login_as_app`, `login_as_app_installation` and the `app_installation*` methods. Sync, built on `requests`. No releases since 2023. [local measurement]; [PyPI](https://pypi.org/project/github3.py/)

**octomachinery 0.3.11**
- A Probot-like framework on top of gidgethub plus aiohttp. Decorators `process_event_actions` / `process_webhook_payload`, a runtime context with an installation API client, and a `run_app` launcher. — [GitHub sanitizers/octomachinery](https://github.com/sanitizers/octomachinery)

**Testing support**
- githubkit: models are Pydantic, so test fixtures can be built from JSON payloads with `parse_obj`. Being httpx-based, it works with respx/httpx `MockTransport` (inference from httpx usage; no dedicated testing docs found).
- gidgethub: the sans-I/O design lets you test the router with a fake `GitHubAPI` subclass. bedevere's test suite uses this pattern (inference from the design; the test code was not fetched).

### Inferences
- **Slash-command bot on a webhook server:** githubkit `verify` + `parse` gives a typed `IssueCommentEvent` (so `comment.body`, `issue.pull_request` and `installation.id` are type-checked). `AppInstallationAuthStrategy` then posts replies and reactions with cached tokens. This needs the least glue code.
- gidgethub's `Router` is the nicest small event-dispatch abstraction. You could reproduce it in about 30 lines on top of githubkit.
- PyGithub needs a separate webhook verifier (stdlib `hmac.compare_digest`, about 5 lines) and blocking calls inside an async server, which means a threadpool or BackgroundTasks.

### Gaps
- I did not test githubkit's handling of GitHub's newest webhook event types against the 2026-12 schema version.
- I found no official published testing utilities for any of the libraries.

---

## 3. Footprint (dependencies, install size, import time, memory)

### Takeaway
All candidates fit easily into a 512 MB instance; resident memory after import is 37–72 MB. githubkit is the heaviest: 73 MB installed, about 250–550 ms import, about 47–72 MB RSS once models load. Most of that comes from the 31 MB `githubkit-schemas` package and pydantic. gidgethub is the leanest of the App-capable libraries.

### Cited Findings
All numbers below are [local measurement] on CPython 3.13.18 / Linux, warm filesystem cache, with no web framework installed. site-packages size includes pip (~13 MB baseline). Package count includes pip.

| Library (install spec) | site-packages | packages | import time (warm, 2 runs) | max RSS after import |
|---|---|---|---|---|
| `githubkit[auth-app]` 0.17.1: `GitHub, AppAuthStrategy, webhooks.parse/verify` | 73 MB (githubkit-schemas 31 MB, cryptography 16 MB, pydantic+core 8.4 MB) | 22 | 303 / 246 ms | 47 MB |
| same, plus `IssueCommentEvent` model import and touching `rest.issues/pulls/reactions` | — | — | 548 ms | 72 MB |
| `gidgethub[httpx]` 6.0.1: `httpx, routing, sansio, apps` | 32 MB | 14 | 174 / 123 ms | 37 MB |
| `PyGithub` 2.11.0: `Github, GithubIntegration, Auth` | 38 MB | 12 | 237 / 184 ms | 45 MB |
| `ghapi` 2.1.6 | 20 MB | 12 | 150 / 149 ms | 37 MB |
| `github3.py` 4.0.1 | 36 MB | 14 | 184 / 167 ms | 42 MB |
| bare interpreter | — | — | 0 | 10 MB |

- githubkit runtime deps: `anyio`, `httpx<1`, `hishel[async,httpx]>=1.4`, `typing-extensions`, `pydantic>=1.9.1,<3`, `githubkit-schemas`. The `auth-app` extra adds `pyjwt[crypto]`. — [PyPI githubkit](https://pypi.org/project/githubkit/)
- gidgethub deps: `uritemplate`, `PyJWT[crypto]`, `typing_extensions`, plus a backend extra (aiohttp / tornado / httpx2). — [PyPI gidgethub](https://pypi.org/project/gidgethub/)
- PyGithub deps: `pynacl`, `requests`, `pyjwt[crypto]`, `typing-extensions`, `urllib3`. — [PyPI PyGithub](https://pypi.org/project/PyGithub/)

### Inferences
- FastAPI already depends on pydantic, so in a FastAPI app githubkit's extra cost over gidgethub is mainly the schemas package (about 31 MB on disk) plus about 100–400 ms of import time. That cost is negligible next to the coding-agent subprocess (Claude Code / opencode are Node-based CLIs with far larger footprints).
- On sleeping free instances, cold-start latency is dominated by the PaaS wake-up time (tens of seconds on Render free, per the PaaS researcher's scope), not by Python imports. Either way the webhook handler should ACK within GitHub's 10-second timeout and do the work in the background.
- githubkit loads models lazily, so importing only the webhook and the REST namespaces you use keeps RSS near 50–70 MB.

### Gaps
- I did not measure cold (empty page cache) import times or Docker image sizes, and did not measure memory under load with a running ASGI server.
- I did not measure an install with FastAPI / Litestar / Starlette.

---

## 4. Running the same code inside GitHub Actions (GITHUB_EVENT_PATH + GITHUB_TOKEN)

### Takeaway
None of the libraries offers a turnkey "same handler, two transports" mode, but the pattern is simple. Read `GITHUB_EVENT_NAME` and `GITHUB_EVENT_PATH`, parse the JSON into the same event model the webhook server uses, and authenticate with `GITHUB_TOKEN` instead of an installation token. githubkit supports this most directly (`ActionAuthStrategy` plus `parse_obj(event_name, json)`). PR-Agent is the prior-art proof that the pattern works at scale.

### Cited Findings
- **githubkit** `ActionAuthStrategy` reads `GITHUB_TOKEN`, falling back to `INPUT_GITHUB_TOKEN`, and raises if neither is set. Combined with `githubkit.webhooks.parse_obj(event_name, payload_dict)`, the Actions entry point can produce the same typed event objects as the webhook route. [local measurement: `githubkit/auth/action.py`, `githubkit/webhooks/__init__.py`]
- **gidgethub** ships `gidgethub.actions` with `workspace()`, `event()` (loads the `GITHUB_EVENT_PATH` JSON), `command()` (workflow commands), `setenv()` and `addpath()`. The dict from `event()` can be fed to the same `Router` via a `sansio.Event(data, event=..., delivery_id=...)` (inference from the API). [local measurement: `gidgethub/actions.py`]
- **ghapi** has `ghapi.actions` helpers: `github_token()` (reads `GITHUB_TOKEN` or the github context), `actions_output`, `actions_debug/warn/error`, `actions_group`, `actions_mask`, `example_payload(event)`, and workflow-file generation. [local measurement: `ghapi/actions.py`]
- **octomachinery** has an `octomachinery/app/action/` runner. Its `config.py` and CLI read `GITHUB_EVENT_PATH`, so it historically supported "run as Action" mode. The package is stale (see section 1). [local measurement: wheel contents of octomachinery 0.3.11]
- **PyGithub** has no Actions-specific helper. Use `Github(auth=Auth.Token(os.environ["GITHUB_TOKEN"]))` and `json.load(open(os.environ["GITHUB_EVENT_PATH"]))`. This is how PR-Agent does it (next item).
- **PR-Agent's Actions runner** (`pr_agent/servers/github_action_runner.py`) reads `GITHUB_EVENT_NAME`, `GITHUB_EVENT_PATH` and `GITHUB_TOKEN` from the environment and sets `GITHUB.USER_TOKEN` from `GITHUB_TOKEN`. It extracts the PR URL from `pull_request` or `issue.pull_request` (and `workflow_run.pull_requests[0]` for workflow_run) and calls the same `PRAgent().handle_request(url, body)` used by the webhook server. [local measurement: pr-agent 0.51.0 sdist]; [PyPI pr-agent](https://pypi.org/project/pr-agent/)

### Inferences
- **Recommended structure for our bot.** Write a transport-agnostic `handle(event_name, payload, gh_client)` core. Then add two thin adapters:
  - (a) ASGI route: verify the HMAC, parse the event, build an installation client, then `BackgroundTasks` or a queue calls `handle`.
  - (b) `python -m bot.action`: read `GITHUB_EVENT_NAME` and `GITHUB_EVENT_PATH`, build a `GITHUB_TOKEN` client, call `handle`.
  - githubkit makes both adapters about 10 lines each, and both give the same typed events.
- Differences to handle in Actions mode. `GITHUB_TOKEN` comments appear as `github-actions[bot]`, not the App's identity, unless you mint an App installation token in the workflow with `actions/create-github-app-token`; githubkit `AppInstallationAuthStrategy` can do the same thing in-process. Permissions are limited by the workflow `permissions:` block. Events created with `GITHUB_TOKEN` do not trigger further workflows. Slash-command workflows triggered by `issue_comment` run on the default branch.

### Gaps
- I did not verify the current GitHub documentation on `GITHUB_TOKEN` comment identity and recursion rules in this session. Those are standard GitHub behaviours, but the Node/Actions researcher should confirm them.

---

## 5. Combination patterns (FastAPI / Starlette / Litestar / Flask with githubkit or gidgethub; Pydantic payloads)

### Takeaway
The proven 2026 Python pattern has three parts: an ASGI framework (FastAPI/Starlette) for the webhook endpoint, a GitHub client library for auth and API calls, and background execution so the webhook returns within GitHub's timeout. PR-Agent uses FastAPI + Starlette `BackgroundTasks` + PyGithub. CPython's bots use aiohttp + gidgethub (+ celery/redis in miss-islington).

### Cited Findings
- **PR-Agent GitHub App server** (`pr_agent/servers/github_app.py`):
  - Uses `fastapi.APIRouter` with `@router.post("/api/v1/github_webhooks")`, Starlette `BackgroundTasks`, `starlette_context` `RawContextMiddleware`, and runs under `uvicorn`.
  - Verifies signatures with its own `verify_signature(body_bytes, webhook_secret, signature_header)` built on stdlib `hmac`.
  - Filters bot senders with `is_bot_user` and dispatches comments through `handle_comments_on_pr(...)` → `PRAgent.handle_request`.
  - Optional Prometheus metrics endpoint. [local measurement: pr-agent 0.51.0 sdist]
- PR-Agent runtime deps include `fastapi<1,>=0.141.1`, `starlette<2,>=1.6.0`, `uvicorn`, `gunicorn==26.2.0`, `uvicorn-worker`, `pydantic==2.14.3`, `dynaconf`, `litellm==1.110.1`, `anthropic>=0.69.0`, `openai`, `tenacity`, `PyJWT`, `GitPython`, `loguru`, `langfuse`, OpenTelemetry and `prometheus-client`. GitHub access is the optional extra `PyGithub<3,>=2.10`; there are extras for gitlab, bitbucket, azure, gitea, codecommit, and `mangum` for AWS Lambda. — [PyPI pr-agent](https://pypi.org/project/pr-agent/)
- **bedevere** stack: aiohttp + gidgethub 6.0.1 + cachetools + sentry-sdk. — [bedevere requirements.txt](https://raw.githubusercontent.com/python/bedevere/main/requirements.txt)
- **miss-islington** stack: aiohttp + gidgethub 6.0.0 + celery + redis + stamina (retries) + cherry_picker. Long-running work goes to a celery worker. — [miss-islington requirements.txt](https://raw.githubusercontent.com/python/miss-islington/main/requirements.txt)
- **flask-githubapp** pattern: Flask + github3.py with `@github_app.on("issue_comment.created")` style hooks (Probot spirit). Built on the stale github3.py. — [GitHub bradshjg/flask-githubapp](https://github.com/bradshjg/flask-githubapp)

### Inferences
- **For our bot:** FastAPI or Starlette + githubkit (async, typed) is the best fit. FastAPI's dependency on pydantic overlaps with githubkit's models, and `async_graphql` / `rest.issues.async_create_comment` fit an async server.
  - Use a raw `Request` body for HMAC verification. Do not let FastAPI parse the body first, because the signature is computed over the raw bytes.
  - Return 202 immediately, then run the agent in a background task or a subprocess queue. A celery/redis stack like miss-islington's is too heavy for free tiers; an in-process asyncio queue plus a persisted "in-progress" marker (a reaction or comment) is enough.
- Litestar would work equally well, but no surveyed bot uses it (no evidence either way).

### Gaps
- I found no maintained Python library that provides a ready-made slash-command parser for GitHub comments. PR-Agent's `is_command_comment` and command registry are internal, not a reusable package.

---

## 6. Prior art: Qodo PR-Agent architecture (App + Action + CLI from one codebase)

### Takeaway
PR-Agent (now under the community org "The-PR-Agent") is the best Python reference for a slash-command bot that runs as a GitHub App, as a GitHub Action and as a CLI. Its key design choice is a provider-agnostic core, `PRAgent.handle_request(pr_url, command)`, with thin per-transport "servers" and per-platform "git_providers". On GitHub it uses PyGithub, with `DEPLOYMENT_TYPE` switching between `user` (token) and `app` (GithubIntegration) auth.

### Cited Findings
- About 16.9k stars and 2.3k forks, MIT license. Qodo donated the project to the community. It is described as "fully community-owned", is "in the process of being donated to an open-source foundation", and has its first external maintainer (@naorpeled). The repo now lives at The-PR-Agent/pr-agent; Docker images from 0.34.2 onward are `pragent/pr-agent`. Run modes listed: GitHub Action (recommended), CLI via pip, GitLab webhook, Bitbucket app, Azure DevOps, Docker / self-hosted. — [GitHub qodo-ai/pr-agent → The-PR-Agent/pr-agent](https://github.com/qodo-ai/pr-agent)
- Latest PyPI release 0.51.0, uploaded 2026-11-30. Requires Python >=3.12. About 80.6k downloads/month. — [PyPI pr-agent](https://pypi.org/project/pr-agent/); [pypistats pr-agent](https://pypistats.org/packages/pr-agent)
- `pr_agent/servers/` holds one entry point per transport:
  - `github_app.py` (FastAPI webhook), `github_action_runner.py` (Actions), `github_polling.py` (polls notifications, no public endpoint), `github_lambda_webhook.py` + `lambda_handoff.py` (AWS Lambda via mangum).
  - Others: `gitlab_webhook.py`, `gitlab_lambda_webhook.py`, `bitbucket_app.py`, `bitbucket_server_webhook.py`, `azuredevops_server_webhook.py`, `gitea_app.py`, `gerrit_server.py`.
  - Shared logic in `github_common.py` and `utils.py`; `request_body_limit.py`; `gunicorn_config.py`.
  - `pr_agent/git_providers/` has one provider per platform (github, gitlab, bitbucket, azuredevops, gitea, gerrit, codecommit, local_git) behind `git_provider.py`.
  - `pr_agent/cli.py` is the CLI entry point. [local measurement: pr-agent 0.51.0 sdist]
- `github_provider.py` imports `from github import Auth, Github, GithubException, GithubIntegration, GithubRetry, RateLimitExceededException`. A `_deployment_type()` setting (`GITHUB.DEPLOYMENT_TYPE`, default `"user"`) chooses between token auth (Actions/CLI) and `GithubIntegration(auth=Auth.AppAuth(...))` (App mode). A code comment notes that `Auth.AppAuth` validates inputs with bare `assert`s, so the code wraps them. [local measurement]
- Configuration is layered with dynaconf: `pr_agent/settings/configuration.toml`, overridden by per-repo `.pr_agent.toml` and by env vars or Action inputs. LLM access goes through LiteLLM. — [GitHub README](https://github.com/qodo-ai/pr-agent); [PyPI deps](https://pypi.org/project/pr-agent/)

### Inferences
- Patterns to copy:
  1. A single `handle_request(target_url, command_text)` core.
  2. Per-transport adapters, with polling mode as a third option for hosts that cannot accept inbound webhooks.
  3. An auth-mode switch (`user` vs `app`).
  4. Bot-sender filtering to avoid loops.
  5. Dynaconf-style layered config with per-repo overrides.
- PR-Agent shows that PyGithub (sync) inside FastAPI works in production. A greenfield async design would get more from githubkit.
- PR-Agent itself is heavy: litellm, OpenTelemetry, langfuse, and pinned versions of many packages. It is a reference architecture, not a library to embed.

### Gaps
- I did not inspect how PR-Agent's FastAPI server runs long jobs (BackgroundTasks vs. separate workers) under gunicorn in production, beyond the imports seen.

---

## 7. Cons, known pain points and breaking changes (summary per candidate)

### Takeaway
The main risks are githubkit's frequent breaking minor releases, gidgethub's feature freeze, PyGithub being sync-only with a maintainer shortage, and the dormancy of every "framework-level" Python option (octomachinery, flask-githubapp/github3.py).

### Cited Findings
- **githubkit:** not stable, and minor versions can break (pin with uv/poetry). Model names and field types change with upstream schema changes. — [githubkit docs](https://yanyongyu.github.io/githubkit/). The models moved to `githubkit_schemas`, and `githubkit.versions.latest` now emits a DeprecationWarning. [local measurement]. It has the largest install (73 MB). [local measurement]
- **gidgethub:** maintenance-only since 6.0.0; feature requests and external PRs are not accepted. — [GitHub README](https://github.com/gidgethub/gidgethub). 6.0.0 breaking changes are listed in section 2. — [changelog](https://gidgethub.readthedocs.io/en/latest/changelog.html). Payloads are untyped dicts.
- **PyGithub:** sync-only. The project is "actively seeking maintainers". — [GitHub](https://github.com/PyGithub/PyGithub). `Auth.AppAuth` uses bare asserts for validation, per PR-Agent's code comment. [local measurement]. It has no webhook support.
- **octomachinery:** last release in Aug 2024, `anyio<2.0.0` pin, GPL-3.0 license. — [PyPI](https://pypi.org/project/octomachinery/); [GitHub](https://github.com/sanitizers/octomachinery)
- **github3.py / flask-githubapp:** github3.py has had no release since 2023-04-26. — [PyPI](https://pypi.org/project/github3.py/)
- **ghapi:** no App JWT generation and no webhook verification. Python >=3.11. It depends on the fast.ai stack (`fastcore`, `fastspec`, `fasttransport`). — [PyPI](https://pypi.org/project/ghapi/); [local measurement]

### Inferences
- **Overall recommendation:** githubkit, pinned to an exact version, behind a small internal adapter so that a future swap (to PyGithub, or to raw httpx + `hmac` + `pyjwt`) stays cheap. Model the code layout on PR-Agent: a transport-agnostic core plus webhook, Actions and optional polling adapters.
- **Fallback if githubkit churn becomes painful:** gidgethub 6.x. It is frozen but stable and small, and its 6.0 managed App JWT auth plus the `actions` helper still cover the needs. You would add Pydantic models yourself for the few events we handle (issue_comment, pull_request_review_comment, pull_request).

### Gaps
- I did not review the GitHub issue trackers for specific open bug reports (for example githubkit issue themes or PyGithub App-auth bugs). The GitHub API was not reachable.
