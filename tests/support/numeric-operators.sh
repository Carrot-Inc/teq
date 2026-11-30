#!/usr/bin/env bash
# TEQ=/path/to/teq numeric-operators.sh --record|--check|--update [<empty output directory>]
set -eu
case ${1:-} in
  --record|--check|--update) ;;
  *) echo "usage: $0 --record|--check|--update [empty output directory]" >&2; exit 2 ;;
esac
. "$(dirname "$0")/recorded-table.sh"
table_judge selftest
cd "$here/../.."
TMPDIR=$out . tests/support/jars.sh
sl=$(jar_of scala-library)
[[ -f $sl ]] || { echo "numeric-operators: missing $sl" >&2; exit 2; }
NUMERIC_TEQ=$base NUMERIC_LIBRARY=$sl table_judge "$table_mode"
