#!/usr/bin/env bash
# --record scalac and --record scalajs replace their oracle. --add records new differences.
# --bytes BASE HEAD prints the two compilers' JavaScript sizes and let-count deltas.
set -eu
cd "$(dirname "$0")/.."
if [[ ${1:-} == --bytes ]]; then
  exec python3 -B tests/eval-order/run.py "$@"
fi
. tests/support/jars.sh
library=$(jar_of scala-library)
[[ -f $library ]] || { echo "eval-order: missing scala-library 3.8.4" >&2; exit 1; }
exec python3 -B tests/eval-order/run.py "$library" "$@"
