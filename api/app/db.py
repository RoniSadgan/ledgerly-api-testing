"""Opens connections to PostgreSQL."""

import psycopg
from psycopg.rows import dict_row

from app import config


def get_connection():
    """Open a new database connection. Use it in a `with` block:

        with get_connection() as conn:
            row = conn.execute("SELECT 1 AS one").fetchone()   # {"one": 1}

    When the block ends, the transaction is committed (or rolled back if there
    was an error) and the connection is closed. Rows come back as dicts.
    """
    return psycopg.connect(config.DATABASE_URL, row_factory=dict_row)
