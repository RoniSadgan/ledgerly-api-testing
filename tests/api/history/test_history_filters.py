"""Filters of the transaction history: direction, from_date/to_date, min_amount/max_amount.

Most tests use one account with three transactions:
a deposit of 100.00 (in), a transfer of 10.00 sent (out) and a transfer of 3.00 received (in).
"""

from datetime import datetime, timedelta

import pytest

from framework.assertions import assert_error

pytestmark = pytest.mark.api


def amounts(page):
    return [item.amount for item in page.items]


@pytest.fixture
def account_with_three(factory, transfers_client, deposit, user, other_user):
    """The user's account with: deposit 100.00, sent 10.00, received 3.00 (oldest first)."""
    mine = factory.account(user)
    theirs = factory.funded_account(other_user, "50.00")
    deposited = deposit(mine, "100.00")
    sent = transfers_client.create(user.access_token, mine["id"], theirs["id"], "10.00")
    received = transfers_client.create(other_user.access_token, theirs["id"], mine["id"], "3.00")
    assert (sent.status_code, received.status_code) == (201, 201)
    return {"account": mine, "deposit": deposited}


@pytest.mark.parametrize(
    ("direction", "expected"),
    [
        (None, ["3.00", "10.00", "100.00"]),
        ("in", ["3.00", "100.00"]),
        ("out", ["10.00"]),
    ],
    ids=["no-filter-all", "in-deposits-and-received", "out-sent-only"],
)
def test_direction_filter(read_history, account_with_three, user, direction, expected):
    """in = deposits and transfers received; out = transfers sent; no filter = all of them."""
    params = {} if direction is None else {"direction": direction}

    page = read_history(user.access_token, account_with_three["account"]["id"], **params)

    assert amounts(page) == expected
    assert page.total == len(expected)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"min_amount": "10.00"}, ["10.00", "100.00"]),
        ({"min_amount": "10.01"}, ["100.00"]),
        ({"max_amount": "10.00"}, ["3.00", "10.00"]),
        ({"max_amount": "9.99"}, ["3.00"]),
        ({"min_amount": "10.00", "max_amount": "10.00"}, ["10.00"]),
        ({"min_amount": "3", "max_amount": "99.99"}, ["3.00", "10.00"]),
    ],
    ids=[
        "min-is-included",
        "min-one-cent-above",
        "max-is-included",
        "max-one-cent-below",
        "min-equals-max",
        "whole-number-amounts",
    ],
)
def test_amount_filters(read_history, account_with_three, user, params, expected):
    """Boundaries: min_amount and max_amount are both included; one cent off excludes the item."""
    page = read_history(user.access_token, account_with_three["account"]["id"], **params)

    assert amounts(page) == expected
    assert page.total == len(expected)


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"from_date": "today"}, ["3.00", "10.00"]),
        ({"to_date": "yesterday"}, ["100.00"]),
        ({"from_date": "yesterday", "to_date": "yesterday"}, ["100.00"]),
        ({"from_date": "today", "to_date": "today"}, ["3.00", "10.00"]),
        ({"from_date": "yesterday", "to_date": "today"}, ["3.00", "10.00", "100.00"]),
        ({"from_date": "tomorrow"}, []),
    ],
    ids=[
        "from-today",
        "to-yesterday",
        "one-day-yesterday",
        "one-day-today",
        "both-days",
        "from-tomorrow",
    ],
)
def test_date_filters(read_history, db, account_with_three, user, params, expected):
    """Boundaries: from_date and to_date are UTC days, both included.

    The deposit is moved back one day in the database, so the account has
    transactions on two different days.
    """
    deposited = account_with_three["deposit"]
    db.force_transaction_to_yesterday(deposited["id"])
    # "Today" is the UTC day the API gave the transactions, not the clock of this machine.
    today = datetime.fromisoformat(deposited["created_at"]).date()
    days = {
        "yesterday": today - timedelta(days=1),
        "today": today,
        "tomorrow": today + timedelta(days=1),
    }
    dated = {name: days[value].isoformat() for name, value in params.items()}

    page = read_history(user.access_token, account_with_three["account"]["id"], **dated)

    assert amounts(page) == expected
    assert page.total == len(expected)


def test_filters_combine(read_history, account_with_three, user):
    """direction=in with min_amount=5.00 returns only items that match both: the deposit."""
    page = read_history(
        user.access_token,
        account_with_three["account"]["id"],
        direction="in",
        min_amount="5.00",
    )

    assert amounts(page) == ["100.00"]
    assert page.total == 1


def test_filter_that_matches_nothing(read_history, account_with_three, user):
    """A filter with no matches returns 200, no items and total 0."""
    page = read_history(
        user.access_token, account_with_three["account"]["id"], direction="out", min_amount="11.00"
    )

    assert page.items == []
    assert page.total == 0


def test_total_counts_filtered_items_on_every_page(read_history, deposit, factory, user):
    """total is the number of items that match the filter, not the page size or all items."""
    account = factory.account(user)
    for amount in ["1.00", "20.00", "2.00", "30.00", "40.00"]:
        deposit(account, amount)

    first = read_history(user.access_token, account["id"], min_amount="10.00", page_size=2)
    second = read_history(user.access_token, account["id"], min_amount="10.00", page_size=2, page=2)

    assert amounts(first) + amounts(second) == ["40.00", "30.00", "20.00"]
    assert first.total == second.total == 3


def test_history_has_only_this_accounts_transactions(read_history, deposit, factory, user):
    """The user's EUR deposit does not show in the history of their USD account."""
    usd = factory.account(user, "USD")
    eur = factory.account(user, "EUR")
    usd_deposit = deposit(usd, "1.00")
    deposit(eur, "2.00")

    page = read_history(user.access_token, usd["id"])

    assert [str(item.id) for item in page.items] == [usd_deposit["id"]]


@pytest.mark.parametrize(
    "params",
    [
        {"direction": "sideways"},
        {"direction": "IN"},
        {"from_date": "2026-02-30"},
        {"from_date": "16/12/2026"},
        {"to_date": "yesterday"},
        {"min_amount": "1.005"},
        {"min_amount": "0"},
        {"max_amount": "-1.00"},
        {"max_amount": "ten"},
        {"min_amount": "1000000.01"},
        {"from_date": "2026-12-02", "to_date": "2026-12-01"},
        {"min_amount": "5.01", "max_amount": "5.00"},
    ],
    ids=[
        "direction-unknown",
        "direction-upper-case",
        "date-does-not-exist",
        "date-wrong-format",
        "date-word",
        "amount-3-decimals",
        "amount-zero",
        "amount-negative",
        "amount-text",
        "amount-over-max",
        "from-date-after-to-date",
        "min-over-max",
    ],
)
def test_bad_filter_values_are_rejected(accounts_client, factory, user, params):
    """Every bad filter value, and a range whose start is after its end, gives 400."""
    account = factory.account(user)

    response = accounts_client.history(user.access_token, account["id"], **params)

    assert_error(response, 400, "VALIDATION_ERROR")
