# Design decisions

Each entry: the decision, the reason, and the alternative we did not pick.

## 1. The API is as simple as possible; the depth is in the tests

- **Decision:** the API only has what the original spec asked for, done the simplest way that can still be tested well.
- **Reason:** this is a QA portfolio project. Every file must be easy to explain in an interview.
- **Not chosen:** a more realistic backend (currency conversion, refunds, background workers).

## 2. Store money as integer cents

- **Decision:** amounts are `bigint` cents in the database and decimal strings (`"10.50"`) in the API.
- **Reason:** floats cannot represent money exactly; integers make SQL sums exact.
- **Not chosen:** floats in JSON, or `numeric` columns.

## 3. Same-currency transfers only

- **Decision:** a transfer between accounts with different currencies is rejected (`CURRENCY_MISMATCH`). There is no conversion.
- **Reason:** keeps the ledger simple (one debit, one credit, same amount) and removes rounding logic from the API.
- **Not chosen:** conversion with fixed rates, which needs extra ledger accounts to stay balanced.

## 4. A simple ledger, no refunds

- **Decision:** a transfer writes one debit and one credit row; a deposit writes one credit row. There are no refunds.
- **Reason:** the ledger is what makes the SQL checks meaningful, and two rows per transfer is easy to explain.
- **Not chosen:** refunds, and a full double-entry setup with system accounts.

## 5. Plain SQL, no ORM, no migration tool

- **Decision:** tables are defined in `api/schema.sql`; routes run plain SQL with psycopg.
- **Reason:** a QA engineer who knows SQL can read every query, and the tests' SQL checks look the same.
- **Not chosen:** SQLAlchemy and Alembic (more concepts to learn and explain).

## 6. Other users' resources return 404, not 403

- **Decision:** if a customer asks for an account or transfer that is not theirs, the API returns 404.
- **Reason:** 403 would confirm the id exists.
- **Not chosen:** 403 for "exists but not yours". 403 is still used when the role is wrong (customer calling an admin endpoint).

## 7. UUID primary keys

- **Decision:** users, accounts, transactions and webhooks use UUIDs.
- **Reason:** ids cannot be guessed by counting. Access checks are still tested, because hard-to-guess ids are not a security control on their own.
- **Not chosen:** integer ids.

## 8. The test framework is black box

- **Decision:** `tests/` never imports API code and has its own pydantic response models.
- **Reason:** if the tests reused the API's models, a wrong model would pass its own tests.
- **Not chosen:** sharing models between API and tests.

## 9. Webhook URLs are stored, not called, and DNS is not looked up

- **Decision:** the API validates and stores the URL only. The validator checks the URL text, not where the hostname points.
- **Reason:** sending notifications is out of scope; DNS lookups make tests slow and flaky. A hostname that points to a private IP is a known limitation.
- **Not chosen:** a delivery worker, and DNS checks at registration.

## 10. Simple in-memory login rate limiter

- **Decision:** max 5 login attempts per minute per email, counted in the API process.
- **Reason:** the API runs as one process; no extra service needed.
- **Not chosen:** Redis-based limiting, or limits on every endpoint.

## 11. Status codes: 400 vs 422 vs 409

- **Decision:** 400 for malformed input, 422 for business rule violations, 409 for conflicts with existing data. By default FastAPI returns 422 for validation errors (wrong types, missing or unknown fields). We override that in `api/app/errors.py` (`handle_validation_error`), so they return 400 `VALIDATION_ERROR` in our standard error format.
- **Reason:** with FastAPI's default, a missing field and an empty balance would both be 422, and a client or test could tell them apart only by reading the body. With our rule, the status code alone says "fix your request" (400) or "the request is fine but not allowed" (422). The override also puts validation errors in the same error format as every other error, not FastAPI's own `{"detail": [...]}` shape.
- **Not chosen:** FastAPI's default 422 for both malformed input and business rules.

## 12. Every test creates its own data

- **Decision:** factories create new users and accounts through the API for each test. The database is not cleaned between tests.
- **Reason:** tests are independent and can run in parallel and in random order.
- **Not chosen:** shared seed data, or emptying tables between tests.

## 13. Planted bugs: one switch file and plain if blocks

- **Decision:** `api/app/bugs.py` reads `BUGGY_MODE` / `PLANTED_BUGS` once and exposes one constant per bug. Each bug in the code is a short, commented `if` block next to the correct code. The default is no bugs, and the normal CI workflow never turns them on.
- **Reason:** easy to read side by side ("this is the bug, this is the correct code"), and bugs can be switched on one at a time to prove each is caught.
- **Not chosen:** a separate buggy branch (drifts from the main code), decorators or monkeypatching (hard to explain), or mutation testing tools (random changes, not realistic bugs).

## 14. Bugs are planted after the tests are written

- **Decision:** tests are written from the API rules first; bugs are planted in a later phase.
- **Reason:** tests written to catch known bugs would be tuned to them. An escaped bug shows a real gap.
- **Not chosen:** planting each bug together with its feature.

## 15. STD is generated from the tests

- **Decision:** `scripts/generate_std.py` builds the test case table from test names, markers and docstrings.
- **Reason:** a hand-written table of 400+ cases would go out of date after the first change.
- **Not chosen:** writing STD.md by hand.

