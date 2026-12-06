"""Repository roles and how they are derived from GitHub's permission API.

See section 4.3 of ``docs/design.md``.
"""

from enum import IntEnum


class Role(IntEnum):
    """A user's role on a repository, ordered from least to most privileged."""

    NONE = 0
    READ = 1
    TRIAGE = 2
    WRITE = 3
    MAINTAIN = 4
    ADMIN = 5


# Lowest role that may make the bot post any comment at all (the "reply floor").
REPLY_FLOOR = Role.TRIAGE

# Lowest minimum role a repository may configure for a heavy command.
HEAVY_COMMAND_FLOOR = Role.TRIAGE

_BUILT_IN_ROLES = {role.name.lower(): role for role in Role}
# The legacy ``permission`` field only ever holds these four values.
_LEGACY_PERMISSIONS = {
    "none": Role.NONE,
    "read": Role.READ,
    "write": Role.WRITE,
    "admin": Role.ADMIN,
}


def role_from_api(role_name: str | None, permission: str | None) -> Role:
    """Compute a role from a collaborator-permission API response.

    Args:
        role_name: The response's ``role_name``. It is a built-in role name, or
            the name of a custom organisation role.
        permission: The response's legacy ``permission`` field, which folds
            ``maintain`` into ``write`` and ``triage`` into ``read``.

    Returns:
        The built-in role when ``role_name`` names one. Otherwise the role for
        the legacy ``permission`` value, which is never higher than the custom
        role's real base. ``Role.NONE`` when neither field is recognised.
    """
    if role_name is not None and role_name.lower() in _BUILT_IN_ROLES:
        return _BUILT_IN_ROLES[role_name.lower()]
    if permission is not None:
        return _LEGACY_PERMISSIONS.get(permission.lower(), Role.NONE)
    return Role.NONE
