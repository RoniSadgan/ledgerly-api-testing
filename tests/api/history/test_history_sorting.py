"""Sorting of the transaction history: sort=created_at, -created_at (default), amount, -amount.

SQL injection through sort is tested with the security tests.
"""

import pytest

from framework.assertions import assert_error
from framework.pagination_links import items_from_all_pages

pytestmark = pytest.mark.api

# Deposited in this order, so the time order and the amount order are different.
AMOUNTS = ["5.00", "1.00", "9.00", "3.00"]


def amounts(page):
    return [item.amount for item in page.items]


@pytest.fixture
def account_with_four(factory, deposit, user):
    account = factory.account(user)
    for amount in AMOUNTS:
        deposit(account, amount)
    return account


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        (None, ["3.00", "9.00", "1.00", "5.00"]),
        ("-created_at", ["3.00", "9.00", "1.00", "5.00"]),
        ("created_at", ["5.00", "1.00", "9.00", "3.00"]),
        ("amount", ["1.00", "3.00", "5.00", "9.00"]),
        ("-amount", ["9.00", "5.00", "3.00", "1.00"]),
    ],
    ids=["default-newest-first", "newest-first", "oldest-first", "amount-up", "amount-down"],
)
def test_each_sort_order(read_history, account_with_four, user, sort, expected):
    """Each sort value orders the items as named; with no sort, newest first."""
    params = {} if sort is None else {"sort": sort}

    page = read_history(user.access_token, account_with_four["id"], **params)

    assert amounts(page) == expected


def test_sort_is_applied_before_paging(read_history, account_with_four, user):
    """sort=amount, page 2 of 2: the two largest amounts of all items (sorted before paging)."""
    page = read_history(
        user.access_token, account_with_four["id"], sort="amount", page_size=2, page=2
    )

    assert amounts(page) == ["5.00", "9.00"]


@pytest.mark.parametrize("sort", ["amount", "-amount"])
def test_equal_amounts_are_not_skipped_or_repeated_across_pages(
    accounts_client, deposit, factory, user, sort
):
    """Five items with the same amount, one per page: following next gives each one once."""
    account = factory.account(user)
    created = {deposit(account, "7.00")["id"] for _ in range(5)}
    first = accounts_client.history(user.access_token, account["id"], sort=sort, page_size=1)

    items = items_from_all_pages(accounts_client, user.access_token, first)

    assert len(items) == 5
    assert {item["id"] for item in items} == created


@pytest.mark.parametrize(
    "sort",
    ["price", "AMOUNT", "+amount", "amount,created_at", "created_at DESC", "id", ""],
    ids=["unknown", "upper-case", "plus-sign", "two-fields", "sql-words", "other-column", "empty"],
)
def test_unknown_sort_value_is_rejected(accounts_client, factory, user, sort):
    """Only the four listed sort values are allowed; anything else gives 400."""
    account = factory.account(user)

    response = accounts_client.history(user.access_token, account["id"], sort=sort)

    assert_error(response, 400, "VALIDATION_ERROR")
