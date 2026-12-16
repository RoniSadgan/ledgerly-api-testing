"""Transfers: send money from one of your accounts to another customer's account.

All transfer rules are in create_transfer, top to bottom, in the order they are checked
(the same order as the transfer rules in docs/PLAN.md). The whole transfer runs in one
database transaction: if any rule fails, nothing is written.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict, Field

from app.auth import require_customer
from app.db import get_connection
from app.errors import ApiError
from app.money import parse_amount
from app.routes.accounts import TransactionResponse, transaction_response

router = APIRouter()

DAILY_LIMIT_CENTS = 1_000_000  # 10,000.00 per account per UTC day, in the account's currency


class TransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    # A string, not a number: "10.50" is exact, the float 10.50 is not.
    amount: str = Field(max_length=20)
    description: str | None = Field(default=None, max_length=140)


@router.post("/transfers", status_code=201, response_model=TransactionResponse)
def create_transfer(
    body: TransferRequest,
    user: Annotated[dict, Depends(require_customer)],
    # Rule 1: the header is required (a missing one gives 400 VALIDATION_ERROR).
    # Admins get 403 from require_customer (rule 2).
    idempotency_key: Annotated[str, Header(min_length=1, max_length=64)],
):
    """Move money between two accounts with the same currency. Returns the transfer."""
    with get_connection() as conn:
        # Rule 10: lock both account rows until this transaction ends. A second transfer
        # from the same account waits here, and then sees the new balance.
        # ORDER BY id: every transfer locks the two rows in the same order, so two transfers
        # in opposite directions (A to B and B to A) cannot wait for each other forever.
        rows = conn.execute(
            "SELECT * FROM accounts WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
            (body.from_account_id, body.to_account_id),
        ).fetchall()
        accounts = {row["id"]: row for row in rows}
        sender = accounts.get(body.from_account_id)
        receiver = accounts.get(body.to_account_id)

        # Rule 2: the caller must own the sending account. Someone else's account
        # gets the same 404 as an account that does not exist.
        if sender is None or sender["user_id"] != user["id"]:
            raise ApiError(404, "NOT_FOUND", "Sending account not found.")
        if receiver is None:
            raise ApiError(404, "NOT_FOUND", "Receiving account not found.")

        # Rule 3
        if sender["id"] == receiver["id"]:
            raise ApiError(422, "SAME_ACCOUNT", "Cannot transfer to the same account.")

        # Rule 4: more than 0, at most 2 decimals, at most 1,000,000.00.
        try:
            amount_cents = parse_amount(body.amount)
        except ValueError as error:
            raise ApiError(400, "VALIDATION_ERROR", f"Invalid request: amount: {error}") from None

        # Rule 5
        if sender["currency"] != receiver["currency"]:
            raise ApiError(422, "CURRENCY_MISMATCH", "Both accounts must have the same currency.")

        # Rule 6
        if sender["status"] == "frozen":
            raise ApiError(422, "ACCOUNT_FROZEN", "The sending account is frozen.")
        if receiver["status"] == "frozen":
            raise ApiError(422, "ACCOUNT_FROZEN", "The receiving account is frozen.")

        # Rule 7: no overdraft.
        if sender["balance_cents"] < amount_cents:
            raise ApiError(
                422, "INSUFFICIENT_FUNDS", "The account balance is too low for this transfer."
            )

        # Rule 8: what this account already sent today (UTC), plus this transfer,
        # may not go over the daily limit. Deposits and money received do not count.
        sent_today = conn.execute(
            """
            SELECT coalesce(sum(amount_cents), 0) AS cents FROM transactions
            WHERE type = 'transfer' AND from_account_id = %s
              AND created_at >= date_trunc('day', now(), 'UTC')
            """,
            (sender["id"],),
        ).fetchone()["cents"]
        if sent_today + amount_cents > DAILY_LIMIT_CENTS:
            raise ApiError(
                422, "DAILY_LIMIT_EXCEEDED", "This transfer would go over the daily limit."
            )

        # All rules passed: one transaction row, a debit and a credit, and both balances.
        transaction = conn.execute(
            """
            INSERT INTO transactions
                (type, from_account_id, to_account_id, amount_cents, currency,
                 description, created_by)
            VALUES ('transfer', %s, %s, %s, %s, %s, %s)
            RETURNING *
            """,
            (
                sender["id"],
                receiver["id"],
                amount_cents,
                sender["currency"],
                body.description,
                user["id"],
            ),
        ).fetchone()
        conn.execute(
            """
            INSERT INTO ledger_entries (transaction_id, account_id, direction, amount_cents)
            VALUES (%s, %s, 'debit', %s)
            """,
            (transaction["id"], sender["id"], amount_cents),
        )
        conn.execute(
            """
            INSERT INTO ledger_entries (transaction_id, account_id, direction, amount_cents)
            VALUES (%s, %s, 'credit', %s)
            """,
            (transaction["id"], receiver["id"], amount_cents),
        )
        conn.execute(
            "UPDATE accounts SET balance_cents = balance_cents - %s WHERE id = %s",
            (amount_cents, sender["id"]),
        )
        conn.execute(
            "UPDATE accounts SET balance_cents = balance_cents + %s WHERE id = %s",
            (amount_cents, receiver["id"]),
        )
    return transaction_response(transaction)