## 16. Coverage: unit tests only, report without a gate

- **Decision:** pytest-cov measures the API unit tests and prints a report. CI does not fail on the number.
- **Reason:** the black-box tests call the API in another process, so measuring them needs extra setup. A gate on a partial number would be misleading.
- **Not chosen:** measuring coverage inside the API container.

## 17. No separate performance test

- **Decision:** two simple response-time checks inside the normal suite, with a generous limit (1 second).
- **Reason:** load testing is a different skill and was adding a phase without adding depth to the API tests.
- **Not chosen:** a Locust load test.

## 18. One database connection per request, no pool

- **Decision:** each request opens its own psycopg connection in a `with` block and closes it at the end.
- **Reason:** the simplest code to read and explain; the traffic in this project is small.
- **Not chosen:** a connection pool (`psycopg_pool`), which is faster but adds setup and concepts.

## 19. `/health` returns 503 when the database does not answer

- **Decision:** `GET /health` runs `SELECT 1`. If it fails, the API returns 503 `SERVICE_UNAVAILABLE` in the standard error format.
- **Reason:** 503 means "temporarily not ready", which is what Docker health checks and load balancers look for.
- **Not chosen:** 500 (looks like a bug in the API), or 200 with `"status": "down"` (health checks only look at the status code).

## 20. The API creates the request id

- **Decision:** the API makes a new UUID for every request and returns it in `X-Request-ID` and in every error body. An `X-Request-ID` sent by the client is ignored.
- **Reason:** simple, and a client cannot put a fake or misleading id into the server logs.
- **Not chosen:** reusing the client's `X-Request-ID` when one is sent.

## 21. Refresh tokens are random strings, stored as hashes

- **Decision:** a refresh token is a random string (`secrets.token_urlsafe`). The database stores only its SHA-256 hash. A refresh token can be used many times until it expires (7 days) or is revoked by logout.
- **Reason:** a refresh token must be revocable, so the API has to look it up anyway; a random string is enough for that. Storing only the hash means a database leak does not leak working tokens.
- **Not chosen:** refresh tokens as JWTs (a second token format with no benefit here), and rotation (a new refresh token on every refresh), which is more secure but adds rules to explain and test.

## 22. Logout does not end the access token

- **Decision:** logout revokes the refresh token only. The access token keeps working until it expires (at most 15 minutes).
- **Reason:** access tokens are not stored, which is the point of a JWT: the API checks it without a database lookup of the token. The short lifetime limits the risk. A test documents this behavior.
- **Not chosen:** a deny-list of logged-out access tokens, checked on every request.

## 23. Passwords: SHA-256 first, then bcrypt

- **Decision:** the API hashes the password with SHA-256 (base64-encoded) and then with bcrypt.
- **Reason:** bcrypt only reads the first 72 bytes, but passwords may be up to 128 characters. Without this step, two long passwords with the same first 72 bytes would both work. A unit test and an API test check this.
- **Not chosen:** a 72-byte password limit (an odd rule for users, and harder with non-English characters), or a different algorithm such as Argon2 (one more library to explain).

## 24. Input checks: types and lengths in pydantic, format rules in the route

- **Decision:** the request models check required fields, types, lengths and unknown fields. The email pattern and the "a letter and a digit" password rule are plain `if` checks in `routes/auth.py`. The email check is a simple pattern (`name@domain.tld`, no spaces, one `@`).
- **Reason:** lengths in the model show up in the OpenAPI spec (used by Schemathesis later). Rules written as plain code are easy to read, and a planted bug can sit next to them as an `if` block. Both give 400 `VALIDATION_ERROR`.
- **Not chosen:** pydantic's `EmailStr` (another package, and its rules are hidden in a library), or full RFC 5322 email checks.

## 25. Login hides which emails exist; register does not

- **Decision:** login returns the same 401 and message for an unknown email and a wrong password. Register returns 409 `EMAIL_TAKEN` for a taken email.
- **Reason:** login is where an attacker would try many emails, so it gives nothing away. On register, the user needs to know the email is taken; hiding it would need an email-confirmation flow, which is out of scope. Known limitation: an unknown email skips the bcrypt check, so it answers faster than a wrong password. This is not tested, because timing tests are flaky.
- **Not chosen:** a generic "check your email" answer on register, or a dummy bcrypt check for unknown emails.

## 26. The admin user is created at API startup

- **Decision:** on startup, the API inserts the admin from `ADMIN_EMAIL` and `ADMIN_PASSWORD` if that email does not exist yet. Admins cannot be created through the API.
- **Reason:** the tests need an admin for admin endpoints, and the settings already live in `.env`. Register always creates a `customer`.
- **Not chosen:** an admin row in `schema.sql` (a password hash in a tracked file), or a separate setup script.

## 27. The tables are created by PostgreSQL's init folder

- **Decision:** `docker-compose.yml` mounts `api/schema.sql` into `/docker-entrypoint-initdb.d`, so PostgreSQL runs it the first time it starts with an empty volume.
- **Reason:** no migration tool and no schema code in the API (see entry 5). The cost: after `schema.sql` changes, the database must be recreated with `docker compose down -v`.
- **Not chosen:** the API running `CREATE TABLE IF NOT EXISTS` at startup, or a migration tool.

