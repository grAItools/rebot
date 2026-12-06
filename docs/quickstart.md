# Quickstart

rebot is not deployable yet. This page shows how to set up a checkout and use
the parts that are implemented.

## Set up

You need [uv](https://docs.astral.sh/uv/) and git.

```bash
git clone https://github.com/grAItools/rebot
cd rebot
uv sync --locked
```

## Parse a command

```python
from rebot.commands import REGISTRY, UsageError
from rebot.grammar import find_mention

mention = find_mention("@rebot review deep", bot_name="rebot")
assert mention is not None

spec = REGISTRY[mention.command]
try:
    args = spec.parse_args(mention.arg_text)
except UsageError as error:
    print(error)
else:
    print(spec.describe(args))  # deep review
```

## Validate a repository configuration

A repository configures rebot in `.github/rebot.yml`:

```yaml
version: 1
agent: opencode
provider: openrouter
model: anthropic/claude-sonnet-5.5
commands:
  lint: { run: "ruff check .", timeout_minutes: 10 }
  ask: { min_role: maintain }
```

```python
from pathlib import Path

from rebot.config import ConfigError, parse_config

try:
    config = parse_config(Path(".github/rebot.yml").read_text(encoding="utf-8"))
except ConfigError as error:
    print(error)
else:
    print(config.min_role("ask").name)  # MAINTAIN
```

## Run the health endpoint

```bash
uv run --with uvicorn uvicorn --factory rebot.frontend.app:create_app
```

`GET /healthz` then returns the running version.
