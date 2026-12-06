import pytest

from rebot.executors.actions import job_ref_from_run, make_tag, parse_tag
from rebot.models import JobRef

REF = JobRef(repo="octo/repo", issue_number=7, status_comment_id=101, job_id="01JOB")
BOT = "rebot[bot]"


def run(**overrides):
    return {
        "path": ".github/workflows/rebot.yml",
        "event": "workflow_dispatch",
        "triggering_actor": {"login": BOT},
        "display_title": f"rebot {make_tag(REF)}",
        **overrides,
    }


def test_tag_round_trips():
    assert make_tag(REF) == "01JOB.7.101"
    assert parse_tag("octo/repo", make_tag(REF)) == REF


@pytest.mark.parametrize(
    "tag", ["", "01JOB", "01JOB.7", "01JOB.x.101", ".7.101", "a.1.2.3", "a.-1.2"]
)
def test_malformed_tags_are_rejected(tag):
    assert parse_tag("octo/repo", tag) is None


def test_a_bot_dispatched_stub_run_is_accepted():
    assert job_ref_from_run(run(), "octo/repo", BOT) == REF


@pytest.mark.parametrize(
    "overrides",
    [
        {"path": ".github/workflows/ci.yml"},
        {"event": "push"},
        {"triggering_actor": {"login": "mallory"}},  # manual dispatch with a forged tag
        {"triggering_actor": None},
        {"display_title": "01JOB.7.101"},
        {"display_title": "rebot not-a-tag"},
        {"display_title": None},
    ],
)
def test_other_runs_are_ignored(overrides):
    assert job_ref_from_run(run(**overrides), "octo/repo", BOT) is None
