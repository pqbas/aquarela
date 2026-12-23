"""Answer only requests addressed to this machine, against DNS rebinding."""

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from telescope.http_errors import body

ALLOWED = {"localhost", "127.0.0.1", "[::1]"}


def host_name(host: str) -> str:
    """Drop the port from a Host header value and lowercase it."""
    host = host.strip().lower()
    if host.startswith("["):
        return host[: host.find("]") + 1]
    return host.split(":", 1)[0]


class AllowedHosts:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            host = Headers(scope=scope).get("host", "")
            if host_name(host) not in ALLOWED:
                message = "This server only answers requests for localhost."
                response = JSONResponse(body("invalid_host", message), status_code=400)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


CHANGING = {"POST", "PUT", "PATCH", "DELETE"}


class SameOrigin:
    """Reject changes sent by a page on another site, such as a cross-site form."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in CHANGING:
            headers = Headers(scope=scope)
            origin = headers.get("origin")
            expected = "http://" + headers.get("host", "")
            if origin is not None and origin.strip().lower() != expected.lower():
                message = "Requests that change data must come from this app."
                response = JSONResponse(
                    body("invalid_origin", message), status_code=403
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)
