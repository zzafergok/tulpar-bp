import uuid
from datetime import timedelta

import pytest
from httpx import AsyncClient

from app.core.config import Settings
from app.core.security.jwt import PURPOSE_RESET_PASSWORD, PURPOSE_VERIFY_EMAIL, TokenManager


@pytest.mark.e2e
@pytest.mark.anyio
async def test_e2e_full_auth_flow_with_idempotency_and_reuse_detection(
    client: AsyncClient,
    test_settings: Settings,
) -> None:
    email = f"e2e-{uuid.uuid7()}@tulpar.dev"
    idem_key = f"reg-{uuid.uuid7()}"
    payload = {"email": email, "password": "Password123!", "display_name": "E2E Tester"}

    # 1. Register with Idempotency-Key
    reg = await client.post(
        "/api/v1/auth/register",
        json=payload,
        headers={"Idempotency-Key": idem_key},
    )
    assert reg.status_code == 201
    data = reg.json()["data"]
    user_id = uuid.UUID(data["user"]["id"])
    refresh_1 = data["refresh_token"]

    # Replay same Idempotency-Key returns cached 201
    replay = await client.post(
        "/api/v1/auth/register",
        json=payload,
        headers={"Idempotency-Key": idem_key},
    )
    assert replay.status_code == 201
    assert replay.headers.get("idempotency-replayed") == "true"

    # Reusing key with different payload returns 409 IDEMPOTENCY_CONFLICT
    conflict = await client.post(
        "/api/v1/auth/register",
        json={**payload, "display_name": "Different"},
        headers={"Idempotency-Key": idem_key},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "IDEMPOTENCY_CONFLICT"

    # 2. Verify email using action token
    tm = TokenManager(test_settings.jwt)
    verify_token = tm.sign_action_token(user_id, PURPOSE_VERIFY_EMAIL, timedelta(hours=1))
    ver = await client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert ver.status_code == 200

    # 3. Login
    login = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    assert login.status_code == 200
    refresh_2 = login.json()["data"]["refresh_token"]

    # 4. Refresh rotation -> new token refresh_3
    rot = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert rot.status_code == 200
    refresh_3 = rot.json()["data"]["refresh_token"]
    assert refresh_3 != refresh_2

    # 5. Reusing old refresh_2 triggers 401 REFRESH_TOKEN_REUSED and revokes family
    reused = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_2})
    assert reused.status_code == 401
    assert reused.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    latest_revoked = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_3})
    assert latest_revoked.status_code == 401
    assert latest_revoked.json()["error"]["code"] == "REFRESH_TOKEN_REUSED"

    # 6. Forgot + Reset password invalidates remaining sessions
    fp = await client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert fp.status_code == 200

    reset_token = tm.sign_action_token(user_id, PURPOSE_RESET_PASSWORD, timedelta(hours=1))
    rp = await client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewPassword456!"},
    )
    assert rp.status_code == 200

    # Old session refresh_1 is now revoked; new login works
    old_refresh = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_1})
    assert old_refresh.status_code == 401

    login_new = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "NewPassword456!"},
    )
    assert login_new.status_code == 200
    access_new = login_new.json()["data"]["access_token"]

    # 7. Logout-all + logout
    loa = await client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {access_new}"},
    )
    assert loa.status_code == 200

    lo = await client.post("/api/v1/auth/logout", json={"refresh_token": refresh_1})
    assert lo.status_code == 200
