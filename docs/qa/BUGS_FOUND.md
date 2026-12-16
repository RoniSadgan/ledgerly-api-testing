# Real bugs found while building

Bugs that the tests found in our own code while it was being written (not the planted bugs).
The STR (phase 13) reports these.

| # | Phase | Found by | Bug | Fix |
|---|---|---|---|---|
| 1 | 3 | `api/tests/unit/test_money.py::test_parse_amount_rejects_bad_format[full-width-digits]` | `parse_amount("１０")` (full-width digits) returned 1000 cents. In Python, the regex `\d` matches any Unicode digit, and `Decimal` accepts them too. | Use `[0-9]` instead of `\d` in `AMOUNT_PATTERN`. |
