import pytest

from app.money import format_cents, parse_amount

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    "text, cents",
    [
        ("10.50", 1050),
        ("10.5", 1050),
        ("10", 1000),
        ("0.01", 1),
        ("1000000.00", 100_000_000),
    ],
    ids=["two-decimals", "one-decimal", "no-decimals", "smallest", "largest"],
)
def test_parse_amount_valid(text, cents):
    """Valid amounts become the right number of cents, including the smallest and largest."""
    assert parse_amount(text) == cents


@pytest.mark.parametrize(
    "text",
    ["0", "0.00", "-0.01", "-10.00"],
    ids=["zero", "zero-with-decimals", "minus-one-cent", "negative"],
)
def test_parse_amount_rejects_zero_and_negative(text):
    """Zero and negative amounts are rejected with "greater than 0"."""
    with pytest.raises(ValueError, match="greater than 0"):
        parse_amount(text)


def test_parse_amount_rejects_one_cent_over_the_maximum():
    """1000000.01 is one cent over the maximum and is rejected."""
    with pytest.raises(ValueError, match="at most 1000000.00"):
        parse_amount("1000000.01")


@pytest.mark.parametrize(
    "text",
    ["10.505", "1e3", "abc", "", " 10.00", "1,000.00", "10.", ".50", "+10.00", "NaN", "１０"],
    ids=[
        "three-decimals",
        "exponent",
        "letters",
        "empty",
        "leading-space",
        "thousands-comma",
        "dot-no-decimals",
        "no-whole-part",
        "plus-sign",
        "nan",
        "full-width-digits",
    ],
)
def test_parse_amount_rejects_bad_format(text):
    """Text that is not digits with at most 2 decimals is rejected."""
    with pytest.raises(ValueError, match="at most 2 decimals"):
        parse_amount(text)


@pytest.mark.parametrize(
    "cents, text",
    [(0, "0.00"), (5, "0.05"), (50, "0.50"), (1050, "10.50"), (100_000_000, "1000000.00")],
)
def test_format_cents(cents, text):
    """Cents are shown with exactly 2 decimals."""
    assert format_cents(cents) == text


@pytest.mark.parametrize("cents", [1, 99, 100, 1050, 99_999_999])
def test_parse_and_format_round_trip(cents):
    """Formatting cents and parsing the result gives back the same cents."""
    assert parse_amount(format_cents(cents)) == cents
