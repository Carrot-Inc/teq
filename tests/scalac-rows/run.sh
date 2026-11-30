#!/usr/bin/env bash
cd "$(dirname "$0")/../.." || exit 1
. tests/support/jars.sh
export SL=${SL:-$(jar_of scala-library)}
mkdir -p out || exit 1
exec python3 -B tests/scalac-rows/run.py "$@"