## 28. The tests read their settings from the same `.env` file

- **Decision:** `tests/framework/config.py` loads `.env` with python-dotenv and builds the database URL from the `POSTGRES_*` values. Variables already set (for example in CI) win.
- **Reason:** one place for local settings, so the tests and Docker Compose cannot disagree about passwords.
- **Not chosen:** default values copied into the test code, which would break as soon as someone changes `.env`.

## 29. The tests change the database only through `force_` helpers

- **Decision:** `DbHelper` reads the database. The only writes are methods named `force_...`, such as `force_refresh_token_expired`, used to test time-based rules without waiting. The one other exception is the constraint tests, which try to insert bad rows and expect the database to reject them.
- **Reason:** test data is made through the API, like a real client would. A clear name shows when a test takes a shortcut.
- **Not chosen:** making the token lifetime a setting that tests can shorten (it would need an API restart between tests).

## 30. A bad amount is 400, not 422

- **Decision:** an amount that is not a string like `"10.50"`, or is 0 or less, or is over 1,000,000.00, returns 400 `VALIDATION_ERROR`. The same rules (in `money.py`) apply to deposits and, later, transfers.
- **Reason:** the amount itself is wrong, whatever the account's state, so it is a malformed request (entry 11). 422 is kept for rules that depend on data, like a frozen account or a low balance.
- **Not chosen:** 422 `INVALID_AMOUNT`.

## 31. Every admin change is audited, in the same database transaction

- **Decision:** deposit, freeze and unfreeze each write one `audit_log` row in the same transaction as the change. Freezing an account that is already frozen returns 200 and still writes a row.
- **Reason:** if the change is saved, the audit row is saved too, and if the change fails, neither is. "One call, one audit row" is a simple rule to test. Repeating a freeze is harmless, so it is not an error.
- **Not chosen:** 409 for freezing a frozen account, or skipping the audit row when nothing changed.

## 32. Admin lists use page numbers and a total, without links

- **Decision:** `GET /admin/users` and `GET /admin/audit-log` return `{items, page, page_size, total}`, newest first. `page_size` is 1–100. Only the transaction history and the transfer list will have `next`/`prev` links (plan, section 3.3).
- **Reason:** admins need simple paging; the link checker is tested on the two customer lists, so links here would add code without adding tests.
- **Not chosen:** links on every list, or cursor-based paging.

## 33. The user email filter is "contains", without LIKE

- **Decision:** `GET /admin/users?email=...` returns users whose email contains the text, in any letter case, using `strpos`.
- **Reason:** finding a user by part of the email is what an admin needs. With `LIKE`, the characters `%` and `_` in the search would be wildcards and need escaping; `strpos` treats them as plain text. A test checks this.
- **Not chosen:** `LIKE` / `ILIKE` with escaping, or exact match only.

## 34. A deposit locks the account row

- **Decision:** a deposit reads the account with `SELECT ... FOR UPDATE` before checking that it is not frozen.
- **Reason:** without the lock, a freeze could happen between the check and the update, and money would go into a frozen account. Transfers use the same lock (plan, transfer rule 11).
- **Not chosen:** no lock, with only the atomic `balance_cents = balance_cents + x` update.

## 35. The test data factory is a class

- **Decision:** `DataFactory` (the `factory` fixture) makes users, accounts and funded accounts. Each method checks that its API call worked.
- **Reason:** a funded account needs the accounts client, the admin client and the admin's token; a class holds them once, so a test only writes `factory.funded_account(user, "100.00")`.
- **Not chosen:** plain functions that take four or five clients as arguments in every test.

## 36. Transfer checks: request format first (400), then business rules (422), in one function

- **Decision:** `create_transfer` checks the request format first: wrong types, missing or unknown fields, the description length and a missing `Idempotency-Key` (pydantic and FastAPI, before the function runs), then the amount (`parse_amount`, the first line of the function). All of these give 400. Only then does it read the accounts, look up the `Idempotency-Key` (entry 43) and check the rules in the plan's order: owner (404), same account, currency, frozen, balance, daily limit (422). So a bad amount to the same account gives 400 `VALIDATION_ERROR`, not `SAME_ACCOUNT`.
- **Reason:** this is entry 11: 400 means "fix your request", 422 means "the request is fine, but not allowed". A malformed request should get 400 whatever the accounts look like, so the format must be checked before any rule that reads data. All rules are still in one function, in a fixed order that tests check (rule order tests in `test_transfer_rules.py`).
- **Not chosen:** checking the amount after the same-account rule (our first version). Then a bad amount could get 422 or 400 depending on the accounts, which breaks entry 11. Also not chosen: an amount type in the pydantic model, which would hide the amount rules inside the model.

## 37. Both accounts are locked in one query, in id order

- **Decision:** a transfer locks both account rows with one `SELECT ... WHERE id IN (...) ORDER BY id FOR UPDATE`.
- **Reason:** the lock makes parallel transfers from one account wait for each other, so the balance and daily limit checks always see the latest data. Locking in id order means two transfers in opposite directions (A to B, B to A) lock the rows in the same order, so they cannot deadlock. A concurrency test checks both; with the rows locked one at a time, sender first, that test fails with a PostgreSQL deadlock.
- **Not chosen:** no lock (two transfers could both pass the balance check), or locking the sender and then the receiver in two queries (deadlock risk).

