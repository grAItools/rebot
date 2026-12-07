"""Data contracts shared by the frontend, the executors and the worker.

``Job`` and ``Result`` cross process boundaries as JSON and are versioned. The
other types stay inside one process. See sections 4.6-4.9 of ``docs/design.md``.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum, StrEnum
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator


class Tier(StrEnum):
    """Where a command runs. The frontend routes on this and nothing else."""

    INLINE = "inline"
    HEAVY = "heavy"
    WORKFLOW = "workflow"
    """One of the repository's own workflows, started by ``run``."""


class Kind(StrEnum):
    """What a heavy command needs; decides its execution policy."""

    TOOL = "tool"
    AGENT = "agent"


class JobState(IntEnum):
    """Lifecycle state of a job, ordered so that states only ever increase.

    The three terminal states share no ordering among themselves that matters:
    once a job is terminal it never changes again.
    """

    QUEUED = 0
    RUNNING = 1
    DONE = 2
    FAILED = 3
    CANCELLED = 4

    @property
    def is_terminal(self) -> bool:
        """Whether the job has finished, successfully or not."""
        return self >= JobState.DONE


class Job(BaseModel):
    """Everything a worker needs to run one command. Carries no secrets."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1, 2] = 1
    """``2`` adds ``pr_title`` and ``pr_body``; the frontend emits it only when
    a job carries them."""
    id: str
    command: str
    args: dict[str, Any]
    repo: str
    """``owner/name``."""
    installation_id: int
    issue_number: int
    is_pull_request: bool
    head_sha: str | None
    """PR head when the frontend processed the comment; ``None`` on an issue."""
    base_sha: str | None
    config_sha: str
    """Default-branch commit that ``.github/rebot.yml`` was read at."""
    requester: str
    trigger_comment_id: int
    status_comment_id: int
    created_at: datetime
    pr_title: str | None = None
    """Title of the pull request, for agent commands. Untrusted: its author wrote it."""
    pr_body: str | None = None
    """Description of the pull request, shortened by the frontend. Untrusted."""

    @model_validator(mode="after")
    def _fields_match_version(self) -> Self:
        if self.schema_version == 1 and (self.pr_title is not None or self.pr_body is not None):
            raise ValueError("pr_title and pr_body need schema_version 2")
        return self


class Result(BaseModel):
    """What a worker produced. Untrusted by whoever receives it.

    It deliberately carries only the job id: the receiver must take the target
    comment from its own records, never from a result.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    job_id: str
    status: Literal["success", "failure", "error"]
    """``failure`` is a handled negative outcome (lint found problems);
    ``error`` means the job could not be carried out."""
    summary_md: str
    details_md: str | None = None


@dataclass(frozen=True)
class JobHandle:
    """An executor's reference to a submitted job."""

    executor: str
    external_id: str | None = None
    """Executor-specific id, for example a workflow run id."""
    url: str | None = None


@dataclass(frozen=True)
class JobRef:
    """Where a job's status lives on GitHub."""

    repo: str
    issue_number: int
    status_comment_id: int
    job_id: str


@dataclass(frozen=True)
class JobOutcome:
    """A state change an executor reports for a job."""

    state: JobState
    result: Result | None = None
    handle: JobHandle | None = None


@dataclass(frozen=True)
class OpenJob:
    """A job whose status comment is not terminal, as found by recovery."""

    ref: JobRef
    state: JobState
    handle: JobHandle
    attempt: int
    updated_at: datetime
