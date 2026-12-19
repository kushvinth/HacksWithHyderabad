"""Logging (text/JSON with request ids) and hand-written Prometheus metrics. No extra deps."""

from __future__ import annotations

import json
import logging
import threading
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Any, Callable, Optional

request_id_var: ContextVar[Optional[str]] = ContextVar("request_id", default=None)

_STD_ATTRS = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "request_id"}


class RequestIdFilter(logging.Filter):
    """Stamp every record with the current request id (or '-')."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not getattr(record, "request_id", None):
            record.request_id = request_id_var.get() or "-"
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        body: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
        }
        for key, value in vars(record).items():
            if key not in _STD_ATTRS and not key.startswith("_"):
                body[key] = value
        if record.exc_info:
            body["exc"] = self.formatException(record.exc_info)
        return json.dumps(body, default=str)


_configured = False


def configure_logging(fmt: str = "text") -> None:
    """Install one root handler (idempotent). fmt: 'json' or 'text'."""
    global _configured
    root = logging.getLogger()
    handler: Optional[logging.Handler] = None
    for h in root.handlers:
        if getattr(h, "_cfo_handler", False):
            handler = h
    if handler is None:
        handler = logging.StreamHandler()
        handler._cfo_handler = True  # type: ignore[attr-defined]
        handler.addFilter(RequestIdFilter())
        root.addHandler(handler)
        if root.level == logging.WARNING:
            root.setLevel(logging.INFO)
    if fmt == "json":
        handler.setFormatter(JsonFormatter())
    else:
        handler.setFormatter(
            logging.Formatter("%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s")
        )
    _configured = True


# --------------------------------------------------------------------------- metrics

LATENCY_BUCKETS: tuple[float, ...] = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


def _esc(value: str) -> str:
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')


class Metrics:
    """Thread-safe request counters + latency histogram, rendered in Prometheus text format."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests: dict[tuple[str, str, str], int] = {}
        self.hist: dict[tuple[str, str], list[float]] = {}  # (method, route) -> [bucket counts..., sum, count]

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        with self._lock:
            key = (method, route, str(status))
            self.requests[key] = self.requests.get(key, 0) + 1
            h = self.hist.setdefault((method, route), [0.0] * (len(LATENCY_BUCKETS) + 2))
            for i, bound in enumerate(LATENCY_BUCKETS):
                if seconds <= bound:
                    h[i] += 1
            h[-2] += seconds
            h[-1] += 1

    def render(self, gauges: Optional[dict[str, tuple[str, Optional[float]]]] = None) -> str:
        lines: list[str] = [
            "# HELP http_requests_total Total HTTP requests by route template and status.",
            "# TYPE http_requests_total counter",
        ]
        with self._lock:
            for (method, route, status), n in sorted(self.requests.items()):
                lines.append(
                    f'http_requests_total{{method="{_esc(method)}",route="{_esc(route)}",status="{status}"}} {n}'
                )
            lines += [
                "# HELP http_request_duration_seconds Request latency by route template.",
                "# TYPE http_request_duration_seconds histogram",
            ]
            for (method, route), h in sorted(self.hist.items()):
                labels = f'method="{_esc(method)}",route="{_esc(route)}"'
                for i, bound in enumerate(LATENCY_BUCKETS):
                    lines.append(f'http_request_duration_seconds_bucket{{{labels},le="{bound}"}} {int(h[i])}')
                lines.append(f'http_request_duration_seconds_bucket{{{labels},le="+Inf"}} {int(h[-1])}')
                lines.append(f"http_request_duration_seconds_sum{{{labels}}} {h[-2]:.6f}")
                lines.append(f"http_request_duration_seconds_count{{{labels}}} {int(h[-1])}")
        for name, (help_text, value) in (gauges or {}).items():
            lines.append(f"# HELP {name} {help_text}")
            lines.append(f"# TYPE {name} gauge")
            lines.append(f"{name} {'NaN' if value is None else value}")
        return "\n".join(lines) + "\n"


def safe_call(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except Exception:
        return None
