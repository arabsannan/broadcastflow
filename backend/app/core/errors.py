"""
Application errors and the single place they become HTTP responses.

Services raise these domain errors; routes never translate errors
themselves. Every error response has the same shape:

    {"detail": <human-readable message>, "code": <stable machine-readable code>}

Status code convention:
- 400 `InvalidInputError`: the request is well-formed but its content can't be
  used (unreadable file, unusable template, nothing to send).
- 404 `NotFoundError`: a referenced upload or campaign doesn't exist.
- 409 `ConflictError`: the request clashes with current state (e.g. a campaign
  is already sending).
- 413 `PayloadTooLargeError`: an upload exceeds the configured size limit.
- 422: request body/params fail schema validation (FastAPI); `detail` is
  FastAPI's list of field errors.
- 500: anything unexpected. Details are logged, never returned.
"""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class InvalidInputError(AppError):
    status_code = 400
    code = "invalid_input"


class NotFoundError(AppError):
    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    status_code = 409
    code = "conflict"


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"


_HTTP_STATUS_CODES = {404: "not_found", 405: "method_not_allowed"}


def _error_response(status_code: int, detail: object, code: str) -> JSONResponse:
    return JSONResponse(status_code=status_code, content={"detail": detail, "code": code})


async def _handle_app_error(_: Request, exc: AppError) -> JSONResponse:
    return _error_response(exc.status_code, exc.message, exc.code)


async def _handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    return _error_response(422, exc.errors(), "validation_error")


async def _handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = _HTTP_STATUS_CODES.get(exc.status_code, "http_error")
    return _error_response(exc.status_code, exc.detail, code)


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return _error_response(500, "Something went wrong on the server.", "internal_error")


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _handle_app_error)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, _handle_validation_error)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, _handle_unexpected_error)
