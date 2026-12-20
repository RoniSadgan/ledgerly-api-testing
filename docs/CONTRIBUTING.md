# Contributing

How work is done in this project. The goal of the project is to show testing, so the API
stays as small and plain as it can be, and the depth goes into the tests.

## Code

- Keep the code simple enough to read and explain line by line. No clever tricks, and no
  layer, pattern or helper that is used only once.
- The API (`api/`) has only the features in `docs/PLAN.md`. Nothing extra.
- The test framework (`tests/`) tests the API from the outside, over HTTP and SQL. It never
  imports code from `api/`. Only the unit tests in `api/tests/unit` may import API code.

## Tests

- Every test has a one-line docstring that says what it checks. `docs/qa/STD.md` is built from
  these docstrings by `scripts/generate_std.py`; run it again after adding or changing tests.
- Every test creates its own data through the API, so tests can run in any order and in
  parallel.
- A new test must check something that no other test checks already.

## Commits

- Small commits, one logical change each, with a clear message that says what changed.
- Before each commit, run lint and the full suite (with the API running):

  ```bash
  ruff check .
  ruff format --check .
  pytest -n 4
  ```

## Decisions

When you make a design choice that someone might later ask "why?" about, add a short entry to
`docs/DECISIONS.md`: the decision, the reason, and the option that was not chosen.

## Settings and secrets

No real secrets in the repository. Settings live in `.env`, which git ignores. `.env.example`
lists every setting with a safe dummy value; copy it to `.env` to start.

## Buggy mode

The API can run with planted bugs switched on, to prove that the tests catch them.

- All switches are read in one file, `api/app/bugs.py`, one constant per bug.
- In the code, each bug is a short `if bugs.Bxx_...:` block marked `# PLANTED BUG Bxx`, right
  next to the correct code. No other tricks.
- With no environment variables set, there are no bugs. CI never turns them on.
- Tests never read `BUGGY_MODE` or `PLANTED_BUGS`, and never skip or change what they do
  because of them. A test must catch a bug only by seeing the API behave wrongly.
- Every planted bug is listed in `docs/PLANTED_BUGS.md` with the tests that catch it, and has
  a bug report in `docs/qa/bugs/`.

## Docs

Plain, normal language. No emoji, no marketing phrases.
