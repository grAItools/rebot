"""The workflow files must render the execution policy and match the executor."""

import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from rebot.commands import REGISTRY
from rebot.executors.actions import ARTIFACT_NAME, RESULT_MEMBER, STUB_WORKFLOW_PATH
from rebot.models import Kind
from rebot.policy import TokenScope, policy_for
from rebot.worker.cli import KEY_VARIABLE, TOKEN_VARIABLE

ROOT = Path(__file__).parent.parent
READ_ONLY = {"contents": "read", "pull-requests": "read", "issues": "read"}


def load(path: str) -> dict[Any, Any]:
    data: dict[Any, Any] = yaml.safe_load((ROOT / path).read_text(encoding="utf-8"))
    return data


@pytest.fixture(scope="module")
def worker() -> dict[Any, Any]:
    return load(".github/workflows/worker.yml")


@pytest.fixture(scope="module")
def stub() -> dict[Any, Any]:
    return load("deploy/stub/rebot.yml")


def worker_step(job: dict[str, Any]) -> dict[str, Any]:
    steps: list[dict[str, Any]] = job["steps"]
    (step,) = [step for step in steps if "rebot.worker" in step.get("run", "")]
    return step


def commands_of(job: dict[str, Any]) -> set[str]:
    condition: str = job["if"]
    listed = condition.split("fromJSON('")[1].split("')", maxsplit=1)[0]
    names: list[str] = yaml.safe_load(listed)
    return set(names)


@pytest.mark.parametrize("kind", list(Kind))
def test_each_job_runs_exactly_the_commands_of_its_kind(worker, kind):
    job = worker["jobs"][kind.value]
    assert commands_of(job) == {name for name, spec in REGISTRY.items() if spec.kind is kind}
    assert f"--kind {kind.value} " in worker_step(job)["run"]


@pytest.mark.parametrize("kind", list(Kind))
def test_each_job_gets_what_the_policy_grants_and_nothing_else(worker, kind):
    policy = policy_for(kind)
    job = worker["jobs"][kind.value]
    assert policy.github_token is TokenScope.READ_ONLY
    assert job["permissions"] == READ_ONLY
    assert not policy.cache_write
    assert job["cache-mode"] == "none"
    text = yaml.safe_dump(job)
    assert ("secrets." in text) == policy.receives_model_key
    env = worker_step(job)["env"]
    assert env[TOKEN_VARIABLE] == "${{ github.token }}"
    assert (KEY_VARIABLE in env) == policy.receives_model_key
    for step in job["steps"]:
        if step is not worker_step(job):
            assert "secrets." not in yaml.safe_dump(step)
            assert TOKEN_VARIABLE not in step.get("env", {})


def test_the_workflow_grants_nothing_by_default_and_never_writes_the_cache(worker):
    assert worker["permissions"] == {}
    assert worker["cache-mode"] == "none"
    assert "id-token" not in yaml.safe_dump(worker)
    assert set(worker["jobs"]) == {kind.value for kind in Kind}


def test_envelope_values_reach_steps_through_the_environment_only(worker):
    for job in worker["jobs"].values():
        for step in job["steps"]:
            assert "${{" not in step.get("run", "")
            assert "timeout-minutes" in job
            assert job["concurrency"]["cancel-in-progress"] is True


def test_the_two_jobs_of_a_run_never_share_a_concurrency_group(worker):
    for kind in Kind:
        group = worker["jobs"][kind.value]["concurrency"]["group"]
        assert group.count("rebot-") == group.count(f"rebot-{kind.value}-") >= 1


def test_actions_are_pinned_to_commits_and_checkouts_keep_no_credentials(worker):
    for job in worker["jobs"].values():
        for step in job["steps"]:
            if "uses" not in step:
                continue
            _, _, ref = step["uses"].partition("@")
            assert len(ref) == 40
            assert int(ref, 16) >= 0
            if step["uses"].startswith("actions/checkout@"):
                assert step["with"]["persist-credentials"] is False


def test_the_result_is_uploaded_under_the_name_the_executor_downloads(worker):
    for job in worker["jobs"].values():
        (upload,) = [s for s in job["steps"] if "upload-artifact" in s.get("uses", "")]
        assert upload["with"]["name"] == ARTIFACT_NAME
        assert upload["with"]["path"].endswith(f"/{RESULT_MEMBER}")
        assert upload["with"]["retention-days"] == 1
        assert f'"$RUNNER_TEMP/{RESULT_MEMBER}"' in worker_step(job)["run"]


def test_the_stub_matches_what_the_executor_dispatches_and_accepts(stub, worker):
    assert STUB_WORKFLOW_PATH == ".github/workflows/rebot.yml"
    assert stub["run-name"] == "rebot ${{ inputs.tag }}"
    # PyYAML reads the key `on` as the boolean true.
    assert set(stub[True]["workflow_dispatch"]["inputs"]) == {"job", "tag"}
    assert stub["permissions"] == READ_ONLY
    (job,) = stub["jobs"].values()
    assert job["uses"].endswith("/.github/workflows/worker.yml@v1")
    assert set(job["with"]) == set(worker[True]["workflow_call"]["inputs"])
    assert set(job["secrets"]) == set(worker[True]["workflow_call"]["secrets"])


def test_the_dependency_lock_matches_the_project_lock(tmp_path):
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is not installed")
    fresh = tmp_path / "requirements.txt"
    command = [uv, "export", "--locked", "--no-dev", "--no-emit-project", "--quiet"]
    subprocess.run(  # noqa: S603 - fixed arguments
        [*command, "--format", "requirements-txt", "--output-file", str(fresh)],
        cwd=ROOT,
        check=True,
    )

    def pins(path: Path) -> list[str]:
        lines = path.read_text(encoding="utf-8").splitlines()
        return [line for line in lines if not line.startswith("#")]

    assert pins(ROOT / "deploy" / "worker-requirements.txt") == pins(fresh)
