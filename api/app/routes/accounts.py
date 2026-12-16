"""Customer accounts: create, list, get one, and the transaction history of one account."""

import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from app import bugs
from app.auth import get_current_user, require_customer
from app.db import get_connection
from app.errors import ApiError, error_docs
from app.money import format_cents, parse_amount
from app.pagination import Page, PageLinks, PageSize, page_links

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


@router.post(
    "/accounts",
    status_code=201,
    response_model=AccountResponse,
    responses=error_docs(400, 401, 403, 409),
)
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


@router.get("/accounts", response_model=list[AccountResponse], responses=error_docs(401, 403))
def list_accounts(user: Annotated[dict, Depends(require_customer)]):
    """The caller's own accounts, oldest first."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM accounts WHERE user_id = %s ORDER BY created_at, id",
            (user["id"],),
        ).fetchall()
    return [account_response(row) for row in rows]


@router.get(
    "/accounts/{account_id}",
    response_model=AccountResponse,
    responses=error_docs(400, 401, 404),
)
def get_account(account_id: uuid.UUID, user: Annotated[dict, Depends(get_current_user)]):
    """One account. The owner and admins can see it; for anyone else it does not exist (404)."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM accounts WHERE id = %s", (account_id,)).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Account not found.")
    # PLANTED BUG B10: the owner is not checked, so any logged-in user can read any account.
    if bugs.B10_ACCOUNT_OWNER_NOT_CHECKED:
        may_see = True
    else:
        may_see = user["role"] == "admin" or row["user_id"] == user["id"]
    if not may_see:
        raise ApiError(404, "NOT_FOUND", "Account not found.")
    return account_response(row)


# --- Transactions (used by deposits, transfers and the history) ---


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


class TransactionPage(BaseModel):
    items: list[TransactionResponse]
    page: int
    page_size: int
    total: int
    links: PageLinks


# --- Transaction history ---

HistorySort = Literal["created_at", "-created_at", "amount", "-amount"]

# The ORDER BY for each allowed sort value. The client picks one of these keys; its text
# never goes into the SQL. id comes last, so rows with the same time or amount always
# come in the same order, and paging does not skip or repeat them.
ORDER_BY = {
    "created_at": "created_at, id",
    "-created_at": "created_at DESC, id DESC",
    "amount": "amount_cents, id",
    "-amount": "amount_cents DESC, id DESC",
}


def parse_amount_filter(name, text):
    """min_amount or max_amount in cents, with the rules of a transfer amount. None if not sent."""
    if text is None:
        return None
    try:
        return parse_amount(text)
    except ValueError as error:
        raise ApiError(400, "VALIDATION_ERROR", f"Invalid request: {name}: {error}") from None


@router.get(
    "/accounts/{account_id}/transactions",
    response_model=TransactionPage,
    responses=error_docs(400, 401, 404),
)
def account_history(
    request: Request,
    account_id: uuid.UUID,
    user: Annotated[dict, Depends(get_current_user)],
    page: Page = 1,
    page_size: PageSize = 20,
    direction: Literal["in", "out"] | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    min_amount: Annotated[str | None, Query(max_length=20)] = None,
    max_amount: Annotated[str | None, Query(max_length=20)] = None,
    sort: HistorySort = "-created_at",
):
    """Deposits and transfers of one account, sent and received. Owner and admins only.

    direction: "in" (money entered: deposits and transfers received) or "out" (transfers sent).
    from_date, to_date: UTC days, like 2026-12-31; both days are included.
    min_amount, max_amount: like "10.50"; both ends are included.
    """
    # The request format first (400), before reading any data, like in create_transfer.
    min_cents = parse_amount_filter("min_amount", min_amount)
    max_cents = parse_amount_filter("max_amount", max_amount)
    if from_date is not None and to_date is not None and from_date > to_date:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid request: from_date is after to_date.")
    if min_cents is not None and max_cents is not None and min_cents > max_cents:
        raise ApiError(400, "VALIDATION_ERROR", "Invalid request: min_amount is over max_amount.")

    # Build the WHERE from fixed pieces of SQL (like the admin lists); values go in as parameters.
    conditions = ["(from_account_id = %s OR to_account_id = %s)"]
    params = [account_id, account_id]
    if direction == "in":
        conditions.append("to_account_id = %s")
        params.append(account_id)
    if direction == "out":
        conditions.append("from_account_id = %s")
        params.append(account_id)
    # (created_at AT TIME ZONE 'UTC')::date is the UTC day the transaction happened.
    if from_date is not None:
        conditions.append("(created_at AT TIME ZONE 'UTC')::date >= %s")
        params.append(from_date)
    if to_date is not None:
        conditions.append("(created_at AT TIME ZONE 'UTC')::date <= %s")
        params.append(to_date)
    if min_cents is not None:
        conditions.append("amount_cents >= %s")
        params.append(min_cents)
    if max_cents is not None:
        conditions.append("amount_cents <= %s")
        params.append(max_cents)
    where = " AND ".join(conditions)

    # PLANTED BUG B15: from page 2 on, the offset is one too big, so one item is skipped.
    if bugs.B15_HISTORY_PAGE_SKIPS_ONE and page > 1:
        offset = (page - 1) * page_size + 1
    else:
        offset = (page - 1) * page_size

    with get_connection() as conn:
        account = conn.execute("SELECT * FROM accounts WHERE id = %s", (account_id,)).fetchone()
        if account is None:
            raise ApiError(404, "NOT_FOUND", "Account not found.")
        # PLANTED BUG B11: the owner is not checked, so anyone can read any account's history.
        if bugs.B11_HISTORY_OWNER_NOT_CHECKED:
            may_see = True
        else:
            may_see = user["role"] == "admin" or account["user_id"] == user["id"]
        if not may_see:
            raise ApiError(404, "NOT_FOUND", "Account not found.")
        total = conn.execute(
            f"SELECT count(*) AS n FROM transactions WHERE {where}", params
        ).fetchone()
        rows = conn.execute(
            f"""
            SELECT * FROM transactions WHERE {where}
            ORDER BY {ORDER_BY[sort]}
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, offset],
        ).fetchall()
    return {
        "items": [transaction_response(row) for row in rows],
        "page": page,
        "page_size": page_size,
        "total": total["n"],
        "links": page_links(request, page, page_size, total["n"]),
    }
