"""Engine errors. The engine stays free of FastAPI; AppError is imported lazily for stubs."""
from __future__ import annotations


class EngineError(ValueError):
    """Pure-engine error mirroring AppError's shape (code, message, status, details)."""

    def __init__(self, code: str, message: str, status: int = 400, details: dict | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}


def not_implemented(feature: str) -> Exception:
    """Build a 501 not_implemented error for P2 stubs (AppError when available)."""
    message = f"{feature} is not implemented yet (P2)"
    try:
        from app.api.errors import AppError  # lazy: keeps the engine import-pure

        return AppError(code="not_implemented", message=message, status=501, details={"feature": feature})
    except Exception:  # pragma: no cover - foundation lane may not exist yet
        return EngineError("not_implemented", message, status=501, details={"feature": feature})
