"""Pure-ASGI middleware: request id, security headers, rate limiting, access log, metrics."""

from __future__ import annotations

import json
import logging
import re
import threading
import time
import uuid
from typing import Any, Optional

from app.api.errors import error_body
from app.observability import Metrics, request_id_var

access_logger = logging.getLogger("app.access")

_RID_OK = re.compile(r"^[A-Za-z0-9._:\-]{1,128}$")
EXEMPT_PATHS = ("/health", "/metrics")
NO_CSP_PREFIXES = ("/docs", "/redoc", "/openapi.json")

CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src 'self' https://fonts.gstatic.com data:; "
    "img-src 'self' data: blob:; "
    "connect-src 'self'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'self'"
)


class TokenBucketLimiter:
    """In-memory token bucket per key: `per_minute` capacity, refilled continuously."""

    def __init__(self, per_minute: int) -> None:
        self.capacity = float(per_minute)
        self.rate = per_minute / 60.0
        self._buckets: dict[str, tuple[float, float]] = {}
        self._lock = threading.Lock()

    def allow(self, key: str) -> tuple[bool, float]:
        """(allowed, retry_after_seconds)."""
        now = time.monotonic()
        with self._lock:
            tokens, last = self._buckets.get(key, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) * self.rate)
            if tokens >= 1.0:
                self._buckets[key] = (tokens - 1.0, now)
                return True, 0.0
            self._buckets[key] = (tokens, now)
            if len(self._buckets) > 50_000:  # crude bound on memory
                self._buckets.clear()
            return False, (1.0 - tokens) / self.rate if self.rate else 60.0


def _header(scope: dict[str, Any], name: bytes) -> Optional[str]:
    for k, v in scope.get("headers") or []:
        if k.lower() == name:
            return v.decode("latin-1")
    return None


def _route_template(scope: dict[str, Any], status: int) -> str:
    route = scope.get("route")
    path = getattr(route, "path_format", None) or getattr(route, "path", None)
    if path:
        path = str(path)
        raw_segs = [p for p in str(scope.get("path", "")).split("/") if p]
        tpl_segs = [p for p in path.split("/") if p]
        extra = len(raw_segs) - len(tpl_segs)
        if extra > 0:  # route path relative to an include prefix: restore the literal prefix
            path = "/" + "/".join(raw_segs[:extra] + tpl_segs)
        return path
    raw = scope.get("path", "")
    if raw.startswith("/app"):
        return "/app"
    return "unmatched" if status == 404 else "other"


class SecurityMiddleware:
    """One ASGI layer doing request-id, headers, rate limiting, access log and metrics."""

    def __init__(self, app: Any, settings: Any, metrics: Metrics) -> None:
        self.app = app
        self.settings = settings
        self.metrics = metrics
        per_min = int(getattr(settings, "rate_limit_per_minute", 0) or 0)
        self.limiter = TokenBucketLimiter(per_min) if per_min > 0 else None
        self.is_prod = bool(getattr(settings, "is_prod", False))

    def _client_key(self, scope: dict[str, Any]) -> str:
        auth = _header(scope, b"authorization")
        if auth and auth.lower().startswith("bearer ") and auth[7:].strip():
            return "tok:" + auth[7:].strip()
        fwd = _header(scope, b"x-forwarded-for")
        if fwd:
            return "ip:" + fwd.split(",")[0].strip()
        client = scope.get("client")
        return "ip:" + (client[0] if client else "unknown")

    def _security_headers(self, path: str) -> list[tuple[bytes, bytes]]:
        frame = b"SAMEORIGIN" if path.startswith("/app") else b"DENY"
        headers = [
            (b"x-content-type-options", b"nosniff"),
            (b"x-frame-options", frame),
            (b"referrer-policy", b"strict-origin-when-cross-origin"),
            (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
        ]
        if not path.startswith(NO_CSP_PREFIXES):
            headers.append((b"content-security-policy", CSP.encode()))
        if self.is_prod:
            headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
        return headers

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        incoming = _header(scope, b"x-request-id")
        rid = incoming if incoming and _RID_OK.match(incoming) else uuid.uuid4().hex
        token = request_id_var.set(rid)
        scope.setdefault("state", {})["request_id"] = rid
        path = scope.get("path", "")
        start = time.perf_counter()
        status_holder = {"status": 500}
        extra = [(b"x-request-id", rid.encode())] + self._security_headers(path)

        async def send_wrapper(message: dict[str, Any]) -> None:
            if message["type"] == "http.response.start":
                status_holder["status"] = message["status"]
                existing = {k.lower() for k, _ in message.get("headers", [])}
                headers = list(message.get("headers", []))
                headers += [(k, v) for k, v in extra if k not in existing]
                message = {**message, "headers": headers}
            await send(message)

        try:
            if self.limiter is not None and not path.startswith(EXEMPT_PATHS) and scope.get("method") != "OPTIONS":
                allowed, retry = self.limiter.allow(self._client_key(scope))
                if not allowed:
                    body = json.dumps(
                        error_body("rate_limited", "Too many requests; slow down", {"retry_after_s": round(retry, 2)})
                    ).encode()
                    await send_wrapper({
                        "type": "http.response.start",
                        "status": 429,
                        "headers": [
                            (b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode()),
                            (b"retry-after", str(max(1, int(retry + 0.999))).encode()),
                        ],
                    })
                    await send_wrapper({"type": "http.response.body", "body": body})
                    return
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = time.perf_counter() - start
            status = status_holder["status"]
            route = _route_template(scope, status)
            if path != "/metrics":
                self.metrics.observe(scope.get("method", "GET"), route, status, duration)
            org_id = (scope.get("path_params") or {}).get("org_id") or (scope.get("state") or {}).get("org_id")
            access_logger.info(
                "%s %s %s %.1fms",
                scope.get("method"), path, status, duration * 1000,
                extra={
                    "method": scope.get("method"),
                    "path": path,
                    "route": route,
                    "status": status,
                    "duration_ms": round(duration * 1000, 2),
                    "org_id": org_id,
                    "request_id": rid,
                },
            )
            request_id_var.reset(token)
