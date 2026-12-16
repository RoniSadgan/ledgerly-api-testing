"""Transfers: send money from one of your accounts to another customer's account.

All transfer rules are in create_transfer, top to bottom, in the order they are checked
(the same order as the transfer rules in docs/PLAN.md). The whole transfer runs in one
database transaction: if any rule fails, nothing is written.
"""

import hashlib
import uuid
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app import bugs
from app.auth import get_current_user, require_customer
from app.db import DbText, get_connection
from app.errors import ApiError, error_docs
from app.money import parse_amount
from app.pagination import Page, PageLinks, PageSize, page_links
from app.routes.accounts import TransactionResponse, transaction_response

router = APIRouter()

DAILY_LIMIT_CENTS = 1_000_000  # 10,000.00 per account per UTC day, in the account's currency


class TransferRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    from_account_id: uuid.UUID
    to_account_id: uuid.UUID
    # A string, not a number: "10.50" is exact, the float 10.50 is not.
    amount: str = Field(max_length=20)
    description: DbText | None = Field(default=None, max_length=140)


def request_hash(body):
    """SHA-256 of the transfer request, to tell whether a retry sent the same body.

    It hashes the parsed body, not the raw bytes, so spaces and the order of the JSON keys
    do not matter. Every value does: "10.5" and "10.50" are different requests.
    """
    return hashlib.sha256(body.model_dump_json().encode()).hexdigest()


class TransferPage(BaseModel):
    items: list[TransactionResponse]
    page: int
    page_size: int
    total: int
    links: PageLinks