## 38. An unknown account in a transfer is 404; the receiver can be anyone's

- **Decision:** a sending account that does not exist or is not the caller's returns 404. A receiving account that does not exist returns 404. The receiving account can belong to any customer.
- **Reason:** same rule as entry 6 for the sender. The receiver must belong to someone else anyway: a customer has one account per currency, and transfers need the same currency. Known limitation: a sender who knows a receiver's id can learn from the 422 answers whether it is frozen and which currency it has. A real bank would show the same answers.
- **Not chosen:** one generic error for every problem with the receiver.

## 39. The daily limit counts transfers sent since midnight UTC

- **Decision:** the limit is the sum of transfers sent from the account since 00:00 UTC, plus the new amount, at most 10,000.00. Deposits and money received do not count, and refused transfers write nothing, so they do not count either. The sum is read while the sending account is locked.
- **Reason:** simple to compute in one SQL query and to test. The lock means two parallel transfers cannot both fit under the limit (a concurrency test checks this). The reset is tested by moving a transfer back one day with `DbHelper.force_transaction_to_yesterday` (entry 29).
- **Not chosen:** a rolling 24-hour window, or a limit per customer instead of per account.

## 40. The transfer list is for customers; admins read one transfer at a time

- **Decision:** `GET /transfers` lists the caller's transfers (sent or received), newest first, with `page`, `page_size` and `total`; admins get 403. `GET /transfers/{id}` works for the sender, the receiver and admins. A deposit id gives 404 there, because a deposit is not a transfer.
- **Reason:** the list means "my transfers", which an admin does not have. The `next`/`prev` links are added with the transaction history (plan, phase 6).
- **Not chosen:** an admin list of all transfers (not in the plan).

## 41. Only a transfer that went through saves its Idempotency-Key

- **Decision:** the key is saved in the same database transaction as the transfer. A refused transfer (400, 404, 422) or a 409 saves nothing, so the same key can be sent again, for example after a deposit.
- **Reason:** follows the rule "if any rule fails, nothing is written" and needs no extra column for the saved result. A retry of a refused transfer simply runs the rules again.
- **Not chosen:** saving every answer, errors included, and replaying the same error (closer to some real payment APIs, but the table would need to store a status code and a body).

## 42. The request hash is taken from the parsed body

- **Decision:** `request_hash` is the SHA-256 of the body after pydantic has read it (`model_dump_json`). Spaces and the order of the JSON keys do not matter. Every value does: `"10.0"` and `"10.00"` are different requests (409).
- **Reason:** a client that sends the same data with other formatting is still retrying. Comparing the values as they were sent is simple and strict.
- **Not chosen:** hashing the raw bytes (a different key order would give 409), or comparing the amount in cents (a different amount text would count as the same request).

## 43. The key is checked after the account lock, before the business rules

- **Decision:** `create_transfer` locks the accounts, then looks up the key. Same body: it returns the first transfer with 201, the same body as the first answer. Different body: 409. Only then do the business rules run. The `(user_id, key)` primary key is the last safety net: if the same key arrives at the same moment from two different sending accounts, the second insert fails and that transfer is rolled back with 409.
- **Reason:** a retry has the same body, so the same sending account, so it waits for the first request's lock and then finds its key. Checking before the rules means a retry gets the first result, even if the balance is now too low. Concurrency tests cover both cases.
- **Not chosen:** a PostgreSQL advisory lock on the key (one more concept to explain), saving a "pending" key row first, or a different status code (200) for a replay.

## 44. Idempotency keys do not expire

- **Decision:** a saved key stays forever. Reusing it with a different body is always 409.
- **Reason:** no cleanup job and no time rule to test. The table is small in this project.
- **Not chosen:** expiry after 24 hours, which real payment APIs use to keep the table small.

## 45. History filters: UTC days and amounts, both ends included

- **Decision:** `from_date` and `to_date` are days (`2026-12-31`), compared with the UTC day of each transaction; both days are included. `min_amount` and `max_amount` use the transfer amount rules (`parse_amount`) and are both included. A range whose start is after its end is 400. As in transfers (entry 36), the request format is checked first (400), then the owner (404).
- **Reason:** "from the 1st to the 31st" means both days, and UTC matches the daily limit (entry 39). A reversed range is a client mistake; an empty list would hide it.
- **Not chosen:** date-times with a time and a time zone (more formats to handle and test), or an empty list for a reversed range.

## 46. Sort values come from a fixed list; id breaks ties

- **Decision:** `sort` must be one of `created_at`, `-created_at`, `amount`, `-amount` (anything else is 400). Each value is a key in a dict (`ORDER_BY` in `routes/accounts.py`) that holds the fixed SQL text. The last sort column is always `id`.
- **Reason:** the client's text never goes into the SQL, so the sort cannot be used for SQL injection. Without a tie-breaker, rows with the same amount can come back in a different order on each query, so paging could skip or repeat them. A test pages through five equal amounts one at a time.
- **Not chosen:** building `ORDER BY` from the client's text after a check (one missed case is an injection).

## 47. Pagination links: full URLs from the request, only the page changes

