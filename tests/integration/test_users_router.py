import uuid

import pytest
from httpx import AsyncClient

from app.core.config import Settings
from app.core.security.jwt import TokenManager
from app.core.security.password import PasswordHasher
from app.core.security.rbac import Role
from app.modules.users.models import User
from app.modules.users.repository import UserRepository


@pytest.mark.integration
@pytest.mark.anyio
async def test_users_router_rbac_pagination_and_validation(
    client: AsyncClient,
    test_settings: Settings,
    db_session: object,
) -> None:
    _ = db_session
    # 1. Health endpoints
    live = await client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = await client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"

    # 2. Unauthenticated /users/me returns 401 envelope with requestId
    unauth = await client.get("/api/v1/users/me")
    assert unauth.status_code == 401
    assert unauth.json()["success"] is False
    assert unauth.json()["error"]["code"] == "UNAUTHORIZED"

    # 3. Register normal user and mint admin token
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": f"u-{uuid.uuid7()}@tulpar.dev",
            "password": "Password123!",
            "display_name": "Regular User",
        },
    )
    assert reg.status_code == 201
    user_token = reg.json()["data"]["access_token"]
    user_id = reg.json()["data"]["user"]["id"]

    # 4. Self /me + PATCH /me
    me = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {user_token}"})
    assert me.status_code == 200

    # Validation extra="forbid" returns 422 envelope
    bad = await client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"display_name": "Renamed", "role": "admin"},
    )
    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "VALIDATION_ERROR"

    upd = await client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {user_token}"},
        json={"display_name": "Renamed User"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["display_name"] == "Renamed User"

    # 5. Non-admin forbidden from listing or deleting users
    forbidden = await client.get("/api/v1/users", headers={"Authorization": f"Bearer {user_token}"})
    assert forbidden.status_code == 403

    # 6. Admin token exercises list, create, get, soft delete
    tm = TokenManager(test_settings.jwt)
    admin_token = tm.sign_access_token(uuid.uuid7(), uuid.uuid7(), Role.ADMIN)

    created = await client.post(
        "/api/v1/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "email": f"admin-created-{uuid.uuid7()}@tulpar.dev",
            "password": "Password123!",
            "display_name": "Created User",
            "role": "user",
        },
    )
    assert created.status_code == 201
    created_id = created.json()["data"]["id"]

    listed = await client.get(
        "/api/v1/users?limit=1",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert listed.status_code == 200
    assert len(listed.json()["data"]) == 1
    assert listed.json()["meta"]["has_more"] is True

    fetched = await client.get(
        f"/api/v1/users/{user_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert fetched.status_code == 200

    deleted = await client.delete(
        f"/api/v1/users/{created_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert deleted.status_code == 200

    missing = await client.get(
        f"/api/v1/users/{created_id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert missing.status_code == 404

    _ = (User, UserRepository, PasswordHasher)
