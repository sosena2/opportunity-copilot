"""Authentication helpers for the Streamable HTTP MCP transport."""
from contextvars import ContextVar
import hmac
import logging
import os
import re


log = logging.getLogger("copilot.auth")

_USER_ID_OK = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_current_user_id: ContextVar[str | None] = ContextVar("current_user_id", default=None)


def get_current_user_id() -> str:
    """Return the active user id for the current MCP request or stdio process."""
    ctx_uid = _current_user_id.get()
    if ctx_uid:
        return ctx_uid
    env_uid = os.getenv("MCP_USER_ID", "").strip()
    if env_uid and _USER_ID_OK.match(env_uid):
        return env_uid
    return "default"


def parse_user_id_header(raw: str) -> str:
    """Validate an X-User-Id header value, falling back to 'default'."""
    uid = (raw or "").strip()
    if uid and _USER_ID_OK.match(uid):
        return uid
    return "default"


def configured_token() -> str:
    """Return the configured HTTP token or fail closed."""
    token = os.getenv("MCP_AUTH_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "MCP_AUTH_TOKEN is required for Streamable HTTP. "
            "Set it in the environment or use stdio for local access."
        )
    return token


def valid_bearer_header(header: str, expected_token: str) -> bool:
    """Validate an Authorization header without revealing token values."""
    scheme, separator, supplied = header.partition(" ")
    if separator != " " or scheme.lower() != "bearer" or not supplied:
        return False
    return hmac.compare_digest(supplied.strip(), expected_token)


class BearerAuthMiddleware:
    """Protect the MCP endpoint while leaving non-MCP routes untouched."""

    def __init__(self, app, expected_token: str, path: str = "/mcp"):
        self.app = app
        self.expected_token = expected_token
        self.path = path

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http" and scope.get("path") == "/health":
            await send(
                {
                    "type": "http.response.start",
                    "status": 200,
                    "headers": [(b"content-type", b"application/json")],
                }
            )
            await send({"type": "http.response.body", "body": b'{"status":"ok"}'})
            return

        if scope.get("type") != "http" or scope.get("path") != self.path:
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        if not valid_bearer_header(headers.get("authorization", ""), self.expected_token):
            log.warning("rejected MCP HTTP request: invalid bearer token")
            await send(
                {
                    "type": "http.response.start",
                    "status": 401,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                    ],
                }
            )
            await send(
                {
                    "type": "http.response.body",
                    "body": b'{"error":"authentication required"}',
                }
            )
            return

        uid = parse_user_id_header(headers.get("x-user-id", ""))
        log.info("accepted authenticated MCP HTTP request user_id=%s", uid)
        token = _current_user_id.set(uid)
        try:
            await self.app(scope, receive, send)
        finally:
            _current_user_id.reset(token)
