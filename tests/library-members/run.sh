#!/usr/bin/env bash
# The gate runs `run.sh`: a sample fixed by the fixtures' names (the named and audit fixtures, every 256th module
# in sorted order, no random draw), the first plant of each group and the first option drop of each leg. The
# whole is `tests/all.sh library-members` (every fixture, plant and option drop): run it before a change to this
# suite's tools or to the helpers it reads under tests/support is handed over.
set -eo pipefail
cd "$(dirname "$0")/../.."
. tests/support/jars.sh
export LIBRARY_MEMBERS_SL="$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar"
test -f "$LIBRARY_MEMBERS_SL" || { echo "library-members: missing scala-library 3.8.4"; exit 1; }
export PYTHONDONTWRITEBYTECODE=1
if [ "${1:-}" = --self-test ]; then
  shift
  exec python3 tests/library-members/selftest.py "$@"
fi
exec python3 tests/library-members/run.py "$@"
