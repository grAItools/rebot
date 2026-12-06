# rebot

rebot is a GitHub App that runs development and review tasks when a developer
mentions it in an issue or pull request comment.

```text
@rebot review deep
@rebot lint
@rebot ask why does the retry loop sleep before the first attempt?
```

Every request is acknowledged within seconds with a status comment that says
how the request was understood. The work then runs on GitHub Actions, in the
repository that asked, with that repository's own inference provider and API
key. Claude Code and opencode are the supported coding agents.

!!! warning "Pre-alpha"

    The package scaffold and the logic that needs neither GitHub nor an agent
    are implemented and tested. The bot cannot be deployed yet.

## Where to go next

- [Quickstart](quickstart.md): set up a checkout and use the parts that exist.
- [Architecture](architecture.md): how the pieces fit, in one page.
- [Design](design.md): the full design, including the security model.
- [API reference](api.md): the public modules.