- **Decision:** `links.self/next/prev` are full URLs: the URL of the request with only `page` changed (`app/pagination.py`), so every filter, the sort and `page_size` are kept. `next` is null when there are no items after this page; `prev` is null only on page 1, so a page past the end still links back to the page before it. The history and the transfer list have links; the admin lists do not (entry 32).
- **Reason:** a client can follow a link without rebuilding the query, and a test can check each link against the request it sent. Starlette's `URL.include_query_params` does the work in one line.
- **Not chosen:** relative links, links built from a list of known parameters (easy to forget one), or making `prev` on a page past the end point to the last page.

## 48. The link checker reads the expected links from the request the test sent

- **Decision:** `check_page_links(response)` takes the whole httpx response and works out the expected links from `response.request.url`: same scheme, host and path, the same query parameters, only `page` changed. Two more helpers follow links: as the owner and another customer, and from the first page to the last. They have self-tests with fake responses and a fake client.
- **Reason:** the test states its parameters once (in the request), so the check cannot disagree with what was sent. `read_history` runs the check on every history page, so all history tests also check the links.
- **Not chosen:** passing the expected parameters to the checker as a second argument, or checking the links only in a few dedicated tests.

## 49. The URL validator uses its own written-out list of blocked IP ranges

- **Decision:** `app/url_validator.py` holds a list of the blocked ranges (private, loopback, link-local, unspecified; IPv4 and IPv6) and checks the IP against each one. `::ffff:127.0.0.1` is checked as the IPv4 address inside it. The checks run in a fixed order and the first failure gives the reason.
- **Reason:** the list can be read and tested line by line, and each unit test checks the reason, so it proves which rule caught the URL. Python's `is_private` / `is_global` hide the list inside the library, and their results have changed between Python versions.
- **Not chosen:** `ipaddress`'s `is_private` / `is_global` flags, or a third-party URL safety library.
- **Known limitations:** other IPv6 forms that carry an IPv4 address (NAT64 `64:ff9b::/96`, 6to4 `2002::/16`) are not checked, and DNS is not looked up (entry 9).

## 50. Number tricks and odd characters in the host are rejected, not decoded

- **Decision:** if the last part of the host is a number (`2130706433`, `0x7f000001`, `127.1`, `0177.0.0.1`), the host must be a plain IPv4 address (four numbers 0-255, no leading zeros), or the URL is rejected. Hostnames may only use `a-z`, digits, dots and hyphens; international names must be sent in punycode (`xn--...`). `localhost`, `*.localhost` and `metadata.google.internal` are blocked in any letter case and with trailing dots.
- **Reason:** HTTP libraries read all those number forms as `127.0.0.1`, and some turn full-width or `%`-encoded digits into normal ones. Rejecting every unusual form is shorter and safer than decoding each one the way every library would. No real domain ends in a number.
- **Not chosen:** decoding the number forms into an IP and then checking it (more code, and one missed form is a bypass).

## 51. Every URL rule gives 422 INVALID_WEBHOOK_URL, the length too

- **Decision:** a `url` that is missing or not a string is 400 `VALIDATION_ERROR`. Any string that breaks a URL rule, including one longer than 2048 characters, is 422 `INVALID_WEBHOOK_URL` with the reason in the message. The database also refuses an empty URL or one over 2048 characters.
- **Reason:** the plan's error table puts every URL rule under one 422 code, so a client finds the reason in one place. The length check runs first in the validator, so a long string is never parsed.
- **Not chosen:** `max_length=2048` in the pydantic model, which would make the length alone a 400.

## 52. At most 5 webhooks per user, checked with the user row locked

- **Decision:** `POST /webhooks` locks the caller's `users` row (`SELECT ... FOR UPDATE`), counts their webhooks, and refuses a 6th with 422 `WEBHOOK_LIMIT_REACHED`. The same URL may be saved twice. Webhooks are for customers only (admins get 403); `DELETE` returns 204, and 404 for someone else's webhook.
- **Reason:** without the lock, parallel requests could all count 4 and all insert. A concurrency test sends 20 requests at once; without the lock it failed every run (with 10 requests, only about 1 run in 3, so the test uses 20). Duplicates are harmless, so refusing them would be a rule with nothing to protect.
- **Not chosen:** counting without a lock, or a 409 for the limit (the limit is a business rule, not a conflict with one existing row).

## 53. The login rate limit counts every attempt, before the password check, under a lock

- **Decision:** `app/rate_limit.py` keeps the times of each email's login attempts in memory. Every attempt counts, successful ones too; a 6th attempt within 60 seconds gets 429 `RATE_LIMITED` with `Retry-After` (seconds until the oldest attempt is a minute old, rounded up). Refused attempts are not counted. The check runs before the password check, so while limited even the right password gets 429. Unknown emails are limited the same way, and the email is lowercased first, like in login. A malformed login body (400) is not counted.
- **Reason:** "5 attempts per minute" is easy to state and test. Counting and checking in one step under a `threading.Lock` makes 20 parallel attempts let exactly 5 through (a concurrency test checks this). If the limit came after the password check, an attacker could keep guessing and spot the one 200. Limiting unknown emails too means a 429 does not show which emails exist. The waiting itself is tested in unit tests that pass their own clock time, so no test waits a minute.
- **Not chosen:** counting only failed attempts (the count would be written after the slow bcrypt check, so parallel guesses could all pass the check first), and a limit per IP address.
- **Known limitations:** anyone can lock a user out of login for a minute by sending 5 attempts with their email. The counts are lost when the API restarts, work only with one API process, and the table of emails is never cleaned. The test run logs the admin in once (the `admin` fixture), so it stays under the limit.

