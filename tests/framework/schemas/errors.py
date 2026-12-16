"""The standard error body: {"error": {"code": ..., "message": ..., "request_id": ...}}."""

import uuid

from framework.schemas.base import StrictModel


class ErrorDetail(StrictModel):
    code: str
    message: str
    request_id: uuid.UUID


class ErrorResponse(StrictModel):
    error: ErrorDetail
