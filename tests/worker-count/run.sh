#!/usr/bin/env bash
# --record refreshes scalac.tsv. --sample takes a tenth of the programs, --whole takes all.
# The default worker count's builds take four generated padding units past 512 KiB (run.py `padding`).
cd "$(dirname "$0")/../.." || exit 1
. tests/support/jars.sh
export SL=${SL:-$(jar_of scala-library)}
if [ "$#" = 1 ] && [ "$1" = --record ]; then
  exec python3 -B tests/worker-count/record.py
fi
exec python3 -B tests/worker-count/run.py "$@"
