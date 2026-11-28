import hashlib
import hmac
import secrets


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographically random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str, pepper: str = "") -> str:
    """Return a deterministic SHA-256 hex digest of raw_token with optional server pepper."""
    digest = hashlib.sha256()
    if pepper:
        digest.update(pepper.encode("utf-8"))
    digest.update(raw_token.encode("utf-8"))
    return digest.hexdigest()


def verify_token_hash(expected_hash: str, raw_token: str, pepper: str = "") -> bool:
    """Compare token hashes using constant-time hmac.compare_digest."""
    actual = hash_token(raw_token, pepper=pepper)
    return hmac.compare_digest(expected_hash, actual)
