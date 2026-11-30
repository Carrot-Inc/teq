#!/usr/bin/env bash
cd "$(dirname "$0")/../.." || exit 1
. tests/support/jars.sh
export SL=${SL:-$(jar_of scala-library)}
mkdir -p out || exit 1
if [[ ${1:-} != --record ]]; then
  if ! report=$(python3 -B tests/watch-unchanged/run.py --self-test); then
    printf '%s\n' "$report"
    exit 1
  fi
  printf '%s\n' "$report"
  counts='watch-unchanged self-test: '
  for kind in admission diagnostic ended fresh listed-table listing missing-binary observation option panic racy record run shared-js signal silence timeout; do
    counts+="$kind [1-9][0-9]*, "
  done
  if ! [[ ${report##*$'\n'} =~ ^${counts%, }$ ]]; then
    echo 'FAIL watch-unchanged: missing or zero self-test plant count'
    exit 1
  fi
  [[ ${1:-} != --self-test ]] || exit 0
fi
exec python3 -B tests/watch-unchanged/run.py "$@"
