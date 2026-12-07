import pytest
from pydantic import ValidationError

from rebot.models import Job, JobState, Result


def test_job_round_trips_through_json(job):
    assert Job.model_validate_json(job.model_dump_json()) == job


def test_job_rejects_unknown_fields_and_versions(job):
    data = job.model_dump()
    with pytest.raises(ValidationError):
        Job.model_validate({**data, "token": "secret"})
    with pytest.raises(ValidationError):
        Job.model_validate({**data, "schema_version": 3})


def test_the_pull_request_text_needs_envelope_version_2(job):
    data = job.model_dump()
    described = {"pr_title": "Fix it", "pr_body": "Details."}
    assert Job.model_validate({**data, "schema_version": 2, **described}).pr_title == "Fix it"
    assert Job.model_validate({**data, "schema_version": 2}).pr_body is None
    with pytest.raises(ValidationError, match="schema_version 2"):
        Job.model_validate({**data, **described})


def test_result_carries_only_the_job_id():
    assert "job" not in Result.model_fields
    with pytest.raises(ValidationError):
        Result.model_validate(
            {"job_id": "1", "status": "success", "summary_md": "ok", "job": {"repo": "x/y"}}
        )


def test_only_finished_states_are_terminal():
    terminal = {state for state in JobState if state.is_terminal}
    assert terminal == {JobState.DONE, JobState.FAILED, JobState.CANCELLED}
    assert JobState.QUEUED < JobState.RUNNING < min(terminal)
