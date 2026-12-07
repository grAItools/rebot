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

**Status: pre-alpha.** A comment is handled end to end in tests: webhook,
authorisation, acknowledgement, a worker run by the local executor, and the
result on the status comment. The frontend can be
[run against a registered App](docs/running.md), where quick commands work
and have been checked on GitHub. The GitHub Actions executor and its workflows
are implemented, and a tool command (`lint`) has run end to end on GitHub.
Agent commands have not run there yet.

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
