"""Admin endpoints: deposits, freeze/unfreeze, the user list and the audit log.

Every change an admin makes to an account writes one row to audit_log,
in the same database transaction as the change itself.
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field

from app.auth import require_admin
from app.db import DbText, get_connection
from app.errors import ApiError, error_docs
from app.money import format_cents, parse_amount
from app.pagination import Page, PageSize
from app.routes.accounts import (
    AccountResponse,
    TransactionResponse,
    account_response,
    transaction_response,
)
from app.routes.auth import UserResponse

router = APIRouter(prefix="/admin")

AuditAction = Literal["account.deposit", "account.freeze", "account.unfreeze"]


class DepositRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # A string, not a number: "10.50" is exact, the float 10.50 is not.
    amount: str = Field(max_length=20)


class AuditLogEntry(BaseModel):
    id: int
    actor_user_id: uuid.UUID
    action: AuditAction
    account_id: uuid.UUID
    details: dict
    created_at: datetime


class AuditLogPage(BaseModel):
    items: list[AuditLogEntry]
    page: int
    page_size: int
    total: int


class UserPage(BaseModel):
    items: list[UserResponse]
    page: int
    page_size: int
    total: int


def write_audit(conn, admin, action, account_id, details):
    conn.execute(
        """
        INSERT INTO audit_log (actor_user_id, action, account_id, details)
        VALUES (%s, %s, %s, %s)
        """,
        (admin["id"], action, account_id, Jsonb(details)),
    )


# --- Changes to accounts ---


@router.post(
    "/accounts/{account_id}/deposit",
    status_code=201,
    response_model=TransactionResponse,
    responses=error_docs(400, 401, 403, 404, 422),
)
def deposit(
    account_id: uuid.UUID, body: DepositRequest, admin: Annotated[dict, Depends(require_admin)]
):
    """Add money to an account. Writes a transaction, one credit ledger row and an audit row."""
    try:
        amount_cents = parse_amount(body.amount)
    except ValueError as error:
        raise ApiError(400, "VALIDATION_ERROR", f"Invalid request: amount: {error}") from None

    with get_connection() as conn:
        # FOR UPDATE locks the account row until this transaction ends,
        # so a freeze or another deposit at the same moment has to wait.
        account = conn.execute(
            "SELECT * FROM accounts WHERE id = %s FOR UPDATE", (account_id,)
        ).fetchone()
        if account is None:
            raise ApiError(404, "NOT_FOUND", "Account not found.")
        if account["status"] == "frozen":
            raise ApiError(422, "ACCOUNT_FROZEN", "The account is frozen.")

        transaction = conn.execute(
            """
            INSERT INTO transactions (type, to_account_id, amount_cents, currency, created_by)
            VALUES ('deposit', %s, %s, %s, %s)
            RETURNING *
            """,
            (account_id, amount_cents, account["currency"], admin["id"]),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO ledger_entries (transaction_id, account_id, direction, amount_cents)
            VALUES (%s, %s, 'credit', %s)
            """,
            (transaction["id"], account_id, amount_cents),
        )
        conn.execute(
            "UPDATE accounts SET balance_cents = balance_cents + %s WHERE id = %s",
            (amount_cents, account_id),
        )
        details = {"amount": format_cents(amount_cents), "transaction_id": str(transaction["id"])}
        write_audit(conn, admin, "account.deposit", account_id, details)
    return transaction_response(transaction)


def set_account_status(account_id, status, action, admin):
    with get_connection() as conn:
        account = conn.execute(
            "UPDATE accounts SET status = %s WHERE id = %s RETURNING *", (status, account_id)
        ).fetchone()
        if account is None:
            raise ApiError(404, "NOT_FOUND", "Account not found.")
        write_audit(conn, admin, action, account_id, {})
    return account_response(account)


@router.post(
    "/accounts/{account_id}/freeze",
    response_model=AccountResponse,
    responses=error_docs(400, 401, 403, 404),
)
def freeze(account_id: uuid.UUID, admin: Annotated[dict, Depends(require_admin)]):
    """Freeze an account: no deposits (and later no transfers) until it is unfrozen."""
    return set_account_status(account_id, "frozen", "account.freeze", admin)


@router.post(
    "/accounts/{account_id}/unfreeze",
    response_model=AccountResponse,
    responses=error_docs(400, 401, 403, 404),
)
def unfreeze(account_id: uuid.UUID, admin: Annotated[dict, Depends(require_admin)]):
    """Make a frozen account active again."""
    return set_account_status(account_id, "active", "account.unfreeze", admin)


# --- Lists ---


@router.get("/users", response_model=UserPage, responses=error_docs(400, 401, 403))
def list_users(
    admin: Annotated[dict, Depends(require_admin)],
    page: Page = 1,
    page_size: PageSize = 20,
    email: Annotated[DbText | None, Query(max_length=254)] = None,
):
    """All users, newest first. email: only users whose email contains this text."""
    # Build the WHERE from fixed pieces of SQL; the values always go in as query parameters.
    # It starts with TRUE, so the WHERE is still valid when no filter is given.
    conditions = ["TRUE"]
    params = []
    if email is not None:
        # strpos, not LIKE: % and _ in the search text are plain characters, not wildcards.
        conditions.append("strpos(email, %s) > 0")
        params.append(email.lower())
    where = " AND ".join(conditions)

    with get_connection() as conn:
        total = conn.execute(f"SELECT count(*) AS n FROM users WHERE {where}", params).fetchone()
        rows = conn.execute(
            f"""
            SELECT id, email, full_name, role, created_at FROM users WHERE {where}
            ORDER BY created_at DESC, id
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, (page - 1) * page_size],
        ).fetchall()
    return {"items": rows, "page": page, "page_size": page_size, "total": total["n"]}


@router.get("/audit-log", response_model=AuditLogPage, responses=error_docs(400, 401, 403))
def audit_log(
    admin: Annotated[dict, Depends(require_admin)],
    page: Page = 1,
    page_size: PageSize = 20,
    action: AuditAction | None = None,
    account_id: uuid.UUID | None = None,
):
    """The audit log, newest first, filtered by action and/or account."""
    # Built the same way as the WHERE in list_users above.
    conditions = ["TRUE"]
    params = []
    if action is not None:
        conditions.append("action = %s")
        params.append(action)
    if account_id is not None:
        conditions.append("account_id = %s")
        params.append(account_id)
    where = " AND ".join(conditions)

    with get_connection() as conn:
        total = conn.execute(
            f"SELECT count(*) AS n FROM audit_log WHERE {where}", params
        ).fetchone()
        rows = conn.execute(
            f"""
            SELECT * FROM audit_log WHERE {where}
            ORDER BY created_at DESC, id DESC
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, (page - 1) * page_size],
        ).fetchall()
    return {"items": rows, "page": page, "page_size": page_size, "total": total["n"]}
