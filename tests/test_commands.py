import pytest

from rebot.commands import REGISTRY, CommandSpec, Registry, UsageError
from rebot.commands.builtin import MAX_ASK_PROMPT_BYTES
from rebot.models import Kind, Tier
from rebot.roles import HEAVY_COMMAND_FLOOR, REPLY_FLOOR, Role


def test_registry_holds_the_designed_commands():
    names = ["help", "status", "cancel", "lint", "docs", "risk", "review", "ask", "run"]
    assert list(REGISTRY) == names


def test_every_default_role_respects_its_floor():
    for spec in REGISTRY.values():
        floor = REPLY_FLOOR if spec.tier is Tier.INLINE else HEAVY_COMMAND_FLOOR
        assert spec.min_role >= floor, spec.name


def test_tool_commands_run_code_and_agent_commands_call_a_model():
    kinds = {spec.name: spec.kind for spec in REGISTRY.values() if spec.tier is Tier.HEAVY}
    assert kinds == {
        "lint": Kind.TOOL,
        "docs": Kind.TOOL,
        "risk": Kind.AGENT,
        "review": Kind.AGENT,
        "ask": Kind.AGENT,
    }


@pytest.mark.parametrize("name", ["help", "status", "lint", "docs", "risk"])
def test_commands_without_arguments_reject_any(name):
    assert REGISTRY[name].parse_args("") == {}
    with pytest.raises(UsageError):
        REGISTRY[name].parse_args("extra")


def test_review_defaults_to_shallow_and_rejects_other_depths():
    review = REGISTRY["review"]
    assert review.parse_args("") == {"depth": "shallow"}
    assert review.parse_args("DEEP") == {"depth": "deep"}
    assert review.describe({"depth": "deep"}) == "deep review"
    with pytest.raises(UsageError):
        review.parse_args("medium")


def test_ask_needs_a_prompt_within_the_size_cap():
    ask = REGISTRY["ask"]
    assert ask.parse_args("why?") == {"prompt": "why?"}
    with pytest.raises(UsageError):
        ask.parse_args("")
    assert ask.parse_args("x" * MAX_ASK_PROMPT_BYTES)
    with pytest.raises(UsageError, match="too long"):
        ask.parse_args("x" * (MAX_ASK_PROMPT_BYTES + 1))
    # The cap is in bytes, so multi-byte text hits it sooner.
    with pytest.raises(UsageError, match="too long"):
        ask.parse_args("é" * (MAX_ASK_PROMPT_BYTES // 2 + 1))


def test_ask_acknowledgement_shortens_long_prompts():
    describe = REGISTRY["ask"].describe
    assert describe({"prompt": "why?"}) == "ask the agent: why?"
    assert describe({"prompt": "x" * 500}).endswith("x…")
    assert len(describe({"prompt": "x" * 500})) < 250


def test_cancel_takes_an_optional_job_id():
    cancel = REGISTRY["cancel"]
    assert cancel.parse_args("") == {"job_id": None}
    assert cancel.parse_args("01ABC") == {"job_id": "01ABC"}
    assert "01ABC" in cancel.describe({"job_id": "01ABC"})
    assert "latest" in cancel.describe({"job_id": None})
    with pytest.raises(UsageError):
        cancel.parse_args("a b")


def _spec(name: str, tier: Tier, kind: Kind | None) -> CommandSpec:
    return CommandSpec(
        name=name,
        summary="",
        tier=tier,
        kind=kind,
        min_role=Role.WRITE,
        pr_only=False,
        parse_args=lambda _: {},
        describe=lambda _: name,
    )


def test_kind_is_required_exactly_for_heavy_commands():
    with pytest.raises(ValueError, match="kind"):
        _spec("x", Tier.HEAVY, None)
    with pytest.raises(ValueError, match="kind"):
        _spec("x", Tier.INLINE, Kind.TOOL)


def test_registry_rejects_duplicate_names():
    spec = _spec("x", Tier.INLINE, None)
    assert len(Registry([spec])) == 1
    with pytest.raises(ValueError, match="duplicate"):
        Registry([spec, spec])
