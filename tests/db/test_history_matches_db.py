"""SQL checks of the transaction history: what the API lists is exactly what the database has."""

import pytest

from framework.pagination_links import items_from_all_pages

pytestmark = pytest.mark.db


@pytest.fixture
def busy_account(factory, transfers_client, admin_client, admin, user, other_user):
    """An account with 3 deposits, 2 transfers sent and 2 received."""
    mine = factory.account(user)
    theirs = factory.funded_account(other_user, "100.00")
    for amount in ["10.00", "20.00", "30.00"]:
        admin_client.deposit(admin.access_token, mine["id"], amount)
    for amount in ["1.00", "2.00"]:
        transfers_client.create(user.access_token, mine["id"], theirs["id"], amount)
        transfers_client.create(other_user.access_token, theirs["id"], mine["id"], amount)
    return mine


def test_all_pages_together_are_the_accounts_rows(accounts_client, db, busy_account, user):
    """Following next to the end lists every transactions row of the account once, and no other."""
    first = accounts_client.history(user.access_token, busy_account["id"], page_size=3)

    items = items_from_all_pages(accounts_client, user.access_token, first)

    rows = db.get_transactions(busy_account["id"])
    assert sorted(item["id"] for item in items) == sorted(str(row["id"]) for row in rows)
    assert first.json()["total"] == len(rows) == 7


@pytest.mark.parametrize(("direction", "ledger"), [("in", "credit"), ("out", "debit")])
def test_direction_total_matches_the_ledger(
    accounts_client, db, busy_account, user, direction, ledger
):
    """total for direction=in is the number of credit rows; for out, the number of debit rows."""
    response = accounts_client.history(user.access_token, busy_account["id"], direction=direction)

    entries = db.get_ledger_entries(busy_account["id"])
    assert response.json()["total"] == sum(1 for e in entries if e["direction"] == ledger)
