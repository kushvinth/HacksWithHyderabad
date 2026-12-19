"""Application errors rendered as {"error": {"code", "message", "details"}} (spec §19)."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class AppError(Exception):
    """Raise from routers/services; rendered by the registered handler."""

    def __init__(
        self,
        code: str,
        message: str,
        status: int = 400,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}


def not_implemented(feature: str) -> AppError:
    """Standard 501 for P2 items that are deliberately stubbed."""
    return AppError("not_implemented", f"{feature} is not implemented yet", status=501)


def error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details or {}}}


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status, content=error_body(exc.code, exc.message, exc.details))


async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        {"loc": [str(p) for p in err.get("loc", ())], "msg": str(err.get("msg", "")), "type": err.get("type")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content=error_body("validation_error", "Request validation failed", {"errors": errors}),
    )


_HTTP_CODES = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
               405: "method_not_allowed", 409: "conflict", 422: "validation_error", 501: "not_implemented"}


async def http_error_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Plain HTTPExceptions (incl. legacy routes) keep `detail` and also get the error envelope."""
    message = exc.detail if isinstance(exc.detail, str) else "HTTP error"
    body = error_body(_HTTP_CODES.get(exc.status_code, "http_error"), message)
    body["detail"] = exc.detail
    return JSONResponse(status_code=exc.status_code, content=body, headers=getattr(exc, "headers", None))


async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    """Last resort: any unexpected error still gets the §19 envelope (no stack trace leaks)."""
    import logging

    logging.getLogger("app.errors").exception("unhandled error", exc_info=exc)
    return JSONResponse(status_code=500, content=error_body("internal", "Something went wrong on our side"))


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_error_handler)
