"""GET /health: is the API up and can it reach the database?"""

import psycopg
from fastapi import APIRouter

from app.db import get_connection
from app.errors import ApiError

router = APIRouter()


@router.get("/health")
def health():
    """Return ok if the database answers a simple query."""
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1")
    except psycopg.OperationalError:
        # "from None": do not attach the database error to this one; it is not shown anyway.
        raise ApiError(503, "SERVICE_UNAVAILABLE", "The database is not reachable.") from None
    return {"status": "ok"}
