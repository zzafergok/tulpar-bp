import hashlib
import json
from typing import cast

import structlog
from asgi_correlation_id import correlation_id
from redis.asyncio import Redis
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = structlog.get_logger(__name__)


class IdempotencyMiddleware:
    """Pure ASGI middleware caching POST responses in Redis when Idempotency-Key is sent."""

    def __init__(self, app: ASGIApp, ttl_seconds: int = 86_400) -> None:
        self.app = app
        self.ttl_seconds = ttl_seconds

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") != "POST":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        idem_key = headers.get("idempotency-key")
        if not idem_key:
            await self.app(scope, receive, send)
            return

        fastapi_app = scope.get("app")
        redis = cast(Redis | None, getattr(getattr(fastapi_app, "state", None), "redis", None))
        if redis is None:
            await self.app(scope, receive, send)
            return

        body_chunks: list[bytes] = []
        more_body = True
        while more_body:
            event = await receive()
            if event["type"] == "http.request":
                body_chunks.append(event.get("body", b""))
                more_body = bool(event.get("more_body", False))
            elif event["type"] == "http.disconnect":
                return

        raw_body = b"".join(body_chunks)
        req_hash = hashlib.sha256(f"{scope.get('path')}:".encode() + raw_body).hexdigest()
        cache_key = f"idem:{idem_key}"

        try:
            cached_raw = await redis.get(cache_key)
        except Exception:
            cached_raw = None

        if cached_raw is not None:
            cached = json.loads(cached_raw)
            if cached["request_hash"] != req_hash:
                await _send_json(
                    send,
                    409,
                    json.dumps(
                        {
                            "success": False,
                            "error": {
                                "code": "IDEMPOTENCY_CONFLICT",
                                "message": "Idempotency-Key reused with different request payload",
                                "details": None,
                            },
                            "requestId": correlation_id.get(),
                        }
                    ).encode("utf-8"),
                )
                return

            await _send_json(
                send,
                int(cached["status_code"]),
                str(cached["body"]).encode("utf-8"),
                extra_headers=[(b"idempotency-replayed", b"true")],
            )
            return

        body_sent = False

        async def replay_receive() -> Message:
            nonlocal body_sent
            if not body_sent:
                body_sent = True
                return {"type": "http.request", "body": raw_body, "more_body": False}
            return {"type": "http.disconnect"}

        captured_status = 500
        resp_chunks: list[bytes] = []

        async def capture_send(message: Message) -> None:
            nonlocal captured_status
            if message["type"] == "http.response.start":
                captured_status = int(message["status"])
            elif message["type"] == "http.response.body":
                resp_chunks.append(message.get("body", b""))
            await send(message)

        await self.app(scope, replay_receive, capture_send)

        if 200 <= captured_status < 500:
            payload = json.dumps(
                {
                    "request_hash": req_hash,
                    "status_code": captured_status,
                    "body": b"".join(resp_chunks).decode("utf-8", errors="replace"),
                }
            )
            try:
                await redis.set(cache_key, payload, ex=self.ttl_seconds, nx=True)
            except Exception as exc:
                logger.warning("idempotency_cache_write_failed", key=cache_key, error=str(exc))


async def _send_json(
    send: Send,
    status_code: int,
    body: bytes,
    extra_headers: list[tuple[bytes, bytes]] | None = None,
) -> None:
    msg: Message = {
        "type": "http.response.start",
        "status": status_code,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
            *(extra_headers or []),
        ],
    }
    headers = MutableHeaders(scope=msg)
    _ = headers
    await send(msg)
    await send({"type": "http.response.body", "body": body, "more_body": False})
