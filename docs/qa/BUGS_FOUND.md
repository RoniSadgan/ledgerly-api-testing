# Real bugs found while building

Bugs that the tests found in our own code while it was being written (not the planted bugs).
The STR (phase 13) reports these.

| # | Phase | Found by | Bug | Fix |
|---|---|---|---|---|
| 1 | 3 | `api/tests/unit/test_money.py::test_parse_amount_rejects_bad_format[full-width-digits]` | `parse_amount("１０")` (full-width digits) returned 1000 cents. In Python, the regex `\d` matches any Unicode digit, and `Decimal` accepts them too. | Use `[0-9]` instead of `\d` in `AMOUNT_PATTERN`. |
| 2 | 8 | `tests/security/test_no_internal_errors.py::test_huge_page_number_returns_400` | `page=10**18` on any list (`/transfers`, history, `/admin/users`, `/admin/audit-log`) returned 500. `page` had no upper limit, so `(page - 1) * page_size` was too big for PostgreSQL's `OFFSET` (a 64-bit number). | `page` is now 1 to 10,000 (`Page` in `app/pagination.py`), so a bigger page is 400 `VALIDATION_ERROR`. |
