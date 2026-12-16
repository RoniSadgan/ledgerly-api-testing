"""Paging: the page and page_size parameters of every list, and the next/prev/self links
of the transfer list and the transaction history.

Example, for page 2 of 3 with page_size=20 and a filter:

    "links": {
        "self": "http://localhost:8000/accounts/.../transactions?direction=in&page=2",
        "next": "http://localhost:8000/accounts/.../transactions?direction=in&page=3",
        "prev": "http://localhost:8000/accounts/.../transactions?direction=in&page=1"
    }
"""

from typing import Annotated

from fastapi import Query
from pydantic import BaseModel

# The highest page number. Without a limit, a page like 10**18 made the OFFSET in the SQL
# too big for PostgreSQL, and the API answered 500. With 100 items per page, 10,000 pages
# are a million items, far more than any list here.
MAX_PAGE = 10_000

# Use these as the type of the page and page_size parameters of a list endpoint.
# Outside these ranges the API answers 400 VALIDATION_ERROR.
Page = Annotated[int, Query(ge=1, le=MAX_PAGE)]
PageSize = Annotated[int, Query(ge=1, le=100)]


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
