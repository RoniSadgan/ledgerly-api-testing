"""One error format for every failure.

Every error response, from every endpoint, has this body:

    {"error": {"code": "NOT_FOUND", "message": "...", "request_id": "..."}}

and an X-Request-ID header with the same request id.
"""

import logging

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("ledgerly")

# Errors that FastAPI raises by itself (for example, a URL that does not exist).
# 400: FastAPI could not read the body at all (for example, bytes that are not UTF-8).
HTTP_ERRORS = {
    400: ("VALIDATION_ERROR", "Invalid request: the body could not be read."),
    404: ("NOT_FOUND", "The requested resource was not found."),
    405: ("METHOD_NOT_ALLOWED", "This method is not allowed for this URL."),
}


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    """The error body, as a model. Only used to describe errors in the OpenAPI spec."""

    error: ErrorDetail


def error_docs(*statuses):
    """Describe a route's possible errors in the OpenAPI spec, all with the standard body.

    Use it on a route: @router.get("/accounts", responses=error_docs(401, 403))
    Schemathesis (tests/contract) fails if the API answers with a status that is not listed.
    """
    return {status: {"model": ErrorResponse} for status in statuses}


class ApiError(Exception):
    """Raise this in a route to return an error. For example:

    raise ApiError(422, "INSUFFICIENT_FUNDS", "The account balance is too low for this transfer.")

    headers: extra response headers, for example {"Retry-After": "30"} on a 429.
    """

    def __init__(self, status, code, message, headers=None):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers


def error_response(request, status, code, message, headers=None):
    """Build the standard error response."""
    request_id = request.state.request_id
    body = {"error": {"code": code, "message": message, "request_id": request_id}}
    headers = dict(headers or {})
    headers["X-Request-ID"] = request_id
    return JSONResponse(status_code=status, content=body, headers=headers)


async def handle_api_error(request: Request, exc: ApiError):
    return error_response(request, exc.status, exc.code, exc.message, exc.headers)


async def handle_http_error(request: Request, exc: StarletteHTTPException):
    code, message = HTTP_ERRORS.get(exc.status_code, ("HTTP_ERROR", str(exc.detail)))
    # Keep headers such as "Allow" on a 405 response.
    return error_response(request, exc.status_code, code, message, exc.headers)


async def handle_validation_error(request: Request, exc: RequestValidationError):
    # FastAPI would return 422 here. We use 400: the request itself is malformed.
    first = exc.errors()[0]
    field = ".".join(str(part) for part in first["loc"])
    message = f"Invalid request: {field}: {first['msg']}"
    return error_response(request, 400, "VALIDATION_ERROR", message)


async def handle_unexpected_error(request: Request, exc: Exception):
    # The full error goes to the server log only. The client never sees a stack trace or SQL.
    logger.exception("Unexpected error (request_id=%s)", request.state.request_id)
    return error_response(request, 500, "INTERNAL_ERROR", "Something went wrong on our side.")


def register_error_handlers(app):
    """Tell FastAPI which function builds the response for each kind of error."""
    app.add_exception_handler(ApiError, handle_api_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
