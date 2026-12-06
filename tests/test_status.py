import itertools

import pytest

from rebot.frontend.status import MARKER_PREFIX, Marker, MarkerError, parse_marker
from rebot.models import JobHandle, JobState

QUEUED = Marker(job_id="01JOB", trigger_comment_id=100, state=JobState.QUEUED, executor="actions")


def test_marker_round_trips_inside_a_comment_body():
    marker = Marker("01JOB", 100, JobState.RUNNING, "actions", run_id="555", attempt=2)
    body = f"**rebot** · deep review\n\n{marker.render()}\n"
    assert marker.render().startswith(MARKER_PREFIX)
    assert parse_marker(body) == marker
    assert parse_marker(QUEUED.render()) == QUEUED


@pytest.mark.parametrize(
    "body",
    [
        "no marker here",
        "<!-- rebot:v1 job=1 trigger=x state=queued exec=a run=- attempt=1 -->",
        "<!-- rebot:v1 job=1 trigger=1 state=flying exec=a run=- attempt=1 -->",
        "<!-- rebot:v1 job=1 trigger=1 state=queued -->",
        "<!-- rebot:v2 job=1 trigger=1 state=queued exec=a run=- attempt=1 -->",
    ],
)
def test_missing_or_malformed_markers_are_rejected(body):
    with pytest.raises(MarkerError):
        parse_marker(body)


def test_state_advances_and_records_the_run():
    running = QUEUED.advance(JobState.RUNNING, JobHandle("actions", "555"))
    assert (running.state, running.run_id) == (JobState.RUNNING, "555")
    assert running.advance(JobState.DONE).state is JobState.DONE


def test_late_updates_never_move_a_job_backwards():
    done = QUEUED.advance(JobState.DONE)
    for late in (JobState.QUEUED, JobState.RUNNING, JobState.FAILED, JobState.CANCELLED):
        assert done.advance(late).state is JobState.DONE
    assert QUEUED.advance(JobState.RUNNING).advance(JobState.QUEUED).state is JobState.RUNNING


def test_a_late_update_can_still_contribute_the_run_id():
    done = QUEUED.advance(JobState.DONE)
    assert done.advance(JobState.QUEUED, JobHandle("actions", "555")).run_id == "555"
    # ...but a known run id is never replaced.
    assert (
        done.advance(JobState.RUNNING, JobHandle("actions", "555"))
        .advance(JobState.RUNNING, JobHandle("actions", "999"))
        .run_id
        == "555"
    )


def test_final_state_does_not_depend_on_delivery_order():
    updates = [JobState.QUEUED, JobState.RUNNING, JobState.DONE]
    for order in itertools.permutations(updates):
        marker = QUEUED
        for state in order:
            marker = marker.advance(state)
        assert marker.state is JobState.DONE, order
