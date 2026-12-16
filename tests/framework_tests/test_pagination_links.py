"""Self-tests for the pagination link checker: it passes on right links and fails on each kind
of wrong link.

These use fake responses and a fake client, so they need no API. If the checker had a bug,
the history tests could pass when the API's links are wrong.
"""

import httpx
import pytest

from framework.pagination_links import (
    check_links_work_only_for_owner,
    check_page_links,
    items_from_all_pages,
)

PATH = "http://localhost:8000/accounts/abc/transactions"


def link(query):
    return f"{PATH}?{query}"


def page_response(sent_query, page, page_size, total, links, items=()):
    """A fake 200 response to GET PATH?sent_query, with this body."""
    url = link(sent_query) if sent_query else PATH
    body = {
        "items": list(items),
        "page": page,
        "page_size": page_size,
        "total": total,
        "links": links,
    }
    return httpx.Response(200, json=body, request=httpx.Request("GET", url))


# A correct middle page: page 2 of 3 (5 items, 2 per page), with a filter kept in every link.
SENT = "direction=in&page=2&page_size=2"
GOOD_LINKS = {
    "self": link("direction=in&page_size=2&page=2"),
    "next": link("direction=in&page_size=2&page=3"),
    "prev": link("direction=in&page_size=2&page=1"),
}


def test_passes_on_a_correct_middle_page():
    """A middle page with self, next and prev, each keeping the filter, passes."""
    check_page_links(page_response(SENT, page=2, page_size=2, total=5, links=GOOD_LINKS))


@pytest.mark.parametrize(
    ("sent", "page", "total", "links"),
    [
        ("", 1, 0, {"self": link("page=1"), "next": None, "prev": None}),
        ("", 1, 21, {"self": link("page=1"), "next": link("page=2"), "prev": None}),
        ("page=2", 2, 21, {"self": link("page=2"), "next": None, "prev": link("page=1")}),
        ("page=9", 9, 21, {"self": link("page=9"), "next": None, "prev": link("page=8")}),
    ],
    ids=["empty-list", "first-page", "last-page", "past-the-end"],
)
def test_passes_on_first_last_and_empty_pages(sent, page, total, links):
    """No prev on page 1 and no next on the last page (or past it) is correct."""
    check_page_links(page_response(sent, page=page, page_size=20, total=total, links=links))


@pytest.mark.parametrize(
    ("name", "bad_link"),
    [
        ("next", None),
        ("prev", None),
        ("next", link("direction=in&page_size=2&page=4")),
        ("self", link("direction=in&page_size=2&page=1")),
        ("next", link("page_size=2&page=3")),
        ("next", link("direction=out&page_size=2&page=3")),
        ("next", link("direction=in&page_size=2&page=3&sort=amount")),
        ("next", link("direction=in&page_size=2&page=3&page=3")),
        ("next", "http://evil.example/accounts/abc/transactions?direction=in&page_size=2&page=3"),
        (
            "next",
            "https://localhost:8000/accounts/abc/transactions?direction=in&page_size=2&page=3",
        ),
        ("next", "http://localhost:8000/transfers?direction=in&page_size=2&page=3"),
        ("next", "/accounts/abc/transactions?direction=in&page_size=2&page=3"),
    ],
    ids=[
        "next-missing",
        "prev-missing",
        "next-skips-a-page",
        "self-wrong-page",
        "filter-dropped",
        "filter-changed",
        "extra-parameter",
        "repeated-parameter",
        "other-host",
        "other-scheme",
        "other-path",
        "relative-url",
    ],
)
def test_fails_on_a_wrong_link(name, bad_link):
    """The checker fails when one link of a correct page is missing or wrong."""
    links = {**GOOD_LINKS, name: bad_link}

    with pytest.raises(AssertionError):
        check_page_links(page_response(SENT, page=2, page_size=2, total=5, links=links))


@pytest.mark.parametrize(
    ("page", "total", "links"),
    [
        (1, 5, {"self": link("page=1"), "next": link("page=2"), "prev": link("page=0")}),
        (3, 5, {"self": link("page=3"), "next": link("page=4"), "prev": link("page=2")}),
    ],
    ids=["prev-on-first-page", "next-on-last-page"],
)
def test_fails_on_a_link_that_should_not_be_there(page, total, links):
    """The first page must not have prev, and the last page must not have next."""
    with pytest.raises(AssertionError):
        check_page_links(
            page_response(f"page={page}", page=page, page_size=2, total=total, links=links)
        )


# --- Following the links, with a fake client ---


class FakeClient:
    """Answers GET requests from a dict: (url, token) -> response."""

    def __init__(self, answers):
        self.answers = answers

    def get(self, url, token):
        return self.answers[(url, token)]


def not_found(url):
    return httpx.Response(404, json={}, request=httpx.Request("GET", url))


def two_page_list():
    """Page 1 and page 2 of a list of 3 items, 2 per page, as the owner sees them."""
    first = page_response(
        "page_size=2",
        page=1,
        page_size=2,
        total=3,
        links={
            "self": link("page_size=2&page=1"),
            "next": link("page_size=2&page=2"),
            "prev": None,
        },
        items=[{"n": 1}, {"n": 2}],
    )
    second = page_response(
        "page_size=2&page=2",
        page=2,
        page_size=2,
        total=3,
        links={
            "self": link("page_size=2&page=2"),
            "next": None,
            "prev": link("page_size=2&page=1"),
        },
        items=[{"n": 3}],
    )
    return first, second


def test_following_passes_when_only_the_owner_can_open_the_links():
    """Owner gets 200 on self and next, another customer gets 404: the check passes."""
    first, second = two_page_list()
    self_url, next_url = first.json()["links"]["self"], first.json()["links"]["next"]
    client = FakeClient(
        {
            (self_url, "owner"): first,
            (next_url, "owner"): second,
            (self_url, "other"): not_found(self_url),
            (next_url, "other"): not_found(next_url),
        }
    )

    check_links_work_only_for_owner(client, first, "owner", "other")


def test_following_fails_when_another_customer_can_open_a_link():
    """If another customer gets 200 on the next link, the check fails."""
    first, second = two_page_list()
    self_url, next_url = first.json()["links"]["self"], first.json()["links"]["next"]
    client = FakeClient(
        {
            (self_url, "owner"): first,
            (next_url, "owner"): second,
            (self_url, "other"): not_found(self_url),
            (next_url, "other"): second,
        }
    )

    with pytest.raises(AssertionError):
        check_links_work_only_for_owner(client, first, "owner", "other")


def test_items_from_all_pages_follows_next_to_the_end():
    """items_from_all_pages returns the items of page 1 and page 2, in order."""
    first, second = two_page_list()
    client = FakeClient({(first.json()["links"]["next"], "owner"): second})

    assert items_from_all_pages(client, "owner", first) == [{"n": 1}, {"n": 2}, {"n": 3}]


def test_items_from_all_pages_stops_when_next_never_ends():
    """A next link that points back to the same page fails instead of looping forever."""
    first, _ = two_page_list()
    client = FakeClient({(first.json()["links"]["next"], "owner"): first})

    with pytest.raises(AssertionError):
        items_from_all_pages(client, "owner", first, max_pages=5)
