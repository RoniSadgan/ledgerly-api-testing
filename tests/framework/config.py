"""Settings for the test framework, read from environment variables.

Locally, the values come from the same .env file that docker compose uses.
In CI there is no .env file; the variables are set by the workflow.
load_dotenv never overwrites a variable that is already set.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parents[2] / ".env")

# Where the API under test runs.
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")

# The tests connect to PostgreSQL from outside Docker, so the host is localhost.
DATABASE_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql://{user}:{password}@localhost:{port}/{db}".format(
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        port=os.getenv("POSTGRES_PORT", "5432"),
        db=os.environ["POSTGRES_DB"],
    ),
)

# The key the API signs access tokens with. The JWT security tests use it to build tokens
# that are signed correctly but wrong in one other way (for example, expired).
JWT_SECRET = os.environ["JWT_SECRET"]

# The admin user that the API creates at startup.
ADMIN_EMAIL = os.environ["ADMIN_EMAIL"]
ADMIN_PASSWORD = os.environ["ADMIN_PASSWORD"]
