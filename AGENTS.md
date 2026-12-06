# rebot

rebot is a GitHub App that runs development and review tasks from comment
mentions. It is pre-alpha: see [README.md](README.md) for what exists.

## Layout

- `src/rebot/` — the package. `docs/design.md` section 11 maps modules to the
    design.
- `tests/` — pytest tests, one file per module area.
- `scripts/check.py` — the one definition of every check.
- `docs/` — user documentation and the design.
- `reports/`, `research_notes/` — archived research; do not edit or reformat.

## Commands

Set up with `uv sync --locked --group docs`. Before calling a change done, run
the completion gate:

```bash
uv run --locked --group docs python scripts/check.py check
```

`uv run --locked python scripts/check.py fmt` applies formatting.
[CONTRIBUTING.md](CONTRIBUTING.md) lists every subcommand and owns the workflow.

## Rules

- Follow `docs/design.md`. If a change needs to depart from it, update the
    design in the same change and say so.
- The modules listed in CONTRIBUTING.md under "Design and scope" are the
    security boundary. Read section 8 of the design before touching them, and
    never weaken a test there to make a change pass.
- Only `src/rebot/github.py` may import the GitHub client library.
- The worker must not read `GITHUB_*` environment variables.
- Never lower a check's threshold or scope to get a change through.

## Policies

Contributors using AI tools follow [AI_POLICY.md](AI_POLICY.md). Harness
configuration is maintained as described in [.agents/README.md](.agents/README.md).
