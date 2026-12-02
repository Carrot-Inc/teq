#!/usr/bin/env bash
# tests/constraint.sh [--update [--reason CASE/CELL=TEXT ...]] [--self-test] [--only CASE ...] [--jobs N]: the constraint
# suite (tests/constraint/README.md). TEQ names the binary (default target/release/teq).
cd "$(dirname "$0")/.." || exit 2
exec python3 -B tests/constraint/run.py "${TEQ:-target/release/teq}" "$@"
