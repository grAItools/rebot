import pytest

from rebot.frontend.sanitize import MAX_RESULT_CHARS, TRUNCATION_NOTE, sanitize_result
from rebot.frontend.status import MARKER_PREFIX, Marker, MarkerError, parse_marker
from rebot.models import JobState

ZWSP = "\u200b"


def test_plain_text_is_unchanged():
    text = "Looks good.\n\n- `a < b` holds\n- email bob@example.com\n- 3 > 2 and x <= y"
    assert sanitize_result(text) == text


@pytest.mark.parametrize("mention", ["@alice", "@org/team", "(@bob)", "cc\n@carol"])
def test_mentions_are_neutralised(mention):
    cleaned = sanitize_result(f"ping {mention} now")
    assert "@" + ZWSP in cleaned
    assert mention not in cleaned


@pytest.mark.parametrize(
    "reference",
    [
        "#12",
        "octo/other#12",
        "GH-12",
        "gh-12",
        "https://github.com/octo/other/issues/12",
        "github.com/octo/other/pull/3",
        "https://www.github.com/octo/other/commit/abc",
    ],
)
def test_cross_references_are_defused(reference):
    cleaned = sanitize_result(f"see {reference}.")
    assert reference not in cleaned
    assert cleaned.replace(ZWSP, "") == f"see {reference}."


@pytest.mark.parametrize(
    "html", ["<img src=x onerror=1>", "</details>", "<!-- hidden -->", "<?php", "<script>"]
)
def test_html_is_escaped(html):
    cleaned = sanitize_result(f"a {html} b")
    assert "<" not in cleaned
    assert "&lt;" in cleaned


def test_a_forged_status_marker_does_not_survive():
    forged = Marker("EVIL", 1, JobState.DONE, "actions").render()
    cleaned = sanitize_result(f"result\n{forged}")
    assert MARKER_PREFIX not in cleaned
    with pytest.raises(MarkerError):
        parse_marker(cleaned)


def test_long_results_are_truncated_to_the_limit():
    cleaned = sanitize_result("x" * (MAX_RESULT_CHARS * 2))
    assert len(cleaned) == MAX_RESULT_CHARS
    assert cleaned.endswith(TRUNCATION_NOTE)
    assert sanitize_result("x" * MAX_RESULT_CHARS) == "x" * MAX_RESULT_CHARS
