# Contributing to rebot

rebot follows the
[Python Project Repository Blueprint](https://github.com/grAItools/project-blueprints/blob/main/knowledge/python-project.md)
and the
[Harness-Agnostic Project Blueprint](https://github.com/grAItools/project-blueprints/blob/main/knowledge/harness-agnostic-project.md).
This file records how the blueprint applies here and where rebot deviates.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) 0.11 or newer. uv installs the interpreter
    and every tool from `uv.lock`.
- git, and a POSIX shell for the hook suite (Git Bash or WSL on Windows).
- Network access on the first type check: Pyright downloads its Node runtime.

## Setup

```bash
uv sync --locked --group docs
```

```bash
uv run --locked prek install
```

## Commands

`scripts/check.py` is the one definition of every check. Hooks and CI call it.

| Command                                                     | What it does                                                                      |
| ----------------------------------------------------------- | --------------------------------------------------------------------------------- |
| `uv run --locked python scripts/check.py lint`              | Ruff, repository hygiene, config schemas, ShellCheck, Zizmor, codespell, mdformat |
| `uv run --locked python scripts/check.py type`              | mypy, Pyright, Zuban, Pyrefly                                                     |
| `uv run --locked python scripts/check.py test`              | pytest without coverage                                                           |
| `uv run --locked python scripts/check.py coverage`          | pytest under coverage.py with the 95% gate                                        |
| `uv run --locked python scripts/check.py test-minimum`      | Tests against the lowest declared runtime dependency versions                     |
| `uv run --locked --group docs python scripts/check.py docs` | Strict documentation build                                                        |
| `uv run --locked python scripts/check.py package`           | Build, then verify archive contents, metadata and installation                    |
| `uv run --locked python scripts/check.py fmt`               | Apply fixes and formatting                                                        |

The local completion gate, which must pass before a change is done:

```bash
uv run --locked --group docs python scripts/check.py check
```

The hooks run `lint` and `type` on every commit. The full required CI set adds
`package`, `test-minimum` and the test matrix below.

## Support matrix

|                   | Versions                                        |
| ----------------- | ----------------------------------------------- |
| Python            | 3.13, 3.14, 3.15 (`requires-python = ">=3.13"`) |
| Platforms         | Linux (all versions), Windows (3.13 and 3.15)   |
| Coverage baseline | Linux, Python 3.13                              |

`.python-version` pins the minimum supported Python for development.

## Design and scope

The architecture is described in [docs/design.md](docs/design.md). Read section
8 (security model) before changing anything under `src/rebot/agents/`,
`src/rebot/worker/redaction.py`, `src/rebot/frontend/sanitize.py` or
`src/rebot/policy.py`: those modules are the security boundary.

## Deviations from the blueprint

- **No publication.** rebot is a deployed application, not a library. There is
    no `release.yml`, no package-index publishing and no release tag workflow
    yet. `scripts/release.py` only verifies artifacts.
- **No documentation deployment.** `docs.yml` is not set up; CI builds the
    documentation strictly but does not publish it.
- **No MCP configuration.** The project defines no MCP servers, so
    `.agents/mcp/servers.json` is empty and `sync-mcp.sh` is not implemented.
- **Archived research is exempt from prose checks.** `reports/`,
    `research_notes/` and `docs/design-review.md` are kept as written.
- **Conventional Commits are not adopted.**

## Policies

- [Security policy](SECURITY.md)
- [AI policy](AI_POLICY.md)

## Releases

Versions follow [Semantic Versioning](https://semver.org/). User-visible
changes are summarised in [CHANGELOG.md](CHANGELOG.md). Until a release
workflow exists, a release is a reviewed change to `project.version` and the
changelog.
