#!/usr/bin/env bash
# tests/match-reducer.sh [--update [--reason CASE/CELL=TEXT ...]] [--self-test] [--only CASE ...] [--jobs N]
#   [--mutation legacy|disjoint|trace]: the match reducer suite (tests/match-reducer/README.md). TEQ names the binary
# (default target/release/teq).
cd "$(dirname "$0")/.." || exit 2
exec python3 -B tests/match-reducer/run.py "${TEQ:-target/release/teq}" "$@"
