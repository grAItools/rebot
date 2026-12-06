# rebot

rebot is a GitHub App that runs development and review tasks when a developer
mentions it in an issue or pull request comment:

```text
@rebot review deep
@rebot lint
@rebot ask why does the retry loop sleep before the first attempt?
```

It acknowledges every request within seconds, then runs the work on GitHub
Actions with the repository's own inference provider and API key, using
Claude Code or opencode as the coding agent.

**Status: pre-alpha.** The package scaffold and the logic that needs neither
GitHub nor an agent are implemented and tested. The webhook pipeline, the
executors and the agent runners are not implemented yet, so the bot cannot be
deployed.

## Installation

rebot is not published to a package index. Work from a checkout:

```bash
git clone https://github.com/grAItools/rebot
cd rebot
uv sync --locked
```

## Example

The parts that exist can be used as a library:

```python
from rebot.commands import REGISTRY
from rebot.grammar import find_mention

mention = find_mention("@rebot review deep", bot_name="rebot")
spec = REGISTRY[mention.command]
print(spec.describe(spec.parse_args(mention.arg_text)))  # deep review
```

## Documentation

- [Quickstart](docs/quickstart.md)
- [Architecture](docs/architecture.md) and the full [design](docs/design.md)
- [API reference](docs/api.md)
- [Contributing](CONTRIBUTING.md), [security policy](SECURITY.md),
    [AI policy](AI_POLICY.md), [changelog](CHANGELOG.md)

## License

BSD-3-Clause. See [LICENSE](LICENSE).
