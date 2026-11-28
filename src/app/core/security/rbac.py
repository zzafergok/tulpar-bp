from enum import StrEnum


class Role(StrEnum):
    """Canonical authorization roles."""

    USER = "user"
    ADMIN = "admin"


class Permission(StrEnum):
    """Fine-grained RBAC permissions."""

    USERS_READ = "users:read"
    USERS_LIST = "users:list"
    USERS_CREATE = "users:create"
    USERS_DELETE = "users:delete"


ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.USER: frozenset(),
    Role.ADMIN: frozenset(
        {
            Permission.USERS_READ,
            Permission.USERS_LIST,
            Permission.USERS_CREATE,
            Permission.USERS_DELETE,
        }
    ),
}


def has_permission(role: Role, permission: Permission) -> bool:
    """Return True if role holds permission."""
    return permission in ROLE_PERMISSIONS.get(role, frozenset())
