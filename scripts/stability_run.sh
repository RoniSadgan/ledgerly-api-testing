#!/usr/bin/env bash
# Runs the full test suite 5 times in a row, each time in a new random order.
#
# pytest-randomly shuffles the tests. Each run gets its own seed, printed below, so a failing
# order can be run again with: pytest -n 4 --randomly-seed=<seed>
# The database is not emptied between runs: each run adds its data to the data of the runs
# before, as on a real server.
#
# The output of each run is saved in stability-results/run-<n>.txt.
# The exit code is 1 if any run failed.
#
# Run it from the repo root, with the API running and the virtual environment active:
#     bash scripts/stability_run.sh

RUNS=5
mkdir -p stability-results
failed_runs=0

for run in $(seq 1 $RUNS); do
    seed=$RANDOM
    output="stability-results/run-$run.txt"
    echo "Run $run of $RUNS, seed $seed..."
    if python -m pytest -n 4 -q -p no:cacheprovider --randomly-seed="$seed" \
        > "$output" 2>&1; then
        result="passed"
    else
        result="FAILED"
        failed_runs=$((failed_runs + 1))
    fi
    # The last line of pytest's output is the summary, like "629 passed in 85.12s".
    echo "    $result: $(tail -n 1 "$output")"
done

echo
echo "$((RUNS - failed_runs)) of $RUNS runs passed."
if [ "$failed_runs" -gt 0 ]; then
    exit 1
fi
