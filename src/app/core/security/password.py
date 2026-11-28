import anyio
from pwdlib import PasswordHash


class PasswordHasher:
    """Async Argon2 password hasher delegating CPU-bound work to worker threads."""

    def __init__(self) -> None:
        self._ph = PasswordHash.recommended()
        self._dummy_hash: str = self._ph.hash("tulpar-dummy-timing-equalizer-secret")

    async def hash(self, password: str) -> str:
        """Hash password with Argon2id off the asyncio event loop."""
        return await anyio.to_thread.run_sync(self._ph.hash, password)

    async def verify_and_update(self, password: str, hashed: str) -> tuple[bool, str | None]:
        """Verify password and return an upgraded hash when cost parameters changed."""
        return await anyio.to_thread.run_sync(self._ph.verify_and_update, password, hashed)

    async def dummy_verify(self, password: str) -> None:
        """Run a constant-work Argon2id verification to mitigate user-enumeration timing leaks."""
        await anyio.to_thread.run_sync(self._ph.verify, password, self._dummy_hash)
