"""Opens connections to PostgreSQL, and DbText, the type for text that goes into SQL."""

from typing import Annotated

import psycopg
from psycopg.rows import dict_row
from pydantic import AfterValidator

from app import config


def get_connection():
    """Open a new database connection. Use it in a `with` block:

        with get_connection() as conn:
            row = conn.execute("SELECT 1 AS one").fetchone()   # {"one": 1}

    When the block ends, the transaction is committed (or rolled back if there
    was an error) and the connection is closed. Rows come back as dicts.
    """
    return psycopg.connect(config.DATABASE_URL, row_factory=dict_row)


def no_nul(text):
    """Refuse text with the NUL character (\\u0000). PostgreSQL cannot store it in a text
    column or use it in a query: psycopg raises an error, and the API answered 500."""
    if "\x00" in text:
        raise ValueError("must not contain the NUL character (\\u0000)")
    return text


# Use DbText instead of str for every text field from the client that is saved or searched
# in the database. Text with NUL in it then gets 400 VALIDATION_ERROR.
# Example: full_name: DbText = Field(min_length=1, max_length=100)
DbText = Annotated[str, AfterValidator(no_nul)]
