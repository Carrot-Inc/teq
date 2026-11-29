#!/usr/bin/env bash
cd "$(dirname "$0")/../.." || exit 1
. tests/support/jars.sh
export SL=${SL:-$(jar_of scala-library)}
exec python3 tests/array-classes/run.py "$@"
