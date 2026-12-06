"""Keeping the model key out of published results.

A result is posted publicly and the agent that produced it held the key, so
the worker checks every result before writing it. GitHub masks secrets in logs
only, not in artifacts. See section 4.9 of ``docs/design.md``.
"""

import base64
import re

from rebot.models import Result

LEAK_MESSAGE = (
    "The job's output contained the model API key and was discarded. Rotate the key, then re-run."
)

_WHITESPACE = re.compile(r"\s+")

# Shorter base64 fragments would match ordinary text by chance.
_MIN_BASE64_FORM = 8


def _encodings(secret: str) -> list[str]:
    raw = secret.encode()
    forms = [secret, secret[::-1]]
    # How a byte string looks in base64 depends on its offset modulo 3 within
    # the encoded stream. For each offset, keep the characters that are fully
    # determined by the secret and drop those shared with neighbouring bytes.
    for offset in range(3):
        encoded = base64.b64encode(b"\0" * offset + raw).decode().rstrip("=")
        start = (0, 2, 3)[offset]
        end = len(encoded) - (1 if (offset + len(raw)) % 3 else 0)
        if end - start >= _MIN_BASE64_FORM:
            forms.append(encoded[start:end])
    return forms


def contains_secret(text: str, secret: str) -> bool:
    """Report whether ``text`` contains ``secret`` in a recognisable form.

    Recognised forms are the secret itself, reversed, base64-encoded, and any
    of those broken up by whitespace. This is a best-effort net behind the
    agent sandbox, not a guarantee against a determined encoder.

    Args:
        text: Text about to be published.
        secret: The secret value; an empty secret never matches.
    """
    if not secret:
        return False
    compact = _WHITESPACE.sub("", text)
    return any(form in compact for form in _encodings(_WHITESPACE.sub("", secret)))


def redact(result: Result, secret: str) -> Result:
    """Return ``result``, or a fixed error result if it leaks ``secret``.

    The model output is discarded entirely on a match: a result that contains
    the key once cannot be trusted not to contain it in a form this check
    misses.
    """
    texts = [result.summary_md, result.details_md or ""]
    if any(contains_secret(text, secret) for text in texts):
        return Result(job_id=result.job_id, status="error", summary_md=LEAK_MESSAGE)
    return result
