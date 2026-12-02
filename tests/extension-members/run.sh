#!/usr/bin/env bash
# tests/extension-members/run.sh: the extension-members table on $TEQ (target/release/teq by default), held to its
# lists. gen.py makes the cells from programs/; run.py judges each cell on teq's interpreter, JavaScript and JVM legs,
# and each macro twin on JavaScript and the JVM, against scalac 3.8.4's run; special.py judges the cells with legs of
# their own (Scala.js's run for the export cells; two-module builds in both producer orders). Every record is bound to
# its cell's bytes and the binary; every verdict is held to expected.tsv and expected-special.tsv. A VOID, a stale
# record or any deviation from a list fails the suite. Needs scala-cli (3.8.4, offline cache), node and java.
# The plants (plant.sh, plant-special.sh) check the table itself on this run's records, each kind counted on their
# last lines; the suite requires every kind above zero.
cd "$(dirname "$0")/../.." || exit 2
TEQ=${TEQ:-$PWD/target/release/teq}
T=tests/extension-members
python3 $T/gen.py > /dev/null || { echo "extension-members: gen.py failed"; exit 1; }
# Every JVM the runners start goes through tests/support/jvm.py (no JVM's own line on standard output enters a record):
# its check judges its planted launches first, then this table's files.
python3 tests/support/jvm.py --check "$T" || { echo "extension-members: a runner starts a JVM outside tests/support/jvm.py"; exit 1; }
python3 $T/run.py "$TEQ" tree --jobs "${EXTENSION_MEMBERS_JOBS:-3}" > out/extension-members/run.log 2>&1; a=$?
python3 $T/special.py "$TEQ" tree > out/extension-members/special.log 2>&1; b=$?
tail -n 12 out/extension-members/run.log | grep -E 'deviation|VOID|stale|^    ' | head -n 12
grep -E '^special|^  ' out/extension-members/special.log | head -n 8
main=$(grep -E '^table' out/extension-members/run.log)
dev=$(grep -E 'deviations from' out/extension-members/run.log | grep -oE '[0-9]+$')
echo "extension-members: ${main#table tree }; deviations ${dev:-?}; $(tail -n 1 out/extension-members/special.log | grep -E '^special' || grep -E '^special' out/extension-members/special.log | tail -n 1)"
# The plants on this run's records: each script's last line counts its plants of each kind that went as they must;
# every kind must count above zero, and each script exit 0.
bash $T/plant.sh "$TEQ" > out/extension-members/plant.log 2>&1; c=$?
bash $T/plant-special.sh "$TEQ" > out/extension-members/plant-special.log 2>&1; e=$?
p1=$(tail -n 1 out/extension-members/plant.log); p2=$(tail -n 1 out/extension-members/plant-special.log)
kinds_ok() { # kinds_ok <line> <kind:word>...: each kind named on the line with a count above zero
  local line=$1; shift
  for k in "$@"; do grep -qE "(:|;) ${k%%:*} [1-9][0-9]* ${k#*:}(;|$)" <<< "$line" || { echo "extension-members: plants' kind ${k%%:*} missing or zero"; return 1; }; done
}
[ $c = 0 ] && [ $e = 0 ] && kinds_ok "$p1" control:green binding:red oracle:red judging:red tool:red membership:red \
  && kinds_ok "$p2" control:green binding:red digest:held protocol:red tool:red oracle:red || { echo "extension-members: the plants did not go as they must: $p1 / $p2"; c=1; }
echo "$p1"; echo "$p2"
[ $a = 0 ] && [ $b = 0 ] && [ $c = 0 ] && [ $e = 0 ]
