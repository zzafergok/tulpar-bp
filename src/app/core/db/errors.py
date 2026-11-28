from sqlalchemy.exc import IntegrityError

_PG_UNIQUE_VIOLATION = "23505"
_PG_FK_VIOLATION = "23503"


def _sqlstate(exc: IntegrityError) -> str | None:
    orig = exc.orig
    return getattr(orig, "sqlstate", None)


def _constraint_name(exc: IntegrityError) -> str | None:
    orig = exc.orig
    return getattr(orig, "constraint_name", None)


def is_unique_violation(exc: IntegrityError, constraint: str | None = None) -> bool:
    """Return True if exc is PostgreSQL unique constraint violation (23505)."""
    if _sqlstate(exc) != _PG_UNIQUE_VIOLATION:
        return False
    if constraint is not None:
        return _constraint_name(exc) == constraint
    return True


def is_foreign_key_violation(exc: IntegrityError, constraint: str | None = None) -> bool:
    """Return True if exc is PostgreSQL foreign key violation (23503)."""
    if _sqlstate(exc) != _PG_FK_VIOLATION:
        return False
    if constraint is not None:
        return _constraint_name(exc) == constraint
    return True
