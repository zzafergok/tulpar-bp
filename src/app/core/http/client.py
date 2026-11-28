import httpx


def build_http_client() -> httpx.AsyncClient:
    """Build shared async HTTP client with bounded timeouts and connection limits."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(connect=3.0, read=10.0, write=10.0, pool=5.0),
        limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
        follow_redirects=False,
    )