## 54. The role matrix checks the "no" cells; the "yes" cells are in the functional tests

- **Decision:** `tests/authz/test_role_matrix.py` has one table of the 17 endpoints that need a token and who may call each one (any user, customers only, admins only). From it, three tests check: no token gives 401, a customer on an admin endpoint gets 403 (even on their own account), an admin on a customer endpoint gets 403. The 20 older tests that checked single cells were removed.
- **Reason:** one table shows the whole permission model at a glance, and a new endpoint is one new line. The allowed cells are already checked by every functional test (a customer making a transfer, an admin depositing), so repeating them would be padding.
- **Not chosen:** a full matrix with the allowed cells too, or keeping the single-cell tests next to the matrix.

## 55. The JWT tests know the signing key

- **Decision:** the tests read `JWT_SECRET` from `.env`, like the API. `tests/framework/tokens.py` builds tokens that are correctly signed but wrong in one way (expired, no `sub`, no `exp`, an unknown user, HS512), plus the attacks that need no key (another key, `alg: none`, an edited payload, the signature cut off). A control test first checks that a token built by the tests is accepted.
- **Reason:** without the key, every forged token fails on its signature first, so the expiry and claim checks behind it could never be reached. The control test proves that a 401 comes from the one thing each test changed, not from a broken builder. A signed token with `"role": "admin"` still gets 403, which shows the API reads the role from the database.
- **Not chosen:** only testing tokens an attacker could make (no key), or a test-only endpoint in the API that issues special tokens.

## 56. Page numbers go up to 10,000

- **Decision:** on every list, `page` is 1 to 10,000 and `page_size` 1 to 100 (`Page` and `PageSize` in `app/pagination.py`). Anything else is 400 `VALIDATION_ERROR`.
- **Reason:** with no upper limit, `page=10**18` made the SQL `OFFSET` too big for PostgreSQL and the API answered 500 (bug 2 in `docs/qa/BUGS_FOUND.md`). 10,000 pages of 100 is a million items, far more than any list here. One shared definition keeps the four lists the same.
- **Not chosen:** catching the database error and answering 400, which would also turn real bugs into "client errors".

## 57. Text with a NUL character is refused at the door

