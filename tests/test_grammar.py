import pytest

from rebot.grammar import Mention, find_mention


def find(body: str) -> Mention | None:
    return find_mention(body, "rebot")


def test_command_and_arguments_are_split():
    assert find("@rebot review deep") == Mention("review", "deep")
    assert find("@rebot ask  why is   this slow? ") == Mention("ask", "why is   this slow?")


def test_command_word_is_lower_cased_but_arguments_are_kept():
    assert find("@ReBot ASK Why?") == Mention("ask", "Why?")


def test_bare_mention_has_an_empty_command():
    assert find("@rebot") == Mention("", "")


def test_mention_must_lead_its_line():
    assert find("please @rebot review") is None
    assert find("thanks!\n  @rebot lint\nbye") == Mention("lint", "")


@pytest.mark.parametrize("body", ["@rebot-ci lint", "@rebots lint", "@rebot_x lint", "rebot lint"])
def test_other_names_are_not_mentions(body):
    assert find(body) is None


def test_quoted_lines_are_ignored():
    assert find("> @rebot lint\n\nagreed") is None


@pytest.mark.parametrize("fence", ["```", "~~~", "````"])
def test_fenced_code_is_ignored(fence):
    assert find(f"{fence}\n@rebot lint\n{fence}") is None
    assert find(f"{fence}text\n@rebot lint\n{fence}\n@rebot docs") == Mention("docs", "")


def test_a_shorter_or_different_fence_does_not_close_a_block():
    assert find("````\n```\n@rebot lint\n````") is None
    assert find("```\n~~~\n@rebot lint\n```") is None


def test_first_mention_wins():
    assert find("@rebot lint\n@rebot docs") == Mention("lint", "")


def test_bot_name_is_matched_literally():
    assert find_mention("@re.bot lint", "re.bot") == Mention("lint", "")
    assert find_mention("@rexbot lint", "re.bot") is None
