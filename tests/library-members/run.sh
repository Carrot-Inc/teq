#!/usr/bin/env bash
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
