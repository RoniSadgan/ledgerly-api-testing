"""GET /health: is the API up and can it reach the database?"""

from typing import Literal

import psycopg
from fastapi import APIRouter
from pydantic import BaseModel

from app.db import get_connection
from app.errors import ApiError, error_docs

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get("/health", response_model=HealthResponse, responses=error_docs(503))
def health():
    """Return ok if the database answers a simple query."""
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
    except psycopg.OperationalError:
        # "from None": do not attach the database error to this one; it is not shown anyway.
        raise ApiError(503, "SERVICE_UNAVAILABLE", "The database is not reachable.") from None
    return {"status": "ok"}
