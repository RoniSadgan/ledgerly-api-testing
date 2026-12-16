"""Turns amounts like "10.50" into cents (1050) and back.

In the API, amounts are strings with at most 2 decimals. In the database, they are
whole numbers of cents, so sums are always exact (floats are not).
"""

import re
from decimal import Decimal

from app import bugs

MAX_AMOUNT_CENTS = 100_000_000  # 1,000,000.00

# Digits, then optionally a dot and 1 or 2 digits. A minus sign is allowed here so that
# the "greater than 0" check below gives the error for negative amounts.
# [0-9], not \d: in Python, \d also matches other digits, such as the full-width "１".
AMOUNT_PATTERN = re.compile(r"-?[0-9]+(\.[0-9]{1,2})?")


def parse_amount(text):
    """Return the amount in cents, or raise ValueError with the reason.

    parse_amount("10.50") == 1050
    """
    # fullmatch: the whole text must match, so "1e3", " 1", "1,000" and "10.505" are rejected.
    if not AMOUNT_PATTERN.fullmatch(text):
        raise ValueError("must be a number with at most 2 decimals, like 10.50")
    # Decimal is exact; with at most 2 decimals, times 100 is always a whole number.
    cents = int(Decimal(text) * 100)
    # PLANTED BUG B04: the check is "< 0" instead of "<= 0", so 0 is accepted.
    if bugs.B04_ZERO_AMOUNT_ALLOWED:
        too_small = cents < 0
    else:
        too_small = cents <= 0
    if too_small:
        raise ValueError("must be greater than 0")
    if cents > MAX_AMOUNT_CENTS:
        raise ValueError("must be at most 1000000.00")
    return cents


def format_cents(cents):
    """Return cents as a string with 2 decimals: 1050 -> "10.50", 5 -> "0.05"."""
    return f"{cents // 100}.{cents % 100:02d}"
