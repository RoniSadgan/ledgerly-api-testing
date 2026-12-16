"""Paging of the transaction history: page, page_size, total, and the edges.

Every page read with read_history also has its next/prev/self links checked.
"""

import pytest

from framework.assertions import assert_error
from framework.pagination_links import items_from_all_pages

pytestmark = pytest.mark.api


def amounts(page):
    return [item.amount for item in page.items]


def test_new_account_has_an_empty_history(read_history, factory, user):
    """A new account: no items, total 0, page 1, page_size 20 (the defaults), no next or prev."""
    account = factory.account(user)

    page = read_history(user.access_token, account["id"])

    assert page.items == []
    assert (page.page, page.page_size, page.total) == (1, 20, 0)
    assert (page.links.next, page.links.prev) == (None, None)


def test_default_page_size_is_20(read_history, deposit, factory, user):
    """With 21 transactions and no page_size, page 1 has 20 and page 2 has the oldest one."""
    account = factory.account(user)
    oldest = deposit(account, "1.00")
    for _ in range(20):
        deposit(account, "2.00")

    first = read_history(user.access_token, account["id"])
    second = read_history(user.access_token, account["id"], page=2)

    assert len(first.items) == 20
    assert [str(item.id) for item in second.items] == [oldest["id"]]
    assert first.total == second.total == 21


def test_pages_split_the_history_newest_first(read_history, deposit, factory, user):
    """5 transactions, page_size 2: pages of 2, 2 and 1, newest first; total is 5 on each."""
    account = factory.account(user)
    for amount in ["1.00", "2.00", "3.00", "4.00", "5.00"]:
        deposit(account, amount)

    pages = [read_history(user.access_token, account["id"], page=n, page_size=2) for n in [1, 2, 3]]

    assert [amounts(page) for page in pages] == [
        ["5.00", "4.00"],
        ["3.00", "2.00"],
        ["1.00"],
    ]
    assert [page.total for page in pages] == [5, 5, 5]


def test_following_next_returns_every_item_once(accounts_client, deposit, factory, user):
    """Following next from page 1 to the end gives every item once: none skipped or repeated."""
    account = factory.account(user)
    created = [deposit(account, f"{n}.00")["id"] for n in range(1, 8)]
    first = accounts_client.history(user.access_token, account["id"], page_size=3)

    items = items_from_all_pages(accounts_client, user.access_token, first)

    assert [item["id"] for item in items] == list(reversed(created))


def test_exactly_full_last_page_has_no_next(read_history, deposit, factory, user):
    """Boundary: 4 items with page_size 2. Page 2 is full and is the last page, so no next link."""
    account = factory.account(user)
    for amount in ["1.00", "2.00", "3.00", "4.00"]:
        deposit(account, amount)

    page = read_history(user.access_token, account["id"], page=2, page_size=2)

    assert amounts(page) == ["2.00", "1.00"]
    assert page.links.next is None


def test_page_after_the_last_is_empty(read_history, deposit, factory, user):
    """A page past the end returns 200, no items, the real total, and a prev link."""
    account = factory.account(user)
    deposit(account, "1.00")

    page = read_history(user.access_token, account["id"], page=5)

    assert page.items == []
    assert page.total == 1
    assert page.links.prev is not None


@pytest.mark.parametrize("page_size", [1, 100], ids=["min-1", "max-100"])
def test_page_size_limits_are_accepted(read_history, deposit, factory, user, page_size):
    """Boundary: page_size 1 and 100 are accepted and used."""
    account = factory.account(user)
    deposit(account, "1.00")
    deposit(account, "2.00")

    page = read_history(user.access_token, account["id"], page_size=page_size)

    assert page.page_size == page_size
    assert len(page.items) == min(page_size, 2)


def test_last_allowed_page_is_accepted(read_history, factory, user):
    """Boundary: page 10,000 (the maximum) is accepted and is an empty page past the end."""
    account = factory.account(user)

    page = read_history(user.access_token, account["id"], page=10_000)

    assert page.page == 10_000
    assert page.items == []


@pytest.mark.parametrize(
    "params",
    [
        {"page": 0},
        {"page": -1},
        {"page": 10_001},
        {"page_size": 0},
        {"page_size": 101},
        {"page": "two"},
        {"page_size": "1.5"},
    ],
    ids=[
        "page-0",
        "page-negative",
        "page-over-max-10000",
        "page-size-0",
        "page-size-101",
        "page-text",
        "page-size-decimal",
    ],
)
def test_bad_paging_is_rejected(accounts_client, factory, user, params):
    """Boundary: page must be 1 to 10,000 and page_size 1 to 100, whole numbers; otherwise 400."""
    account = factory.account(user)

    response = accounts_client.history(user.access_token, account["id"], **params)

    assert_error(response, 400, "VALIDATION_ERROR")
