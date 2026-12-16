"""Settings for the unit tests.

app/config.py reads these when it is imported. The unit tests do not use the database,
so the values only need to exist. pytest loads this file before the test files.
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql://not-used-by-unit-tests")
os.environ.setdefault("JWT_SECRET", "unit-test-secret-that-is-at-least-32-chars")
os.environ.setdefault("ADMIN_EMAIL", "admin@example.com")
os.environ.setdefault("ADMIN_PASSWORD", "not-used-by-unit-tests")
