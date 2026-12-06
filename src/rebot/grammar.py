"""Finding a bot mention in a comment and splitting off the command word.

The grammar is deliberately rigid so that acknowledging a command never needs
a model. See section 4.1 of ``docs/design.md``.
"""

import re
from dataclasses import dataclass

_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")


@dataclass(frozen=True)
class Mention:
    """A bot mention found in a comment."""

    command: str
    """First word after the mention, lower-cased; empty if there was none."""
    arg_text: str
    """Rest of the line after the command word, stripped."""


def find_mention(body: str, bot_name: str) -> Mention | None:
    """Return the first line-leading mention of the bot in a comment body.

    A mention counts only when ``@bot_name`` is the first token on a line.
    Lines inside fenced code blocks and quoted lines (``>``) are skipped, so
    quoting or showing an example of a command never runs it. The name matches
    case-insensitively, as GitHub logins do, and must end at a word boundary:
    ``@rebot-ci`` is not a mention of ``rebot``.

    Args:
        body: The comment's Markdown source.
        bot_name: The bot's mention name, without the ``@``.

    Returns:
        The first mention, or ``None`` when the comment does not address the bot.
    """
    mention = re.compile(rf"@{re.escape(bot_name)}(?![\w-])(.*)", re.IGNORECASE)
    open_fence: str | None = None
    for line in body.splitlines():
        fence = _FENCE.match(line)
        if fence is not None:
            marker = fence.group(1)
            if open_fence is None:
                open_fence = marker
            elif marker[0] == open_fence[0] and len(marker) >= len(open_fence):
                open_fence = None
            continue
        if open_fence is not None or line.lstrip().startswith(">"):
            continue
        match = mention.fullmatch(line.strip())
        if match is None:
            continue
        command, _, arg_text = match.group(1).strip().partition(" ")
        return Mention(command=command.lower(), arg_text=arg_text.strip())
    return None
