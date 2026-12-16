"""Webhooks: a customer saves URLs where Ledgerly would send notifications.

The API only stores the URL; sending notifications is out of scope. Every URL is checked
by app/url_validator.py first, so no one can save a URL that points inside our network.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict

from app.auth import require_customer
from app.db import get_connection
from app.errors import ApiError, error_docs
from app.url_validator import validate_webhook_url

router = APIRouter()

MAX_WEBHOOKS_PER_USER = 5


class CreateWebhookRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # No max_length here: the length is one of the URL rules, checked by the validator (422).
    url: str


class WebhookResponse(BaseModel):
    id: uuid.UUID
    url: str
    created_at: datetime


def webhook_response(row):
    return {"id": row["id"], "url": row["url"], "created_at": row["created_at"]}


@router.post(
    "/webhooks",
    status_code=201,
    response_model=WebhookResponse,
    responses=error_docs(400, 401, 403, 422),
)
def create_webhook(body: CreateWebhookRequest, user: Annotated[dict, Depends(require_customer)]):
    """Save a webhook URL. The URL must pass the SSRF checks; at most 5 webhooks per user."""
    try:
        validate_webhook_url(body.url)
    except ValueError as error:
        raise ApiError(422, "INVALID_WEBHOOK_URL", f"Invalid webhook URL: {error}") from None

    with get_connection() as conn:
        # Lock the user's row, so two requests at the same time cannot both see 4 webhooks
        # and both add one. The second request waits here until the first one is saved.
        conn.execute("SELECT id FROM users WHERE id = %s FOR UPDATE", (user["id"],))
        count = conn.execute(
            "SELECT count(*) AS n FROM webhooks WHERE user_id = %s", (user["id"],)
        ).fetchone()
        if count["n"] >= MAX_WEBHOOKS_PER_USER:
            raise ApiError(
                422,
                "WEBHOOK_LIMIT_REACHED",
                f"You can have at most {MAX_WEBHOOKS_PER_USER} webhooks. Delete one first.",
            )
        row = conn.execute(
            "INSERT INTO webhooks (user_id, url) VALUES (%s, %s) RETURNING *",
            (user["id"], body.url),
        ).fetchone()
    return webhook_response(row)


@router.get("/webhooks", response_model=list[WebhookResponse], responses=error_docs(401, 403))
def list_webhooks(user: Annotated[dict, Depends(require_customer)]):
    """The caller's own webhooks, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM webhooks WHERE user_id = %s ORDER BY created_at, id", (user["id"],)
        ).fetchall()
    return [webhook_response(row) for row in rows]


@router.delete(
    "/webhooks/{webhook_id}",
    status_code=204,
    responses=error_docs(400, 401, 403, 404),
)
def delete_webhook(webhook_id: uuid.UUID, user: Annotated[dict, Depends(require_customer)]):
    """Delete one of the caller's webhooks. Someone else's webhook does not exist (404)."""
    with get_connection() as conn:
        row = conn.execute(
            "DELETE FROM webhooks WHERE id = %s AND user_id = %s RETURNING id",
            (webhook_id, user["id"]),
        ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Webhook not found.")
    # 204 No Content: the answer has no body.
    return Response(status_code=204)
