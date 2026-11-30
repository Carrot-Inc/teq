#!/usr/bin/env bash
# TEQ=/path/to/teq constant-val-reads.sh --record|--check|--update [empty output directory]
set -eu
case ${1:-} in
  --record|--check|--update) ;;
  *) echo "usage: $0 --record|--check|--update [empty output directory]" >&2; exit 2 ;;
esac
. "$(dirname "$0")/recorded-table.sh"
cd "$here/../.."
export TMPDIR=$out TEQ_CACHE_DIR=$out/cache LC_ALL=C
. tests/support/jars.sh
export VAL_TEQ=$base
VAL_LIBRARY=$(jar_of scala-library)
VAL_SCALAJS=$(jar_of scalajs-library)
export VAL_LIBRARY VAL_SCALAJS
for jar in "$VAL_LIBRARY" "$VAL_SCALAJS"; do
  [[ -f $jar ]] || { echo "constant-val-reads: missing $jar" >&2; exit 2; }
done
table_judge selftest
table_judge "$table_mode"
