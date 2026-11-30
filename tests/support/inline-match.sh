#!/usr/bin/env bash
# TEQ=/path/to/teq inline-match.sh --record|--check|--update [<empty output directory>]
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
[[ -f $sl ]] || { echo "inline-match: missing $sl" >&2; exit 2; }
INLINE_MATCH_TEQ=$base INLINE_MATCH_LIBRARY=$sl table_judge "$table_mode"
