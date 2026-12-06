import pytest

from rebot.roles import Role, role_from_api


@pytest.mark.parametrize(
    ("role_name", "permission", "expected"),
    [
        ("admin", "admin", Role.ADMIN),
        ("maintain", "write", Role.MAINTAIN),
        ("write", "write", Role.WRITE),
        ("triage", "read", Role.TRIAGE),
        ("read", "read", Role.READ),
        ("Maintain", "write", Role.MAINTAIN),
    ],
)
def test_built_in_role_name_wins_over_legacy_permission(role_name, permission, expected):
    assert role_from_api(role_name, permission) is expected


def test_custom_role_falls_back_to_legacy_permission():
    # A custom role's base cannot be resolved; the legacy field never overstates it.
    assert role_from_api("release-manager", "write") is Role.WRITE
    assert role_from_api("docs-helper", "read") is Role.READ


@pytest.mark.parametrize(
    ("role_name", "permission"), [(None, None), ("custom", None), (None, "bogus"), ("", "none")]
)
def test_unrecognised_response_is_no_access(role_name, permission):
    assert role_from_api(role_name, permission) is Role.NONE


def test_roles_are_ordered_by_privilege():
    assert Role.NONE < Role.READ < Role.TRIAGE < Role.WRITE < Role.MAINTAIN < Role.ADMIN
