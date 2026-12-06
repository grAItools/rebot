import pytest

from rebot.models import Kind
from rebot.policy import ExecutionPolicy, Network, TokenScope, policy_for


@pytest.mark.parametrize("kind", list(Kind))
def test_no_kind_combines_the_model_key_with_repository_code(kind):
    policy = policy_for(kind)
    assert not (policy.receives_model_key and policy.runs_repo_code)
    assert policy.github_token is TokenScope.READ_ONLY
    assert not policy.cache_write


def test_tool_runs_code_without_the_key_and_agent_the_reverse():
    assert policy_for(Kind.TOOL).runs_repo_code
    assert not policy_for(Kind.TOOL).receives_model_key
    assert policy_for(Kind.AGENT).receives_model_key
    assert not policy_for(Kind.AGENT).runs_repo_code


def test_a_policy_with_both_capabilities_cannot_be_built():
    with pytest.raises(ValueError, match="model key"):
        ExecutionPolicy(
            receives_model_key=True,
            runs_repo_code=True,
            github_token=TokenScope.NONE,
            network=Network.OPEN,
            cache_write=False,
        )
