"""Platform-admin roles and the permissions each one grants.

Enforced on the server for every admin endpoint (see app/api/admin_deps.py). Add a role or
permission here only together with the endpoints that check it and tests for them.
"""

ROLES = ("super_admin", "support", "content", "operations")

PERMISSIONS = (
    "metrics:read",
    "users:read",
    "invitations:read",
    "operations:read",
    "access:read",
    "access:manage",
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "super_admin": frozenset(PERMISSIONS),
    # Account and invitation assistance (organizer contact details, no guest data).
    "support": frozenset({"metrics:read", "users:read", "invitations:read"}),
    # Template and product insight. Template changes are not implemented yet.
    "content": frozenset({"metrics:read"}),
    # Platform health.
    "operations": frozenset({"metrics:read", "operations:read"}),
}


def permissions_for(roles: list[str] | set[str] | tuple[str, ...]) -> frozenset[str]:
    out: set[str] = set()
    for role in roles:
        out |= ROLE_PERMISSIONS.get(role, frozenset())
    return frozenset(out)
