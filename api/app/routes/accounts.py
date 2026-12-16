"""Customer accounts: create, list, and get one."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.auth import get_current_user, require_customer
from app.db import get_connection
from app.errors import ApiError
from app.money import format_cents

router = APIRouter()

Currency = Literal["USD", "EUR", "ILS"]


class CreateAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    currency: Currency


class AccountResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    currency: Currency
    balance: str
    status: Literal["active", "frozen"]
    created_at: datetime


def account_response(row):
    """Turn an accounts row into the API response: balance_cents becomes "10.50"."""
    return {
        "id": row["id"],
        "user_id": row["user_id"],
        "currency": row["currency"],
        "balance": format_cents(row["balance_cents"]),
        "status": row["status"],
        "created_at": row["created_at"],
    }


@router.post("/accounts", status_code=201, response_model=AccountResponse)
def create_account(body: CreateAccountRequest, user: Annotated[dict, Depends(require_customer)]):
    """Open an account in a currency. Each customer can have one account per currency."""
    with get_connection() as conn:
        row = conn.execute(
            """
            INSERT INTO accounts (user_id, currency) VALUES (%s, %s)
            ON CONFLICT (user_id, currency) DO NOTHING
            RETURNING *
            """,
            (user["id"], body.currency),
        ).fetchone()
    if row is None:
        raise ApiError(409, "ACCOUNT_EXISTS", f"You already have a {body.currency} account.")
    return account_response(row)


@router.get("/accounts", response_model=list[AccountResponse])
def list_accounts(user: Annotated[dict, Depends(require_customer)]):
    """The caller's own accounts, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM accounts WHERE user_id = %s ORDER BY created_at, id",
            (user["id"],),
        ).fetchall()
    return [account_response(row) for row in rows]


@router.get("/accounts/{account_id}", response_model=AccountResponse)
def get_account(account_id: uuid.UUID, user: Annotated[dict, Depends(get_current_user)]):
    """One account. The owner and admins can see it; for anyone else it does not exist (404)."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM accounts WHERE id = %s", (account_id,)).fetchone()
    if row is None or (user["role"] != "admin" and row["user_id"] != user["id"]):
        raise ApiError(404, "NOT_FOUND", "Account not found.")
    return account_response(row)


# --- Transactions (deposits now; transfers and history use these too) ---


class TransactionResponse(BaseModel):
    id: uuid.UUID
    type: Literal["deposit", "transfer"]
    from_account_id: uuid.UUID | None
    to_account_id: uuid.UUID
    amount: str
    currency: Currency
    description: str | None
    created_at: datetime


def transaction_response(row):
    """Turn a transactions row into the API response: amount_cents becomes "10.50"."""
    return {
        "id": row["id"],
        "type": row["type"],
        "from_account_id": row["from_account_id"],
        "to_account_id": row["to_account_id"],
        "amount": format_cents(row["amount_cents"]),
        "currency": row["currency"],
        "description": row["description"],
        "created_at": row["created_at"],
    }
