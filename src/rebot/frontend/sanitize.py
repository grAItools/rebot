"""Making untrusted result text safe to post as the bot.

A worker's result may be written by an attacker (pull-request code produces
tool results; a prompt-injected agent produces agent results). Posted as-is it
could ping people, create cross-references in other repositories, inject HTML,
or forge the status marker. See section 8 of ``docs/design.md``.
"""

import re

# GitHub's comment limit is 65,536 characters; leave room for the status
# header and marker around the result.
MAX_RESULT_CHARS = 60_000
TRUNCATION_NOTE = "\n\n… (truncated)"

_ZWSP = "\u200b"

# "<" that could open an HTML tag, comment or declaration. Escaping these also
# removes any forged status marker, which is an HTML comment.
_TAG_OPEN = re.compile(r"<(?=[A-Za-z/!?])")
# "@name" and "@org/team" mentions; an "@" inside a word (an email) is not one.
_MENTION = re.compile(r"(?<![\w.])@(?=[A-Za-z0-9])")
# "#123", "owner/repo#123" and "GH-123" issue references.
_ISSUE_NUMBER = re.compile(r"#(?=\d)")
_GH_REFERENCE = re.compile(r"\bGH-(?=\d)", re.IGNORECASE)
# Links to GitHub issues, pulls, commits and discussions create cross-references.
_GITHUB_URL = re.compile(r"(?i)\b(https?://)?(www\.)?github\.com/")


def sanitize_result(text: str) -> str:
    """Return ``text`` with everything that could act on GitHub neutralised.

    The text stays readable: references are broken with zero-width spaces and
    tag-opening ``<`` characters are escaped. One known cost is that such a
    ``<`` inside a code block is shown as ``&lt;``.
    """
    if len(text) > MAX_RESULT_CHARS:
        text = text[: MAX_RESULT_CHARS - len(TRUNCATION_NOTE)] + TRUNCATION_NOTE
    text = _TAG_OPEN.sub("&lt;", text)
    text = _MENTION.sub("@" + _ZWSP, text)
    text = _ISSUE_NUMBER.sub("#" + _ZWSP, text)
    text = _GH_REFERENCE.sub(lambda match: match.group(0) + _ZWSP, text)
    return _GITHUB_URL.sub(lambda match: match.group(0).replace(".", "." + _ZWSP, 1), text)
