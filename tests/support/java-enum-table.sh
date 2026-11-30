#!/usr/bin/env bash
# TEQ=/path/to/teq java-enum-table.sh --check|--update [<empty output directory>]: the java.lang.Enum table
# (tests/support/java_enum_table.py, its self-test first). teq's four builds of the table's programs are sampled
# afresh beside scalac's and Scala.js's records kept in java_enum_oracle.json, judged, and the tree's
# java_enum_table.tsv and java_enum_departures.tsv must come out unchanged (exit 1 where either would change);
# --update rewrites them. The selections leg checks the three clients against its kept scalac records.
set -euo pipefail
case ${1:-} in
  --check|--update) ;;
  *) echo "usage: $0 --check|--update [empty output directory]" >&2; exit 2 ;;
esac
cd "$(dirname "$0")/../.."
teq=$(realpath "${TEQ:-target/release/teq}")
[[ -f $teq && -x $teq ]] || { echo "java-enum-table: no executable at $teq" >&2; exit 2; }
if [[ $# == 2 ]]; then
  out=$(realpath -m "$2")
  [[ ! -e $out || -z $(ls -A "$out") ]] || { echo "java-enum-table: output directory must be empty: $out" >&2; exit 2; }
  rmdir "$out" 2> /dev/null || true
else
  mkdir -p out/java-enum-table
  out=$(mktemp -d out/java-enum-table/run.XXXXXXXX)
  out=$(realpath "$out")
  trap 'rm -rf -- "${out:?}"' EXIT
  rmdir "$out"
fi
python3 -B tests/support/java_enum_table.py "$1" --teq "$teq" --out "$out"
. tests/support/jars.sh
python3 -B tests/support/java_enum_selections/check.py --check "$teq" "$out/selections" \
  "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" "$(jar_of scala-java-time)" | tee "$out/selections.log"
n='[1-9][0-9]*'
grep -Eq "^java-enum-selections self-test: passing-listed=$n changed-observation=$n changed-oracle=$n missing-record=$n unlisted=$n malformed-line=$n reordered=$n$" "$out/selections.log"
