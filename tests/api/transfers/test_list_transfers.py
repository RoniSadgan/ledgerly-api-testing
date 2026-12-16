"""GET /transfers and GET /transfers/{id}, as the sender or the receiver.

Who may NOT see a transfer is tested in tests/authz/test_transfer_access.py.
The links are checked with the pagination link checker (framework/pagination_links.py).
"""

import uuid

import pytest

from framework.assertions import assert_error
from framework.pagination_links import check_page_links
from framework.schemas.accounts import Transaction
from framework.schemas.transfers import TransferPage

pytestmark = pytest.mark.api


def ids_of(page):
    return [item.id for item in page.items]


def test_new_customer_has_an_empty_transfer_list(transfers_client, user):
    """A customer with no transfers gets an empty first page with total 0."""
    response = transfers_client.list(user.access_token)

    assert response.status_code == 200
    page = TransferPage.model_validate(response.json())
    assert page.items == []
    assert (page.page, page.page_size, page.total) == (1, 20, 0)


def test_list_shows_sent_and_received_transfers_newest_first(
    transfers_client, factory, user, other_user
):
    """The list has the transfers the customer sent and received, newest first."""
    mine = factory.funded_account(user, "100.00")
    theirs = factory.funded_account(other_user, "100.00")
    sent = transfers_client.create(user.access_token, mine["id"], theirs["id"], "1.00").json()
    received = transfers_client.create(
        other_user.access_token, theirs["id"], mine["id"], "2.00"
    ).json()

    page = TransferPage.model_validate(transfers_client.list(user.access_token).json())

    assert [str(i) for i in ids_of(page)] == [received["id"], sent["id"]]
    assert page.total == 2


def test_list_does_not_show_deposits(transfers_client, factory, user):
    """Deposits are transactions, but not transfers: the list stays empty."""
    factory.funded_account(user, "100.00")

    page = TransferPage.model_validate(transfers_client.list(user.access_token).json())

    assert page.items == []
    assert page.total == 0


def test_list_pages_split_the_transfers(transfers_client, factory, user, other_user):
    """With 3 transfers and page_size 2: page 1 has 2, page 2 has 1, total is 3 on both."""
    sender = factory.funded_account(user, "100.00")
    receiver = factory.account(other_user)
    for amount in ["1.00", "2.00", "3.00"]:
        transfers_client.create(user.access_token, sender["id"], receiver["id"], amount)

    first = TransferPage.model_validate(
        transfers_client.list(user.access_token, page=1, page_size=2).json()
    )
    second = TransferPage.model_validate(
        transfers_client.list(user.access_token, page=2, page_size=2).json()
    )

    assert [item.amount for item in first.items] == ["3.00", "2.00"]
    assert [item.amount for item in second.items] == ["1.00"]
    assert first.total == second.total == 3


def test_page_after_the_last_is_empty(transfers_client, factory, user, other_user):
    """Asking for a page past the end returns 200 with no items, and the real total."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    transfers_client.create(user.access_token, sender["id"], receiver["id"], "1.00")

    response = transfers_client.list(user.access_token, page=5)

    assert response.status_code == 200
    page = TransferPage.model_validate(response.json())
    assert page.items == []
    assert page.total == 1


@pytest.mark.parametrize(
    "params",
    [{"page": 0}, {"page": 10_001}, {"page_size": 0}, {"page_size": 101}, {"page": "one"}],
    ids=["page-0", "page-over-max-10000", "page-size-0", "page-size-101", "page-not-a-number"],
)
def test_list_rejects_bad_paging(transfers_client, user, params):
    """Boundary: page must be 1 to 10,000, page_size 1 to 100; otherwise 400."""
    response = transfers_client.list(user.access_token, **params)

    assert_error(response, 400, "VALIDATION_ERROR")


def test_page_size_of_100_is_accepted(transfers_client, user):
    """Boundary: page_size 100 (the maximum) is accepted."""
    response = transfers_client.list(user.access_token, page_size=100)

    assert response.status_code == 200
    assert response.json()["page_size"] == 100


# --- Links ---


@pytest.fixture
def three_transfers(factory, transfers_client, user, other_user):
    """The user sends three transfers (1.00, 2.00, 3.00) to the other user."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    for amount in ["1.00", "2.00", "3.00"]:
        response = transfers_client.create(user.access_token, sender["id"], receiver["id"], amount)
        assert response.status_code == 201, response.text


@pytest.mark.parametrize("page", [1, 2, 3], ids=["first", "middle", "last"])
def test_list_links(transfers_client, three_transfers, user, page):
    """The list has correct self/next/prev links on the first, a middle and the last page."""
    response = transfers_client.list(user.access_token, page=page, page_size=1)

    assert response.status_code == 200
    check_page_links(response)


def test_following_next_gives_the_next_page(transfers_client, three_transfers, user):
    """Following next from page 1 gives page 2 with the oldest transfer."""
    first = transfers_client.list(user.access_token, page_size=2).json()

    second = transfers_client.get(first["links"]["next"], token=user.access_token).json()

    assert second["page"] == 2
    assert [item["amount"] for item in second["items"]] == ["1.00"]


def test_next_link_does_not_carry_the_user(transfers_client, factory, three_transfers, user):
    """A customer with no transfers who opens the user's next link gets their own empty list."""
    next_link = transfers_client.list(user.access_token, page_size=2).json()["links"]["next"]
    stranger = factory.user()

    response = transfers_client.get(next_link, token=stranger.access_token)

    assert response.status_code == 200
    page = TransferPage.model_validate(response.json())
    assert page.items == []
    assert page.total == 0


# --- One transfer ---


@pytest.mark.parametrize("reader", ["sender", "receiver"])
def test_sender_and_receiver_can_read_the_transfer(
    transfers_client, factory, user, other_user, reader
):
    """GET /transfers/{id} works for both sides and returns the same transfer as POST."""
    sender = factory.funded_account(user, "10.00")
    receiver = factory.account(other_user)
    created = transfers_client.create(
        user.access_token, sender["id"], receiver["id"], "4.20", description="Lunch"
    ).json()
    token = user.access_token if reader == "sender" else other_user.access_token

    response = transfers_client.get_one(token, created["id"])

    assert response.status_code == 200
    Transaction.model_validate(response.json())
    assert response.json() == created


def test_unknown_transfer_returns_404(transfers_client, user):
    """A transfer id that does not exist returns 404."""
    response = transfers_client.get_one(user.access_token, uuid.uuid4())

    assert_error(response, 404, "NOT_FOUND")


def test_deposit_id_is_not_a_transfer(transfers_client, admin_client, factory, admin, user):
    """The id of a deposit returns 404 on /transfers/{id}, even for the account owner."""
    account = factory.account(user)
    deposit = admin_client.deposit(admin.access_token, account["id"], "5.00").json()

    response = transfers_client.get_one(user.access_token, deposit["id"])

    assert_error(response, 404, "NOT_FOUND")


def test_transfer_id_that_is_not_a_uuid_returns_400(transfers_client, user):
    """GET /transfers/abc returns 400, not 404 or 500."""
    response = transfers_client.get_one(user.access_token, "abc")

    assert_error(response, 400, "VALIDATION_ERROR")
