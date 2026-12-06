import base64

import pytest

from rebot.models import Result
from rebot.worker.redaction import LEAK_MESSAGE, contains_secret, redact

KEY = "sk-or-v1-0123456789abcdefghijklmnop"


def b64(text: str) -> str:
    return base64.b64encode(text.encode()).decode()


@pytest.mark.parametrize(
    "text",
    [
        f"the key is {KEY}.",
        KEY[::-1],
        "sk-or-v1-0123456789\nabcdefghij klmnop",
        b64(KEY),
        b64("x" + KEY),
        b64("xy" + KEY + "tail"),
        b64(f"ANTHROPIC_API_KEY={KEY}\n"),
        "\n".join(b64(KEY)[i : i + 10] for i in range(0, 48, 10)),
    ],
)
def test_recognisable_forms_of_the_key_are_found(text):
    assert contains_secret(text, KEY)


@pytest.mark.parametrize("text", ["", "nothing here", KEY[:-1], b64("unrelated text entirely")])
def test_other_text_is_not_flagged(text):
    assert not contains_secret(text, KEY)


def test_an_empty_secret_never_matches():
    assert not contains_secret("anything", "")


def test_clean_results_pass_through_unchanged():
    result = Result(job_id="1", status="success", summary_md="fine", details_md="more")
    assert redact(result, KEY) is result


@pytest.mark.parametrize("field", ["summary_md", "details_md"])
def test_a_leaking_result_is_replaced_entirely(field):
    clean = Result(job_id="1", status="success", summary_md="the review", details_md="details")
    redacted = redact(clean.model_copy(update={field: f"oops {KEY}"}), KEY)
    assert redacted == Result(job_id="1", status="error", summary_md=LEAK_MESSAGE)
