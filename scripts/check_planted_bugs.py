"""Turns on one planted bug at a time and checks that the test suite catches it.

For each bug in the table in docs/PLANTED_BUGS.md:

1. Restart the API with PLANTED_BUGS=<id>, on an empty database. Empty, because some bugs
   leave bad data behind (B13 leaves transfers with no credit row), and the database checks
   of the next run would fail on it.
2. Run the full test suite with 4 workers. PLANTED_BUGS is set for pytest too, because the
   API unit tests import the API code and read the switch themselves.
3. The bug is "caught" if at least one of the tests listed for it in PLANTED_BUGS.md fails.

The pytest output of each run is saved in planted-bugs-results/<id>.txt.
At the end the API is restarted with no bugs (on an empty database), and a table is printed.
This deletes the local test data: the same as `docker compose down -v`.
The exit code is 1 if any bug escaped.

Run it from the repo root, with the API running:
    python scripts/check_planted_bugs.py            all bugs
    python scripts/check_planted_bugs.py B01 B06    only these
"""

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
BUG_LIST = ROOT / "docs" / "PLANTED_BUGS.md"
RESULTS = ROOT / "planted-bugs-results"


def read_bug_list():
    """Return {bug id: [test ids]} from the table rows of PLANTED_BUGS.md.

    A table row starts with "| B01 |". The tests are the `...` parts of the row that
    contain "::", like `tests/api/transfers/test_transfer_rules.py::test_one_cent_over`.
    """
    bugs = {}
    for line in BUG_LIST.read_text().splitlines():
        match = re.match(r"\| (B\d\d) \|", line)
        if match:
            bugs[match.group(1)] = re.findall(r"`([^`]+::[^`]+)`", line)
    return bugs


def start_api(planted_bugs):
    """Start PostgreSQL (empty) and the API with this PLANTED_BUGS value ("" means no bugs)."""
    env = {**os.environ, "PLANTED_BUGS": planted_bugs, "BUGGY_MODE": ""}
    for command in (["down", "-v"], ["up", "-d", "--build", "--wait"]):
        subprocess.run(
            ["docker", "compose", *command], cwd=ROOT, env=env, check=True, capture_output=True
        )


def run_suite(bug_id):
    """Run the full suite with this bug on. Return the ids of the failed tests."""
    env = {**os.environ, "PLANTED_BUGS": bug_id, "BUGGY_MODE": ""}
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-n", "4", "-q", "-p", "no:cacheprovider"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
    )
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"{bug_id}.txt").write_text(result.stdout + result.stderr)
    # pytest's summary has one line per failed test: "FAILED tests/x.py::test_y - message".
    # "ERROR" lines are tests whose setup failed; they count as failed too.
    failed = []
    for line in result.stdout.splitlines():
        if line.startswith(("FAILED ", "ERROR ")):
            failed.append(line.split(" ", 1)[1].split(" - ")[0])
    return failed


def main():
    bugs = read_bug_list()
    chosen = sys.argv[1:] or list(bugs)
    rows = []
    try:
        for bug_id in chosen:
            print(f"{bug_id}: restarting the API with the bug on, then running the suite...")
            start_api(bug_id)
            failed = run_suite(bug_id)
            # A listed test with parameters fails as "test_name[param]", so compare the start.
            listed_failed = [
                test for test in bugs[bug_id] if any(f.startswith(test) for f in failed)
            ]
            caught = len(listed_failed) > 0
            rows.append((bug_id, caught, len(failed), len(listed_failed), len(bugs[bug_id])))
            print(f"    {len(failed)} failing tests; caught: {'yes' if caught else 'NO'}")
    finally:
        print("Restarting the API with no bugs...")
        start_api("")

    print()
    print(f"{'bug':<5} {'caught':<7} {'failing tests':>13} {'listed tests failed':>20}")
    for bug_id, caught, failing, listed_failed, listed in rows:
        print(
            f"{bug_id:<5} {'yes' if caught else 'NO':<7} {failing:>13} "
            f"{f'{listed_failed} of {listed}':>20}"
        )
    caught_count = sum(1 for row in rows if row[1])
    print(f"\n{caught_count}/{len(rows)} bugs caught.")
    return 0 if caught_count == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
