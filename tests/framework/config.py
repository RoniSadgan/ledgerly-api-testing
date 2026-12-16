"""Settings for the test framework, read from environment variables.

The defaults match a local `docker compose up`.
"""

import os

# Where the API under test runs.
BASE_URL = os.getenv("BASE_URL", "http://localhost:8000")
