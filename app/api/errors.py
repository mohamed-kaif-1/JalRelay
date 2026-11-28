"""Contract-shaped API errors with safe validation details."""

from collections.abc import Mapping
from uuid import UUID, uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.exceptions import HTTPException

from app.contracts import ERROR_STATUS, ErrorCode, ErrorDetail, ErrorEnvelope


class ApiError(Exception):
    def __init__(
        self,
        code: ErrorCode,
        message: str,
        *,
        field_errors: dict[str, list[str]] | None = None,
        retryable: bool = False,
    ):
        super().__init__(message)
        self.detail = ErrorDetail(
            code=code,
            message=message,
            field_errors=field_errors or {},
            retryable=retryable,
        )


def request_id_for(request: Request, body: object = None) -> str:
    candidate = getattr(request.state, "request_id", None)
    if candidate is None and isinstance(body, Mapping):
        candidate = body.get("request_id")
    if isinstance(candidate, str):
        try:
            parsed = UUID(candidate)
        except ValueError:
            pass
        else:
            if str(parsed) == candidate.lower():
                return candidate
    return str(uuid4())


def error_response(request: Request, error: ApiError, body: object = None) -> JSONResponse:
    envelope = ErrorEnvelope(error=error.detail, request_id=request_id_for(request, body))
    return JSONResponse(
        envelope.model_dump(mode="json"), status_code=ERROR_STATUS[error.detail.code]
    )


def body_validation(error: ValidationError, body: object = None) -> RequestValidationError:
    issues = [
        {**issue, "loc": ("body", *issue["loc"])}
        for issue in error.errors(include_input=False, include_url=False)
    ]
    return RequestValidationError(issues, body=body)


async def api_error_handler(request: Request, error: ApiError) -> JSONResponse:
    return error_response(request, error)


async def validation_handler(request: Request, error: RequestValidationError) -> JSONResponse:
    fields: dict[str, list[str]] = {}
    for issue in error.errors():
        path = ".".join(str(part) for part in issue["loc"][1:]) or "request"
        message = {
            "missing": "This value is required.",
            "extra_forbidden": "This field is unexpected.",
        }.get(issue["type"], "This value is invalid.")
        fields.setdefault(path, []).append(message)
    return error_response(
        request,
        ApiError(ErrorCode.VALIDATION_ERROR, "Check the request fields.", field_errors=fields),
        error.body,
    )


async def not_found_handler(request: Request, error: HTTPException) -> JSONResponse:
    if request.url.path.startswith("/api/v1/"):
        return error_response(request, ApiError(ErrorCode.NOT_FOUND, "Resource not found."))
    return JSONResponse({"detail": error.detail}, status_code=404)
