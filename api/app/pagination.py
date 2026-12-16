"""The next/prev/self links of a paginated list (the transfer list and the transaction history).

Example, for page 2 of 3 with page_size=20 and a filter:

    "links": {
        "self": "http://localhost:8000/accounts/.../transactions?direction=in&page=2",
        "next": "http://localhost:8000/accounts/.../transactions?direction=in&page=3",
        "prev": "http://localhost:8000/accounts/.../transactions?direction=in&page=1"
    }
"""

from pydantic import BaseModel


class PageLinks(BaseModel):
    self: str
    next: str | None
    prev: str | None


def page_links(request, page, page_size, total):
    """Build the links from the URL of this request.

    Each link is the same URL with only `page` changed, so the filters, the sort and
    the page_size the client sent are kept. next is None on the last page (and past it);
    prev is None on page 1.
    """
    url = request.url
    has_next = page * page_size < total
    return {
        "self": str(url.include_query_params(page=page)),
        "next": str(url.include_query_params(page=page + 1)) if has_next else None,
        "prev": str(url.include_query_params(page=page - 1)) if page > 1 else None,
    }
