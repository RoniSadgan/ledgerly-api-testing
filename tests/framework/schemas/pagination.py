"""The links part of a paginated list: {"self": ..., "next": ..., "prev": ...}.

The schema only checks the types. Whether the links are right is checked by
framework/pagination_links.py.
"""

from framework.schemas.base import StrictModel


class PageLinks(StrictModel):
    self: str
    next: str | None
    prev: str | None