@router.post(
    "/transfers",
    status_code=201,
    response_model=TransactionResponse,
    responses=error_docs(400, 401, 403, 404, 409, 422),
)
def create_transfer(
    body: TransferRequest,
    response: Response,
    user: Annotated[dict, Depends(require_customer)],
    # Rule 1: the header is required (a missing one gives 400 VALIDATION_ERROR).
    # Admins get 403 from require_customer (rule 2).
    idempotency_key: Annotated[str, Header(min_length=1, max_length=64)],
):
    """Move money between two accounts with the same currency. Returns the transfer."""
    # Rule 3: the request format comes first, before any business rule (400, not 422).
    # Types, missing fields and the description length were already checked by
    # TransferRequest. Here: more than 0, at most 2 decimals, at most 1,000,000.00.
    try:
        amount_cents = parse_amount(body.amount)
    except ValueError as error:
        raise ApiError(400, "VALIDATION_ERROR", f"Invalid request: amount: {error}") from None

    with get_connection() as conn:
        # Rule 11: lock both account rows until this transaction ends. A second transfer
        # from the same account waits here, and then sees the new balance (and the new key).
        # ORDER BY id: every transfer locks the two rows in the same order, so two transfers
        # in opposite directions (A to B and B to A) cannot wait for each other forever.
        rows = conn.execute(
            "SELECT * FROM accounts WHERE id IN (%s, %s) ORDER BY id FOR UPDATE",
            (body.from_account_id, body.to_account_id),
        ).fetchall()
        accounts = {row["id"]: row for row in rows}
        sender = accounts.get(body.from_account_id)
        receiver = accounts.get(body.to_account_id)

        # Rule 4: the same Idempotency-Key from the same user means a retry. Same body:
        # return the first transfer again and charge nothing. Other body: 409.
        # This comes before the business rules: a retry must not run them again (for
        # example, the balance is lower now, because the first transfer went through).
        # Two retries at the same moment have the same sending account, so the second
        # one waits for the lock above, and then finds the key saved by the first one.
        saved = conn.execute(
            "SELECT * FROM idempotency_keys WHERE user_id = %s AND key = %s",
            (user["id"], idempotency_key),
        ).fetchone()
        if saved is not None:
            if saved["request_hash"] != request_hash(body):
                raise ApiError(
                    409,
                    "IDEMPOTENCY_KEY_REUSED",
                    "This Idempotency-Key was used for another transfer.",
                )
            first_transfer = conn.execute(
                "SELECT * FROM transactions WHERE id = %s", (saved["transaction_id"],)
            ).fetchone()
            return transaction_response(first_transfer)

        # Rule 5: the caller must own the sending account. Someone else's account
        # gets the same 404 as an account that does not exist.
        if sender is None or sender["user_id"] != user["id"]:
            raise ApiError(404, "NOT_FOUND", "Sending account not found.")
        if receiver is None:
            raise ApiError(404, "NOT_FOUND", "Receiving account not found.")

        # Rule 6
        # PLANTED BUG B03: the same-account check is missing.
        if bugs.B03_SAME_ACCOUNT_ALLOWED:
            is_same_account = False
        else:
            is_same_account = sender["id"] == receiver["id"]
        if is_same_account:
            raise ApiError(422, "SAME_ACCOUNT", "Cannot transfer to the same account.")

        # Rule 7
        if sender["currency"] != receiver["currency"]:
            raise ApiError(422, "CURRENCY_MISMATCH", "Both accounts must have the same currency.")

        # Rule 8
        if sender["status"] == "frozen":
            raise ApiError(422, "ACCOUNT_FROZEN", "The sending account is frozen.")
        if receiver["status"] == "frozen":
            raise ApiError(422, "ACCOUNT_FROZEN", "The receiving account is frozen.")

        # Rule 9: no overdraft.
        # PLANTED BUG B01: the overdraft check is off by one cent.
        if bugs.B01_OVERDRAFT_OFF_BY_ONE:
            has_enough = sender["balance_cents"] + 1 >= amount_cents
        else:
            has_enough = sender["balance_cents"] >= amount_cents
        if not has_enough:
            raise ApiError(
                422, "INSUFFICIENT_FUNDS", "The account balance is too low for this transfer."
            )

        # Rule 10: what this account already sent today (UTC), plus this transfer,
        # may not go over the daily limit. Deposits and money received do not count.
        sent_today = conn.execute(
            """
            SELECT coalesce(sum(amount_cents), 0) AS cents FROM transactions
            WHERE type = 'transfer' AND from_account_id = %s
              AND created_at >= date_trunc('day', now(), 'UTC')
            """,
            (sender["id"],),
        ).fetchone()["cents"]
        # PLANTED BUG B02: only what was already sent is checked, not this transfer too.
        if bugs.B02_DAILY_LIMIT_IGNORES_CURRENT:
            over_limit = sent_today > DAILY_LIMIT_CENTS
        else:
            over_limit = sent_today + amount_cents > DAILY_LIMIT_CENTS
        if over_limit:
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
        # PLANTED BUG B13: the credit row is not written (the balances are still updated).
        if bugs.B13_CREDIT_LEDGER_ROW_MISSING:
            pass
        else:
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
        # Save the key, so a retry finds this transfer (rule 4).
        # The primary key (user_id, key) is the last safety net: if the same key arrives
        # at the same moment with a different sending account, the second insert fails,
        # and its whole transfer is rolled back.
        # PLANTED BUG B12: the key is not saved, so a retry is not recognized and charges again.
        if bugs.B12_IDEMPOTENCY_KEY_NOT_SAVED:
            pass
        else:
            try:
                conn.execute(
                    """
                    INSERT INTO idempotency_keys (user_id, key, request_hash, transaction_id)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (user["id"], idempotency_key, request_hash(body), transaction["id"]),
                )
            except psycopg.errors.UniqueViolation:
                raise ApiError(
                    409,
                    "IDEMPOTENCY_KEY_REUSED",
                    "This Idempotency-Key was used for another transfer.",
                ) from None
    # PLANTED BUG B05: a new transfer gets 200 instead of 201 Created.
    if bugs.B05_TRANSFER_RETURNS_200:
        response.status_code = 200
    return transaction_response(transaction)


@router.get("/transfers", response_model=TransferPage, responses=error_docs(400, 401, 403))
def list_transfers(
    request: Request,
    user: Annotated[dict, Depends(require_customer)],
    page: Page = 1,
    page_size: PageSize = 20,
):
    """Transfers the caller sent or received, newest first. Deposits are not listed."""
    # A transfer is the caller's if they own the sending or the receiving account.
    # Fixed SQL text; the user id goes in as a query parameter, %(user_id)s.
    where = """
        type = 'transfer'
        AND (from_account_id IN (SELECT id FROM accounts WHERE user_id = %(user_id)s)
             OR to_account_id IN (SELECT id FROM accounts WHERE user_id = %(user_id)s))
    """
    params = {"user_id": user["id"], "limit": page_size, "offset": (page - 1) * page_size}

    with get_connection() as conn:
        total = conn.execute(
            f"SELECT count(*) AS n FROM transactions WHERE {where}", params
        ).fetchone()
        rows = conn.execute(
            f"""
            SELECT * FROM transactions WHERE {where}
            ORDER BY created_at DESC, id
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            params,
        ).fetchall()
    return {
        "items": [transaction_response(row) for row in rows],
        "page": page,
        "page_size": page_size,
        "total": total["n"],
        "links": page_links(request, page, page_size, total["n"]),
    }


@router.get(
    "/transfers/{transfer_id}",
    response_model=TransactionResponse,
    responses=error_docs(400, 401, 404),
)
def get_transfer(transfer_id: uuid.UUID, user: Annotated[dict, Depends(get_current_user)]):
    """One transfer. The sender, the receiver and admins can see it; for anyone else, 404."""
    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT t.*, sender.user_id AS sender_user_id, receiver.user_id AS receiver_user_id
            FROM transactions t
            JOIN accounts sender ON sender.id = t.from_account_id
            JOIN accounts receiver ON receiver.id = t.to_account_id
            WHERE t.id = %s AND t.type = 'transfer'
            """,
            (transfer_id,),
        ).fetchone()
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Transfer not found.")
    parties = (row["sender_user_id"], row["receiver_user_id"])
    if user["role"] != "admin" and user["id"] not in parties:
        raise ApiError(404, "NOT_FOUND", "Transfer not found.")
    return transaction_response(row)
