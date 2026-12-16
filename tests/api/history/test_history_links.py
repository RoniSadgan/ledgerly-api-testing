"""The next/prev/self links of the history, checked with the pagination link checker
(framework/pagination_links.py). The transfer list's links are tested in test_list_transfers.py.

read_history already checks the links of every history page. These tests look at the links on
purpose: with every filter and the sort set, and by following them as different users.
"""

import pytest

from framework.pagination_links import check_links_work_only_for_owner, check_page_links

pytestmark = pytest.mark.api

# Every history filter and the sort, all matching the five deposits made below.
ALL_PARAMS = {
    "direction": "in",
    "min_amount": "1.00",
    "max_amount": "50.00",
    "from_date": "2020-01-01",
    "to_date": "2100-12-31",
    "sort": "-amount",
    "page_size": 2,
}


@pytest.fixture
def account_with_five(factory, deposit, user):
    account = factory.account(user)
    for amount in ["1.00", "2.00", "3.00", "4.00", "5.00"]:
        deposit(account, amount)
    return account


@pytest.mark.parametrize("page", [1, 2, 3], ids=["first", "middle", "last"])
def test_links_keep_every_filter_and_the_sort(accounts_client, account_with_five, user, page):
    """On the first, a middle and the last page, every link keeps all filters and the sort."""
    response = accounts_client.history(
        user.access_token, account_with_five["id"], **ALL_PARAMS, page=page
    )

    assert response.status_code == 200
    assert response.json()["total"] == 5
    check_page_links(response)


def test_following_the_links_gives_the_next_and_previous_page(
    accounts_client, account_with_five, user
):
    """Following next from page 2 gives page 3, and prev from page 2 gives page 1."""
    page_2 = accounts_client.history(
        user.access_token, account_with_five["id"], **ALL_PARAMS, page=2
    )
    links = page_2.json()["links"]

    page_3 = accounts_client.get(links["next"], token=user.access_token).json()
    page_1 = accounts_client.get(links["prev"], token=user.access_token).json()

    assert [item["amount"] for item in page_3["items"]] == ["1.00"]
    assert [item["amount"] for item in page_1["items"]] == ["5.00", "4.00"]


def test_links_open_only_for_the_owner(accounts_client, account_with_five, user, other_user):
    """Every link of a middle page works for the owner and gives 404 to another customer."""
    response = accounts_client.history(
        user.access_token, account_with_five["id"], **ALL_PARAMS, page=2
    )

    check_links_work_only_for_owner(
        accounts_client, response, user.access_token, other_user.access_token
    )


def test_admin_can_follow_the_links(accounts_client, account_with_five, admin, user):
    """The links the admin gets for a customer's history work for the admin."""
    response = accounts_client.history(admin.access_token, account_with_five["id"], page_size=2)

    next_page = accounts_client.get(response.json()["links"]["next"], token=admin.access_token)

    assert next_page.status_code == 200
    check_page_links(next_page)
