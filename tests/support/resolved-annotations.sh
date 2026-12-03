#!/usr/bin/env bash
# TEQ=/path/to/teq resolved-annotations.sh --record|--check|--update [empty output directory]
# The resolved annotations' evidence harness (tests/resolved-annotations/README.md): each cell's verdict held to
# scalac 3.8.4's record on the JVM and on JavaScript, this compiler's at one and eight workers.
set -eu
case ${1:-} in
  --record|--check|--update) ;;
  *) echo "usage: $0 --record|--check|--update [empty output directory]" >&2; exit 2 ;;
esac
. "$(dirname "$0")/recorded-table.sh"
cd "$here/../.."
. tests/support/jars.sh
RA_LIBRARY=$(jar_of scala-library)
[[ -f $RA_LIBRARY ]] || { echo "resolved-annotations: missing $RA_LIBRARY" >&2; exit 2; }
export RA_TEQ=$base RA_LIBRARY
export TMPDIR=$out TEQ_CACHE_DIR=$out/cache LC_ALL=C
table_judge selftest
table_judge "$table_mode"
