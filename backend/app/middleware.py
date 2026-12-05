"""Security middlewares: headers, CSRF/origin checks, body size limit and a simple per-IP rate limit."""

import secrets
import threading
import time
from collections import defaultdict

from starlette.datastructures import Headers
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import Settings
from app.security.tokens import tokens_equal

CSRF_COOKIE = "rs_csrf"
CSRF_HEADER = "x-csrf-token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self'; "
    "img-src 'self' data: blob:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "manifest-src 'self'; "
    "worker-src 'self'; "
    "object-src 'none'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, settings: Settings):
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        h = response.headers
        h.setdefault("Content-Security-Policy", CSP)
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=(), payment=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        h.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if request.url.scheme == "https" and self.settings.hsts_max_age:
            h.setdefault("Strict-Transport-Security", f"max-age={self.settings.hsts_max_age}; includeSubDomains")
        if request.url.path.startswith("/api/"):
            h.setdefault("Cache-Control", "no-store")
        return response


class CSRFMiddleware(BaseHTTPMiddleware):
    """Double-submit-cookie CSRF protection plus Origin and Content-Type checks for unsafe API requests."""

    def __init__(self, app: ASGIApp, settings: Settings):
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.url.path
        cookie_token = request.cookies.get(CSRF_COOKIE)

        if path.startswith("/api/") and request.method not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin and origin.lower() not in self.settings.allowed_origins:
                return JSONResponse({"detail": "origin_not_allowed"}, status_code=403)

            header_token = request.headers.get(CSRF_HEADER)
            if not cookie_token or not header_token or not tokens_equal(cookie_token, header_token):
                return JSONResponse({"detail": "csrf_failed"}, status_code=403)

            content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
            has_body = request.headers.get("content-length", "0") not in ("", "0") or request.headers.get(
                "transfer-encoding"
            )
            if has_body and content_type not in ("application/json", "multipart/form-data"):
                return JSONResponse({"detail": "unsupported_content_type"}, status_code=415)

        response = await call_next(request)

        if not cookie_token:
            response.set_cookie(
                CSRF_COOKIE,
                secrets.token_urlsafe(32),
                httponly=False,  # must be readable by the SPA to echo it in the header
                secure=self.settings.cookie_secure,
                samesite="strict",
                path="/",
            )
        return response


class BodySizeLimitMiddleware:
    """Rejects request bodies larger than the configured limit (uploads get a larger limit)."""

    def __init__(self, app: ASGIApp, settings: Settings):
        self.app = app
        self.default_limit = settings.max_json_body_bytes
        self.upload_limit = settings.import_max_upload_mb * 1024 * 1024 + 64 * 1024

    def _limit_for(self, path: str) -> int:
        if path == "/api/imports" or (path.startswith("/api/recipes/") and path.endswith("/photo")):
            return self.upload_limit
        return self.default_limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = self._limit_for(scope["path"])
        headers = Headers(scope=scope)
        content_length = headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > limit:
                    await JSONResponse({"detail": "payload_too_large"}, status_code=413)(scope, receive, send)
                    return
            except ValueError:
                await JSONResponse({"detail": "bad_request"}, status_code=400)(scope, receive, send)
                return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _PayloadTooLarge()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _PayloadTooLarge:
            await JSONResponse({"detail": "payload_too_large"}, status_code=413)(scope, receive, send)


class _PayloadTooLarge(Exception):
    pass


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window per-IP rate limit for the API (in memory; per process)."""

    def __init__(self, app: ASGIApp, settings: Settings):
        super().__init__(app)
        self.limit = settings.api_rate_limit_per_minute
        self._lock = threading.Lock()
        self._windows: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if self.limit > 0 and request.url.path.startswith("/api/"):
            ip = request.client.host if request.client else "unknown"
            window = int(time.time() // 60)
            with self._lock:
                w, count = self._windows[ip]
                if w != window:
                    w, count = window, 0
                count += 1
                self._windows[ip] = (w, count)
                if len(self._windows) > 10_000:  # prevent unbounded growth
                    self._windows = defaultdict(
                        lambda: (0, 0), {k: v for k, v in self._windows.items() if v[0] == window}
                    )
            if count > self.limit:
                return JSONResponse({"detail": "rate_limited"}, status_code=429, headers={"Retry-After": "60"})
        return await call_next(request)
