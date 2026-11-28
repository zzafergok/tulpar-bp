import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.errors import ForbiddenError
from app.core.http import Envelope, OkFlag, PageMeta, encode_cursor
from app.core.security.deps import CurrentClaims, require_permission
from app.core.security.rbac import Permission, Role
from app.modules.users.dependencies import UserServiceDep
from app.modules.users.schemas import UserCreate, UserListParams, UserRead, UserUpdate

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=Envelope[UserRead])
async def get_me(claims: CurrentClaims, service: UserServiceDep) -> Envelope[UserRead]:
    """Return the authenticated caller's profile."""
    user = await service.get(claims.user_id)
    return Envelope(data=UserRead.model_validate(user))


@router.patch("/me", response_model=Envelope[UserRead])
async def update_me(
    body: UserUpdate,
    claims: CurrentClaims,
    service: UserServiceDep,
) -> Envelope[UserRead]:
    """Update authenticated caller's display name."""
    user = await service.update_profile(claims.user_id, body)
    return Envelope(data=UserRead.model_validate(user))


@router.get(
    "",
    response_model=Envelope[list[UserRead]],
    dependencies=[Depends(require_permission(Permission.USERS_LIST))],
)
async def list_users(
    params: Annotated[UserListParams, Query()],
    service: UserServiceDep,
) -> Envelope[list[UserRead]]:
    """List users using keyset cursor pagination (admin only)."""
    items, has_more = await service.list(params)
    next_cursor = encode_cursor(items[-1].id) if has_more and items else None
    return Envelope(
        data=[UserRead.model_validate(u) for u in items],
        meta=PageMeta(next_cursor=next_cursor, has_more=has_more),
    )


@router.post(
    "",
    response_model=Envelope[UserRead],
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permission(Permission.USERS_CREATE))],
)
async def create_user(
    body: UserCreate,
    claims: CurrentClaims,
    service: UserServiceDep,
) -> Envelope[UserRead]:
    """Create a user with explicit role assignment (admin only)."""
    user = await service.create(body, actor_id=claims.user_id)
    return Envelope(data=UserRead.model_validate(user))


@router.get("/{user_id}", response_model=Envelope[UserRead])
async def get_user(
    user_id: uuid.UUID,
    claims: CurrentClaims,
    service: UserServiceDep,
) -> Envelope[UserRead]:
    """Fetch user profile by ID (self or admin)."""
    if claims.role != Role.ADMIN and claims.user_id != user_id:
        raise ForbiddenError("Insufficient permissions", code="FORBIDDEN")
    user = await service.get(user_id)
    return Envelope(data=UserRead.model_validate(user))


@router.delete(
    "/{user_id}",
    response_model=Envelope[OkFlag],
    dependencies=[Depends(require_permission(Permission.USERS_DELETE))],
)
async def delete_user(
    user_id: uuid.UUID,
    claims: CurrentClaims,
    service: UserServiceDep,
) -> Envelope[OkFlag]:
    """Soft-delete user account (admin only)."""
    await service.soft_delete(user_id, actor_id=claims.user_id)
    return Envelope(data=OkFlag())
