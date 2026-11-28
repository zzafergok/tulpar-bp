import uuid
from datetime import timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import SecretStr

from app.core.config import JWTSettings
from app.core.errors import BadRequestError, UnauthorizedError
from app.core.http.pagination import decode_cursor, encode_cursor
from app.core.security.jwt import PURPOSE_RESET_PASSWORD, PURPOSE_VERIFY_EMAIL, TokenManager
from app.core.security.password import PasswordHasher
from app.core.security.tokens import generate_opaque_token, hash_token, verify_token_hash


@given(uid=st.uuids())
def test_cursor_roundtrip(uid: uuid.UUID) -> None:
    encoded = encode_cursor(uid)
    assert decode_cursor(encoded) == uid


@given(bad=st.text(max_size=10))
def test_decode_cursor_rejects_corrupt_values(bad: str) -> None:
    if len(bad) == 22:
        return
    with pytest.raises(BadRequestError):
        decode_cursor(bad)


def test_opaque_token_hash_and_constant_time_verify() -> None:
    raw = generate_opaque_token(32)
    digest = hash_token(raw, pepper="server-pepper")
    assert verify_token_hash(digest, raw, pepper="server-pepper")
    assert not verify_token_hash(digest, raw + "tampered", pepper="server-pepper")


@pytest.mark.anyio
async def test_password_hasher_and_jwt_manager() -> None:
    hasher = PasswordHasher()
    hashed = await hasher.hash("Password123!")
    ok, upgraded = await hasher.verify_and_update("Password123!", hashed)
    assert ok is True
    assert upgraded is None

    bad, _ = await hasher.verify_and_update("WrongPassword!", hashed)
    assert bad is False
    await hasher.dummy_verify("Password123!")

    tm = TokenManager(
        JWTSettings(
            access_secret=SecretStr("access-secret-minimum-32-characters!!"),
            refresh_secret=SecretStr("refresh-secret-minimum-32-characters!"),
            access_ttl_seconds=600,
            refresh_ttl_seconds=3600,
        )
    )
    uid, sid = uuid.uuid7(), uuid.uuid7()
    access = tm.sign_access_token(uid, sid, "admin")
    claims = tm.verify_access_token(access)
    assert claims.user_id == uid
    assert claims.session_id == sid
    assert claims.role == "admin"

    action_tok = tm.sign_action_token(uid, PURPOSE_VERIFY_EMAIL, timedelta(hours=1))
    assert tm.verify_action_token(action_tok, PURPOSE_VERIFY_EMAIL) == uid
    with pytest.raises(UnauthorizedError):
        tm.verify_action_token(action_tok, PURPOSE_RESET_PASSWORD)
