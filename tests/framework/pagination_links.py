"""Checks the next/prev/self links of a paginated response (plan, section 3.3).

Used by the transaction history and transfer list tests. Its own tests are in
tests/framework_tests/test_pagination_links.py.

    response = accounts_client.history(token, account_id, page=2, page_size=5, sort="amount")
    check_page_links(response)

The expected links are worked out from the request the test sent (response.request):
the same host and path, the same query parameters, and only `page` changed.
"""

from urllib.parse import parse_qs, urlsplit


def check_page_links(response):
    """Fail (AssertionError) if a link of this page is missing, should not be there, or is wrong."""
    body = response.json()
    page, page_size, total = body["page"], body["page_size"], body["total"]
    links = body["links"]

    # Which links must be there: no prev on page 1, no next on the last page (or past it).
    if page == 1:
        assert links["prev"] is None, f"page 1 has a prev link: {links['prev']}"
    else:
        assert links["prev"] is not None, f"page {page} has no prev link"
    if page * page_size >= total:
        assert links["next"] is None, f"the last page ({page}) has a next link: {links['next']}"
    else:
        assert links["next"] is not None, f"page {page} of {total} items has no next link"

    expected_page = {"self": page, "next": page + 1, "prev": page - 1}
    for name, url in links.items():
        if url is not None:
            check_link(name, url, response.request.url, expected_page[name])


def check_link(name, link, sent_url, expected_page):
    """One link: same scheme, host and path as the request; same query, with the new page."""
    sent = urlsplit(str(sent_url))
    got = urlsplit(link)
    # A relative or broken URL has no scheme or host, so this also checks it is well formed.
    assert (got.scheme, got.netloc) == (sent.scheme, sent.netloc), (
        f"{name} link is not on the API's host {sent.netloc}: {link}"
    )
    assert got.path == sent.path, f"{name} link has path {got.path}, expected {sent.path}"

    got_params = parse_qs(got.query, keep_blank_values=True)
    assert all(len(values) == 1 for values in got_params.values()), (
        f"{name} link repeats a query parameter: {link}"
    )
    sent_params = parse_qs(sent.query, keep_blank_values=True)
    expected = {key: values[0] for key, values in sent_params.items()}
    expected["page"] = str(expected_page)
    got_single = {key: values[0] for key, values in got_params.items()}
    assert got_single == expected, f"{name} link has query {got_single}, expected {expected}"


def check_links_work_only_for_owner(client, response, owner_token, other_token):
    """Follow every link of a history page: the owner gets a correct page, another customer 404.

    client: any framework client (they all have .get(url, token=...)).
    """
    for name, url in response.json()["links"].items():
        if url is None:
            continue
        as_owner = client.get(url, token=owner_token)
        assert as_owner.status_code == 200, f"{name} link gave {as_owner.status_code} to the owner"
        check_page_links(as_owner)
        as_other = client.get(url, token=other_token)
        assert as_other.status_code == 404, (
            f"{name} link gave {as_other.status_code} to another customer, expected 404"
        )


def items_from_all_pages(client, token, first_response, max_pages=50):
    """Follow the next links from the first page to the last; return the items of all pages.

    max_pages: stop with a failure instead of looping forever if next never ends.
    """
    response = first_response
    items = []
    for _ in range(max_pages):
        assert response.status_code == 200, f"a page gave {response.status_code}: {response.text}"
        body = response.json()
        items.extend(body["items"])
        if body["links"]["next"] is None:
            return items
        response = client.get(body["links"]["next"], token=token)
    raise AssertionError(f"still a next link after {max_pages} pages")