- **Decision:** client text that is saved or searched in the database (register email and name, login email, transfer description, the admin's user search) has the type `DbText` (`app/db.py`), which refuses the NUL character (`\u0000`) with 400. The webhook URL already refuses it in the URL validator. Text that is only hashed (passwords, refresh tokens) may contain it.
- **Reason:** PostgreSQL cannot store NUL in text, so psycopg raised an error and the API answered 500 (bug 3 in `docs/qa/BUGS_FOUND.md`). Checking the input before any SQL gives the client a clear 400.
- **Not chosen:** removing NUL characters silently (the saved text would differ from what was sent), or turning every psycopg `DataError` into 400 (it would hide real bugs).

## 58. Each route lists its errors in the OpenAPI spec; FastAPI's default 422 is removed

- **Decision:** every route has `responses=error_docs(...)` (`app/errors.py`) with the error statuses it can return, all with the standard error body (`ErrorResponse`). `main.py` builds the spec without FastAPI's default 422, and `/health` has a response model.
- **Reason:** the first Schemathesis run found that the spec listed only the success status and a 422 with FastAPI's `{"detail": [...]}` body, which Ledgerly never sends. A client built from that spec would not know about 400, 401, 403, 404 or 409. The list on each route shows what that endpoint can answer, next to its code. 500 is not listed: it is never a planned answer, and the contract tests fail on any 5xx anyway.
- **Not chosen:** one shared list of all errors for every route (it would document errors an endpoint never sends, like 409 on `GET /accounts`), or leaving the spec as FastAPI makes it.

## 59. The contract tests run five spec checks plus "invalid input gets a 4xx", not "valid input gets a 2xx"

- **Decision:** `tests/contract/test_openapi_contract.py` runs these Schemathesis checks on every response: no 5xx, the status is documented, the content type and headers match, the body matches the schema, and a request that breaks the spec gets a 4xx. Schemathesis does not add unknown query parameters (`allow-extra-parameters = false`) and does not make up the `Authorization` header (`with-security-parameters = false`); each request carries a real token: admin for `/admin/...`, a customer for the rest.
- **Reason:** "every request that fits the spec gets a 2xx" (`positive_data_acceptance`) cannot hold here: the spec describes the format, and the API refuses some well-formed requests on purpose (an amount of `"0"`, an `http://` webhook URL). Unknown query parameters are ignored, as in most APIs, and OpenAPI allows that. Requests without a token or with a bad one are already tested in `tests/authz` and `tests/security`.
- **Not chosen:** Schemathesis's default checks (they failed on the cases above, which are not bugs), or writing every business rule into the spec as patterns.

## 60. A hand-made flow checks the success answers against the spec

- **Decision:** besides the generated requests, one contract test walks a real flow (login, refresh, deposit, freeze, unfreeze, get account, transfer, get transfer, history, add and delete a webhook, logout) and runs the same checks on each response.
- **Reason:** generated requests use made-up ids, so they get 404 and never reach the success answer of these 12 operations. A check by hand showed it: with `POST /transfers` changed to answer 200, the generated requests all passed and only this flow failed (`Received: 200, Documented: 201, ...`). This is planted bug B05 later.
- **Not chosen:** Schemathesis stateful tests with OpenAPI links (more setup in the spec and harder to explain), or fixed ids in the Schemathesis config.

## 61. Response time: one request, measured by httpx, under 1 second

- **Decision:** `tests/api/response_time` checks `response.elapsed` of one `POST /transfers` and one history page of 100 rows, on an account with 100 transactions. The limit is 1 second.
- **Reason:** it catches a query that gets slow as data grows, with no extra tool. The limit is far above the normal time (tens of milliseconds), so a slow CI machine does not make the tests flaky.
- **Not chosen:** a load test tool (Locust, k6): load testing is out of scope for this project.

## 62. Parallel runs with pytest-xdist, 4 workers, chosen on the command line

- **Decision:** `pytest -n 4` runs the suite in 4 parallel workers. Plain `pytest` still runs everything in one process. CI uses `-n 4`.
- **Reason:** the full suite takes about 5 minutes in one process and about 1.5 minutes with 4 workers. The tests could already run in any order, since each one makes its own users and accounts. The checks over the whole database are each one SQL statement, so they see one consistent moment even while other workers write. The limit is the admin login: each worker logs the admin in once, and the API allows 5 logins per minute for one email, so 4 workers is the most that fits. Without `-n`, running one test or one file stays fast to start and easy to debug.
- **Not chosen:** `-n auto` (on a machine with more CPUs it would start more than 4 workers and break the admin login); `-n 4` in `addopts` (every small run would start 4 workers); sharing one admin token between workers through a file (more code to explain, for a limit we can live with).
- **Known limitation:** a second parallel run started within a minute of the first gets `RATE_LIMITED` at the admin login. `factories.login_admin` then waits the `Retry-After` seconds and tries once more, so the run starts up to a minute later instead of failing. It retries only once: a real problem (a wrong password, an API that keeps refusing) still fails with a clear message.

## 63. Allure: every request is a step, recorded in BaseClient

- **Decision:** `BaseClient.request` wraps each request in an `allure.step` and attaches the request and the response as text. The tests have no Allure code of their own. The report is built with Allure 3 (`npx allure awesome --single-file`), which writes one `index.html` that opens without a server.
- **Reason:** one place records every API call, so every test gets readable steps for free. A failed test in the report shows exactly what was sent and what came back. Allure 3 runs on Node.js, so no Java is needed, and a single file is easy to download from CI and open.
- **Not chosen:** `@allure.step` on every client method, and titles or labels on every test (a lot of decoration for little gain); Allure 2 (needs Java).

## 64. Coverage is measured for the unit-tested API modules only, with no gate

- **Decision:** `pytest api/tests/unit --cov` measures the five modules that have unit tests (`auth`, `errors`, `money`, `rate_limit`, `url_validator`), listed in `pyproject.toml`. The number is a report; no run fails because of it.
- **Reason:** the black-box tests call the API running in Docker, in another process, so coverage cannot see what they run. Counting the routes would show them near 0% even though they are the most tested code. The lines the unit tests miss (for example `get_current_user` and the error handlers) need a real request or database, and the API tests cover them.
- **Not chosen:** measuring the API inside the container during the black-box tests (extra setup in the Dockerfile and Compose file); a minimum percentage.

## 65. CI: one workflow, three jobs, a throwaway database from .env.example

- **Decision:** `.github/workflows/ci.yml` runs `lint`, then `unit-tests`, then `api-tests`. The last job copies `.env.example` to `.env`, starts the API and PostgreSQL with Docker Compose (the same way as locally), runs the API and database tests with `-n 4`, then the contract tests, then builds the Allure report even if tests failed. The coverage and Allure reports are uploaded as artifacts.
- **Reason:** each job only starts when the one before passes, so a lint error does not wait for 5 minutes of tests. Using Compose in CI means CI tests the same setup as a local run. The dummy values in `.env.example` are safe to use because the database only lives for one job and nobody else can reach it. The contract tests run after the parallel step and log the admin in once more: 4 + 1 = 5 logins, still inside the limit.
- **Not chosen:** a PostgreSQL `services:` container with the API started by hand (a second way to start the system that local runs never use); GitHub secrets for the test settings (they are not secret); one job with all steps (a lint error would only show after the setup).

## 66. The bug check runs the full suite for each bug, not only the listed tests

- **Decision:** `scripts/check_planted_bugs.py` restarts the API with `PLANTED_BUGS=<id>` and runs the whole suite (`-n 4`) once per bug. A bug counts as caught only if one of the tests listed for it in `docs/PLANTED_BUGS.md` fails. The script also prints how many tests failed in total. The test list is read from the table in `PLANTED_BUGS.md`, so the doc and the check cannot drift apart.
- **Reason:** running only the listed tests would prove the list is right, but would not show what else reacts to the bug. The total count shows how widely the suite notices each bug, and a bug that only an unlisted test catches would still show up in the saved output. Each bug's run starts on an empty database (`docker compose down -v`, then `up`): B13 leaves transfers with no credit row and B07 leaves a self-made admin, and the first try without the reset made the next bugs' runs fail on that old data. Restarting the API also resets the in-memory login limit.
- **Not chosen:** running only the listed tests (faster, about 1 minute in all instead of about 25, but it shows less); turning on all bugs at once with `BUGGY_MODE=1` (one bug can hide another, so it proves nothing per bug).

## 67. Planted bugs are plain if blocks; some bugs need two

- **Decision:** each bug is an `if bugs.Bxx_...:` block with the buggy line, and the correct line in the `else`. B07 (role in register) needs two blocks: one adds the `role` field to the request body, one uses it. B14 picks the `172.16.0.0/12` range in one block at the top of `url_validator.py`. `PLANTED_BUGS` and `BUGGY_MODE` reach the container through `docker-compose.yml`, empty unless set in the shell.
- **Reason:** a reader can see the bug and the fix side by side, and `grep "PLANTED BUG"` finds every one. Empty by default means a normal `docker compose up` has no bugs.
- **Not chosen:** a second "buggy" copy of the code or monkeypatching from the tests (harder to read, and the tests would have to know about the bugs).

## 68. The database CHECK rules stay on in buggy mode

- **Decision:** B01 (overdraft off by one cent) and B04 (zero amount) are not "helped" by removing the `balance_cents >= 0` and `amount_cents > 0` rules in `schema.sql`. With these bugs on, the API passes the bad transfer to the database, the database refuses it, and the client gets 500 instead of a clear 422 or 400.
- **Reason:** that is what would happen in a real system with these bugs: the last line of defense holds, but the API is still wrong (a 500 and an unclear message). The tests catch the wrong status code. It also shows why the database rules exist.
- **Not chosen:** removing the CHECK rules in buggy mode so the money damage really happens (a second kind of switch, outside `bugs.py`).

## 69. Bug reports show raw HTTP from a real buggy-mode run; the capture script is not kept

- **Decision:** each report in `docs/qa/bugs/` shows the key requests as raw HTTP (method, path, headers, JSON body) and the real response from the API with only that bug on, including its `X-Request-ID`. The expected result is the real response of the same request with no bugs. Tokens are replaced by placeholders like `<access token of Alice>`. The responses were captured with a short one-off script, which is not kept in the repo. Setup steps (register, log in, deposit) are written as one line each, not as full requests.
- **Reason:** a developer reading a bug report needs the exact request and what came back, not a test name. Raw HTTP reads the same in any tool (curl, Postman, httpx). The automated check that each bug is caught is already the test suite and `check_planted_bugs.py`; a kept capture script would be a second, smaller test framework to explain. Real tokens are long, expire in 15 minutes and are secrets, so they do not belong in a document.
- **Not chosen:** curl commands (long, and the JSON quoting hides the body); test output as the "actual result" (it shows the assertion, not what the API answered); keeping the capture script in `scripts/`.

## 70. pytest-randomly shuffles the test order in every run

- **Decision:** `pytest-randomly` is in `tests/requirements.txt`, so every pytest run (local and CI) runs the tests in a new random order and prints the seed (`Using --randomly-seed=...`). It was in the plan's tool list but was only added in phase 13, for the stability run.
- **Reason:** a test that only passes because another test ran before it is a hidden bug in the suite. A new order every run finds it; the printed seed lets anyone repeat the exact order. The plugin also resets `random` and Faker to the same seed before each test; that is safe here because the factories make emails and passwords from `uuid4`, which no seed changes.
- **Not chosen:** a fixed order (hides dependencies between tests); shuffling only in the stability run (the normal runs would never see a new order).

## 71. The stability run: 5 full runs with 4 workers, on one growing database

- **Decision:** `scripts/stability_run.sh` runs the full suite 5 times in a row with `-n 4`, each with a new random seed. The database is not emptied between runs. Each run's output is saved in `stability-results/` (git-ignored).
- **Reason:** 4 workers is how the suite is normally run, and it adds load: tests from different files hit the API at the same time. Keeping the data means the later runs work on a database with thousands of users and transfers, so a test that only passes on a nearly empty database (for example one that counts all rows) fails. The whole run takes about 8 minutes.
- **Not chosen:** 5 runs without workers (about 25 minutes, and no load from other tests); emptying the database before each run (hides tests that depend on an empty database).

## 72. The STD is generated from the tests: one row per test function

- **Decision:** `scripts/generate_std.py` lets pytest collect the tests (without running them) and writes `docs/qa/STD.md`: one row per test function, with an id, suite (the folder), title (the function name), expected result (the docstring), priority (set per suite in the script), type (the markers), the number of parametrized cases, and the test's path. Docstrings are read from the source with `ast`, because the contract test's decorators hide its docstring. A test with no docstring stops the script.
- **Reason:** a hand-written test case table goes out of date the first time a test changes. Generated, it always matches the suite, and the count of cases matches pytest's count. One row per function, not per case, keeps it readable: the 12 bad emails of one register test are one test case with 12 inputs. Priority per suite is simple and easy to defend (money and security first); a marker on each of 331 tests would be a lot of noise.
- **Not chosen:** one row per parametrized case (629 rows, many that differ only by an input); a priority marker on each test.
