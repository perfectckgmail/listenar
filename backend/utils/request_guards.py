"""Guards against a browser reaching this backend from a page it should not.

Two shapes of attack are covered, and neither needs the attacker to be on the
machine:

- **DNS rebinding.** A page served from ``http://evil.example:17493`` flips the
  domain to ``127.0.0.1``; from then on the browser treats the local backend as
  same-origin, so no CORS check and no private-network preflight applies. The
  request always arrives over loopback while claiming another ``Host``.
- **Cross-origin writes.** A page anywhere can send a ``POST`` with no body, or
  a ``multipart`` upload, without a preflight. CORS only decides whether the
  page may *read* the answer, so the request still runs.

Both guards leave non-browser callers alone: ``curl``, the MCP shim and the
Tauri native side send no ``Origin``, and a request that really arrives from
the network keeps whatever ``Host`` the client uses, because remote mode is
opt-in and documented as unauthenticated.
"""

from starlette.datastructures import Headers
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

# The names a loopback client may use. ``tauri.localhost`` is the desktop
# webview on Windows and Linux; macOS uses the ``tauri://`` scheme instead,
# which never reaches this check because it has no Host header of its own.
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "tauri.localhost"})

# Methods that change something, and therefore have to come from a known page.
STATE_CHANGING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _is_loopback(address: str) -> bool:
    return address == "::1" or address.startswith("127.")


def _host_of(headers: Headers) -> str | None:
    raw = headers.get("host")
    if not raw:
        return None
    if raw.startswith("["):
        end = raw.find("]")
        return raw[1:end] if end != -1 else None
    return raw.split(":", 1)[0]


class LoopbackHostMiddleware:
    """Reject a request that arrives over loopback but claims a foreign Host."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        if not client or not _is_loopback(client[0]):
            await self.app(scope, receive, send)
            return

        host = _host_of(Headers(scope=scope))
        if host is not None and host.lower() not in LOOPBACK_HOSTS:
            await PlainTextResponse("Invalid host header", status_code=400)(scope, receive, send)
            return

        await self.app(scope, receive, send)


class OriginGuardMiddleware:
    """Reject a state-changing request that names an origin we do not serve."""

    def __init__(self, app: ASGIApp, allowed_origins: set[str]) -> None:
        self.app = app
        self.allowed_origins = {origin.rstrip("/").lower() for origin in allowed_origins}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope.get("method") not in STATE_CHANGING_METHODS:
            await self.app(scope, receive, send)
            return

        origin = Headers(scope=scope).get("origin")
        if origin and origin.rstrip("/").lower() not in self.allowed_origins:
            await PlainTextResponse("Origin not allowed", status_code=403)(scope, receive, send)
            return

        await self.app(scope, receive, send)
