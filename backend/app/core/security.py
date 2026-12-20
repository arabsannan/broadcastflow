"""
Local network protections (roadmap A6).

BroadcastFlow has no authentication: it is a single-user tool meant to be
reached only from the same machine. This middleware enforces that, and
stops other websites open in the user's browser from driving the API:

1. Loopback only: a connection that arrived on a non-loopback interface
   (e.g. the server was started with `--host 0.0.0.0`) is refused unless
   `ALLOW_REMOTE=true`. This uses the socket's own local address, never a
   forwarded header, so it can't be spoofed by the client.
2. Host allow-list: the `Host` header must be in `ALLOWED_HOSTS`. This
   blocks DNS-rebinding attacks, where a malicious domain resolves to
   127.0.0.1. `GET /api/health` is exempt, so container and hosting health
   checks work whatever Host they send; it only ever says {"status": "ok"}.
3. CSRF mitigation (not authentication): every state-changing request must
   carry the `X-BroadcastFlow-Client` header. Browsers only let another
   site add a custom header after a CORS preflight, which CORS refuses for
   any origin except `FRONTEND_ORIGIN`. If an `Origin` header is present it
   must also be `FRONTEND_ORIGIN`.

Rejections use the app's `{detail, code}` error shape.
"""

import ipaddress

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings

CLIENT_HEADER = "X-BroadcastFlow-Client"
HEALTH_PATH = "/api/health"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def is_loopback(host: str | None) -> bool:
    """True for loopback addresses (127.0.0.0/8, ::1) and the name `localhost`."""
    if host is None:
        return False
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def host_without_port(host_header: str) -> str:
    """`localhost:8000` → `localhost`; `[::1]:8000` → `::1`."""
    if host_header.startswith("["):
        return host_header[1:].split("]", 1)[0]
    return host_header.rsplit(":", 1)[0] if host_header.count(":") == 1 else host_header


def is_allowed_host(host_header: str | None, allowed_hosts: list[str]) -> bool:
    if not host_header:
        return False
    return host_without_port(host_header).lower() in {h.lower() for h in allowed_hosts}


def is_connection_allowed(server: tuple[str, int] | None, allow_remote: bool) -> bool:
    """A Unix socket (`server is None`) is local by definition."""
    if allow_remote or server is None:
        return True
    return is_loopback(server[0])


class LocalAccessMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        rejection = _check_request(scope)
        if rejection is None:
            await self.app(scope, receive, send)
            return
        status_code, code, detail = rejection
        response = JSONResponse({"detail": detail, "code": code}, status_code=status_code)
        await response(scope, receive, send)


def _check_request(scope: Scope) -> tuple[int, str, str] | None:
    """Return (status, code, detail) for a rejected request, or None to allow it."""
    if not is_connection_allowed(scope.get("server"), settings.allow_remote):
        return (
            403,
            "remote_access_disabled",
            "BroadcastFlow only accepts connections from this computer.",
        )

    headers = Headers(scope=scope)
    is_health_check = scope["method"] in ("GET", "HEAD") and scope["path"] == HEALTH_PATH
    if not is_health_check and not is_allowed_host(headers.get("host"), settings.allowed_hosts):
        return 400, "invalid_host", "Invalid Host header."

    if scope["method"] in SAFE_METHODS:
        return None
    if not headers.get(CLIENT_HEADER):
        return 403, "missing_client_header", "Requests must come from the BroadcastFlow app."
    origin = headers.get("origin")
    if origin is not None and origin != settings.frontend_origin:
        return 403, "origin_not_allowed", "Requests must come from the BroadcastFlow app."
    return None
