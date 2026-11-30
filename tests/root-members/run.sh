#!/usr/bin/env bash
# TEQ=/path/to/teq tests/root-members/run.sh
# --record captures the two offline Scala 3.8.4 oracles.
# Interpreter worker counts are unverified because interp --time reports only phases.
set -eu
cd "$(dirname "$0")/../.."
export PYTHONDONTWRITEBYTECODE=1
exec python3 tests/root-members/suite.py "$@"
