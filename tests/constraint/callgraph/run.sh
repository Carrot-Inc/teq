#!/usr/bin/env bash
# run.sh <out dir>: the call graph of dotty 3.8.4's constraint handling, computed (RULES.md). $SCALA3 is a scala3
# checkout holding the tag 3.8.4; $TEQ_TREE, when set, a teq checkout whose src/typer units.md's equality callers are
# read from (units.md is written only then). Exit 1 when an ambiguous reference could change the closure.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=${1:?usage: run.sh <out dir>}
: "${SCALA3:?SCALA3 names a scala3 checkout holding the tag 3.8.4}"
mkdir -p "$out"
python3 -I -B "$here/extract.py" "$SCALA3" "$out"
python3 -I -B "$here/closure.py" "$out" "$here/entries-spec.tsv"
python3 -I -B "$here/units.py" "$out" | tee "$out/units.log"
python3 -I -B "$here/rows.py" "$out" > "$out/rows-summary.txt"
python3 -I -B "$here/landing.py" "$out" > "$out/landing.log"
python3 -I -B "$here/check.py" --self-test "$out"
python3 -I -B "$here/check.py" "$out"
[ -z "${TEQ_TREE:-}" ] || python3 -I -B "$here/units_md.py" "$out" "$TEQ_TREE"
open=$(($(wc -l < "$out/open-ambiguous.tsv") - 1))
[ "$open" -eq 0 ] || { echo "run.sh: $open ambiguous references could change the closure (open-ambiguous.tsv)"; exit 1; }
