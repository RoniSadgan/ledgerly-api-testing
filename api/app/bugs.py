"""Planted bugs, to prove the test suite catches real mistakes. All are off unless switched on.

BUGGY_MODE=1 turns on all bugs. PLANTED_BUGS=B01,B06 turns on only those.
With neither set, the API has no bugs. The normal test runs and CI never set them.

Each bug is a short `if bugs.Bxx_...:` block in the API code, marked `# PLANTED BUG Bxx`,
next to the correct code. docs/PLANTED_BUGS.md lists every bug and the tests that catch it.
"""

import os

_all_on = os.getenv("BUGGY_MODE") == "1"
_listed = os.getenv("PLANTED_BUGS", "").split(",")


def _on(bug_id):
    return _all_on or bug_id in _listed


B01_OVERDRAFT_OFF_BY_ONE = _on("B01")
B02_DAILY_LIMIT_IGNORES_CURRENT = _on("B02")
B03_SAME_ACCOUNT_ALLOWED = _on("B03")
B04_ZERO_AMOUNT_ALLOWED = _on("B04")
B05_TRANSFER_RETURNS_200 = _on("B05")
B06_EMAIL_FORMAT_NOT_CHECKED = _on("B06")
B07_REGISTER_ACCEPTS_ROLE = _on("B07")
B08_REFRESH_WORKS_AFTER_LOGOUT = _on("B08")
B09_EXPIRED_TOKEN_ACCEPTED = _on("B09")
B10_ACCOUNT_OWNER_NOT_CHECKED = _on("B10")
B11_HISTORY_OWNER_NOT_CHECKED = _on("B11")
B12_IDEMPOTENCY_KEY_NOT_SAVED = _on("B12")
B13_CREDIT_LEDGER_ROW_MISSING = _on("B13")
B14_PRIVATE_RANGE_172_TOO_SMALL = _on("B14")
B15_HISTORY_PAGE_SKIPS_ONE = _on("B15")
