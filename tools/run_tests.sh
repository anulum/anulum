#!/usr/bin/env bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Commercial license available
# © Concepts 1996–2026 Miroslav Šotek. All rights reserved.
# © Code 2020–2026 Miroslav Šotek. All rights reserved.
# ORCID: 0009-0009-3560-0851
# Contact: www.anulum.li | protoscience@anulum.li
# ANULUM — Every Python test, in parallel processes
#
# usage: tools/run_tests.sh [PROCESSES]     default: one per processor
#
# Each test file runs in a process of its own, and so does each test of the slowest file. The
# run fails when a test fails and also when the number of tests run is not the number found.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

# The script calls itself this way for one process: --one REPORTS FILE PATTERN
if [[ "${1:-}" == --one ]]; then
  exec python3 -m unittest discover -v -s tests -p "$3" -k "$4" > "$(mktemp "$2/XXXXXX.log")" 2>&1
fi

slowest=test_sync_atlas.py
reports="$(mktemp -d)"
trap 'rm -rf "$reports"' EXIT

found="$(python3 -c 'import unittest; print(unittest.defaultTestLoader.discover("tests").countTestCases())')"

# Pairs of lines: the test file, and the pattern of the tests to take from it.
{
  for file in tests/test_*.py; do
    [[ "$(basename "$file")" == "$slowest" ]] || printf '%s\n*\n' "$(basename "$file")"
  done
  sed -nE "s/^    def (test_[A-Za-z0-9_]+)\(.*/$slowest\n*.\1/p" "tests/$slowest"
} > "$reports/plan"

status=0
xargs -d '\n' -n 2 -P "${1:-$(nproc)}" tools/run_tests.sh --one "$reports" < "$reports/plan" || status=$?

cat "$reports"/*.log
ran="$(awk '/^Ran [0-9]+ tests? in/ { total += $2 } END { print total + 0 }' "$reports"/*.log)"
echo "ran $ran of $found tests"
if ((status != 0)) || [[ "$ran" != "$found" ]]; then
  echo "FAILED"
  exit 1
fi
