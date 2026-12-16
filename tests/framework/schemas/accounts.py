"""Expected bodies of account and transaction responses, and of the transaction history."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field

from framework.schemas.base import StrictModel
from framework.schemas.pagination import PageLinks

Currency = Literal["USD", "EUR", "ILS"]

# A money amount: digits, a dot and exactly 2 decimals, like "10.50".
Amount = Annotated[str, Field(pattern=r"^[0-9]+\.[0-9]{2}$")]


class Account(StrictModel):
    id: uuid.UUID
    user_id: uuid.UUID
    currency: Currency
    balance: Amount
    status: Literal["active", "frozen"]
    created_at: datetime


class Transaction(StrictModel):
    id: uuid.UUID
    type: Literal["deposit", "transfer"]
    from_account_id: uuid.UUID | None
    to_account_id: uuid.UUID
    amount: Amount
    currency: Currency
    description: str | None
    created_at: datetime


class TransactionPage(StrictModel):
    items: list[Transaction]
    page: int
    page_size: int
    total: int
    links: PageLinks
