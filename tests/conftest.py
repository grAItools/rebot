"""Shared test fixtures."""

from datetime import UTC, datetime

import pytest

from rebot.models import Job


@pytest.fixture
def job() -> Job:
    return Job(
        id="01JOB",
        command="review",
        args={"depth": "deep"},
        repo="octo/repo",
        installation_id=1,
        issue_number=7,
        is_pull_request=True,
        head_sha="a" * 40,
        base_sha="b" * 40,
        config_sha="c" * 40,
        requester="alice",
        trigger_comment_id=100,
        status_comment_id=101,
        created_at=datetime(2026, 12, 6, tzinfo=UTC),
    )
