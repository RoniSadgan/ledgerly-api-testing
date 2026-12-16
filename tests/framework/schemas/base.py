"""The base class for every response schema in the test framework."""

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    """A response model that fails on any field it does not list.

    So if the API starts sending something extra (for example a password hash),
    the schema check fails.
    """

    model_config = ConfigDict(extra="forbid")
