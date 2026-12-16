"""Expected body of the transfer list. A single transfer is a Transaction (schemas/accounts.py)."""

from framework.schemas.accounts import Transaction
from framework.schemas.base import StrictModel
from framework.schemas.pagination import PageLinks


class TransferPage(StrictModel):
    items: list[Transaction]
    page: int
    page_size: int
    total: int
    links: PageLinks
