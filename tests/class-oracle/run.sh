#!/usr/bin/env bash
# tests/class-oracle/run.sh [--whole --capture DIR] [--self-test] [--list FILE] [--count --master BIN] [--oracle]:
# every class of the cells' sources, this compiler's ($TEQ) against scalac 3.8.4's record, read whole by
# tests/support/class_file_rows.py (run.py).
cd "$(dirname "$0")/../.." || exit 1
exec python3 -I -B tests/class-oracle/run.py "$@"
