# Planted bugs

The API can run with realistic bugs switched on, to prove the tests catch them.
All bugs are off unless switched on. The switches are in `api/app/bugs.py`; each bug is an
`if bugs.Bxx_...:` block marked `# PLANTED BUG Bxx`, next to the correct code.

```bash
PLANTED_BUGS=B01,B06 docker compose up -d --wait api   # only these bugs
BUGGY_MODE=1 docker compose up -d --wait api           # all bugs
docker compose up -d --wait api                        # back to no bugs
```

To check that every bug is caught, run `python scripts/check_planted_bugs.py` (about 25
minutes). For each bug it starts the API with only that bug on, on an empty database, and runs
the full suite. A bug is caught if at least one test listed for it below fails. The script
reads the tests from this table: a test is written as `file::test_name`, the first one is the
main test. It deletes the local test data (like `docker compose down -v`).

Each bug has a bug report in `docs/qa/bugs/` with the real requests and responses: B01 is
`BUG-001.md`, B02 is `BUG-002.md`, and so on.

## The bugs and the tests that catch them

| id | bug | file | tests that catch it |
|---|---|---|---|
| B01 | The overdraft check is off by one cent: sending the balance + 0.01 is let through | `routes/transfers.py` | `tests/api/transfers/test_transfer_rules.py::test_one_cent_more_than_the_balance_returns_422` `tests/api/transfers/test_transfer_rules.py::test_transfer_from_an_empty_account_returns_422` `tests/db/test_ledger_after_transfers.py::test_refused_transfer_writes_nothing` |
| B02 | The daily limit checks only what was already sent, not the new transfer, so the transfer that crosses the limit goes through | `routes/transfers.py` | `tests/api/transfers/test_daily_limit.py::test_the_transfer_that_would_cross_the_limit_is_refused` `tests/api/transfers/test_daily_limit.py::test_one_cent_over_the_limit_in_one_transfer_is_refused` `tests/concurrency/test_parallel_transfers.py::test_parallel_transfers_respect_the_daily_limit` |
| B03 | A transfer to the same account is allowed | `routes/transfers.py` | `tests/api/transfers/test_transfer_rules.py::test_transfer_to_the_same_account_returns_422` `tests/api/transfers/test_transfer_rules.py::test_same_account_is_checked_before_the_balance` |
| B04 | The amount check is `< 0` instead of `<= 0`, so an amount of 0 is accepted | `money.py` | `tests/api/transfers/test_create_transfer.py::test_transfer_rejects_invalid_amount` `tests/api/admin/test_deposit.py::test_deposit_rejects_invalid_amount` `api/tests/unit/test_money.py::test_parse_amount_rejects_zero_and_negative` |
| B05 | `POST /transfers` answers 200 instead of 201 | `routes/transfers.py` | `tests/api/transfers/test_create_transfer.py::test_transfer_returns_201_and_the_transfer` `tests/contract/test_openapi_contract.py::test_success_responses_match_the_spec` |
| B06 | Register does not check the email format (`not-an-email` is accepted) | `routes/auth.py` | `tests/api/auth/test_register.py::test_register_rejects_invalid_email` |
| B07 | Register accepts a `role` field, so anyone can sign up as admin | `routes/auth.py` | `tests/security/test_mass_assignment.py::test_register_rejects_fields_the_client_must_not_set` |
| B08 | A refresh token still works after logout | `routes/auth.py` | `tests/api/auth/test_refresh_and_logout.py::test_refresh_token_fails_after_logout` |
| B09 | Expired access tokens are accepted | `auth.py` | `tests/security/test_jwt_tampering.py::test_expired_token_returns_401` `api/tests/unit/test_auth.py::test_read_access_token_rejects_bad_tokens` |
| B10 | `GET /accounts/{id}` does not check the owner: any customer can read any account | `routes/accounts.py` | `tests/authz/test_account_access.py::test_customer_cannot_read_another_customers_account` |
| B11 | `GET /accounts/{id}/transactions` does not check the owner | `routes/accounts.py` | `tests/authz/test_history_access.py::test_customer_cannot_read_another_customers_history` `tests/authz/test_history_access.py::test_receiver_cannot_read_the_senders_history` `tests/api/history/test_history_links.py::test_links_open_only_for_the_owner` |
| B12 | The `Idempotency-Key` is not saved, so a retried request charges twice | `routes/transfers.py` | `tests/api/idempotency/test_idempotency.py::test_retries_charge_only_once` `tests/concurrency/test_parallel_transfers.py::test_parallel_retries_with_one_key_charge_once` `tests/db/test_idempotency_storage.py::test_transfer_saves_its_key` |
| B13 | A transfer updates both balances but writes only the debit row to the ledger | `routes/transfers.py` | `tests/db/test_ledger_after_transfers.py::test_transfer_writes_a_debit_and_a_credit` `tests/db/test_ledger_after_transfers.py::test_every_transfer_has_a_matching_debit_and_credit` `tests/db/test_ledger_after_deposits.py::test_every_balance_equals_its_ledger` |
| B14 | The private range `172.16.0.0/12` is checked as `/16`, so `172.20.0.1` is accepted as a webhook | `url_validator.py` | `tests/api/webhooks/test_create_webhook.py::test_unsafe_url_is_rejected_and_not_saved` `api/tests/unit/test_url_validator.py::test_private_and_special_ipv4_addresses_are_rejected` |
| B15 | From history page 2 on, the offset is one too big: one item is skipped between pages | `routes/accounts.py` | `tests/api/history/test_history_paging.py::test_following_next_returns_every_item_once` `tests/db/test_history_matches_db.py::test_all_pages_together_are_the_accounts_rows` `tests/api/history/test_history_sorting.py::test_equal_amounts_are_not_skipped_or_repeated_across_pages` |

## Notes

- **B01 and B04 do not lose money.** The database rules `balance_cents >= 0` and
  `amount_cents > 0` (`api/schema.sql`) refuse the bad row, so the client gets 500 instead of
  422 or 400. The tests catch the wrong answer. See decision 68 in `DECISIONS.md`.
- **B13 shows in no API response.** Balances and the history look right; only the SQL checks
  in `tests/db` see the missing credit row.
- **B05 breaks many tests** (about 50), because the factories and many tests expect 201 from
  every transfer. The two tests listed are the ones that are about the status code.
- **Results** (December 2026, one run of the script): 15 of 15 caught. No bug escaped, so no
  test had to be added. The number of failing tests for each bug is in the README.
