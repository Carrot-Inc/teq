#!/usr/bin/env bash
# tests/right-assoc/capture.sh [cell-prefix ...]: scalac 3.8.4's lines for the cells of tests/right-assoc/gen.py, the
# suite's expectations. Run by hand where scalac is, when a cell or the generator changes (needs coursier and a JDK):
# each cell built and run by scalac (a build bounded at 300 s, a run at 60 s), its line written to
# tests/right-assoc/expected.tsv (`<cell>\t<kind>\t<line>`: `run` and the output, its lines joined by ` | `, where
# the run exited 0, `crash <exit>` or `timeout` where it did not, or
# `refused` and the first error's `<line>:<column>: <first line of the message>`, the column from 1, where scalac
# exited 1 with an error box: any other end of scalac's build fails the capture, which then writes nothing); for a cell
# whose operator is defined above `run` (or in its Defs.scala), the descriptors of scalac's class files for its definitions alone (the
# methods whose names hold the operator's encoded name, its default getters included), by javap -s -p, to
# tests/right-assoc/descriptors.tsv (`<cell>\t<name descriptor> ; ...`). With prefixes, only the cells they name are
# captured again and the rest of each file is kept, each kept line bound to its cell's sources as they are
# (tests/right-assoc/inputs.tsv, tests/support/inputs.py). SCALA_LIBRARY and SCALAC_CLASSPATH stand for coursier's answers
# where it is not on the path. Writes under out/right-assoc-capture.
set -u
# A record is scalac's answer, not the JVM environment's: options a JVM takes from the environment (a log to stdout among
# them) reach neither scalac nor a run.
unset JAVA_TOOL_OPTIONS _JAVA_OPTIONS JDK_JAVA_OPTIONS
cd "$(dirname "$0")/../.."
cs=${COURSIER:-cs}
# The oracle, defined once in lines.py (ORACLE): scalac's version, its options, the main class run.
V=$(python3 tests/right-assoc/lines.py oracle-version); OPTS=$(python3 tests/right-assoc/lines.py oracle-options)
MAIN=$(python3 tests/right-assoc/lines.py oracle-main); ORACLE=$(python3 tests/right-assoc/lines.py oracle)
SL=${SCALA_LIBRARY:-$("$cs" fetch --classpath --intransitive org.scala-lang:scala-library:$V 2> /dev/null | tail -1)}
SC=${SCALAC_CLASSPATH:-$("$cs" fetch --classpath org.scala-lang:scala3-compiler_3:$V 2> /dev/null | tail -1)}
[ -n "$SL" ] && [ -n "$SC" ] || { echo "right-assoc capture: no scalac $V from coursier"; exit 2; }
python3 tests/support/inputs.py compiler "$ORACLE" "$SC" "$SL" || { echo "right-assoc capture: the compiler is not the oracle's; nothing written"; exit 2; }
out=out/right-assoc-capture
rm -rf "${out:?}"
mkdir -p "$out"
python3 tests/right-assoc/gen.py "$out/table" > "$out/gen.log" || { cat "$out/gen.log"; exit 1; }
export SL SC out OPTS MAIN
capture_one() {
  # every JVM through tests/support/jvm.sh (no performance data, its own logging on stderr); sourced here, as an
  # array does not reach the workers xargs starts
  . tests/support/jvm.sh
  local cell=$1 d=$out/work/$1 dir=$out/table/cells/$1
  local src=$dir/Test.scala
  mkdir -p "$d/sc" "$d/lib"
  # Each status is taken inside a conditional, so that a worker under errexit is not ended by a refusal.
  local built=0
  timeout 300 "${JVM_JAVA[@]}" -cp "$SC" dotty.tools.dotc.Main $OPTS -classpath "$SL" -d "$d/sc" "$dir"/*.scala > "$d/build.log" 2>&1 || built=$?
  if [ "$built" != 0 ]; then
    # A refusal is scalac's exit 1 with an error box (lines.py error-box, the one predicate); any other end (a scalac
    # that cannot start, a crash, its bound) fails the capture, and nothing is recorded.
    if [ "$built" = 1 ] && python3 tests/right-assoc/lines.py error-box < "$d/build.log"; then
      python3 tests/right-assoc/lines.py refused "$cell" < "$d/build.log" > "$d/line"
    else
      echo "$cell: scalac ended $built without an error box: $(head -n 1 "$d/build.log" | cut -c1-160)" > "$d/failed"
    fi
  else
    local code=0
    timeout 60 "${JVM_JAVA[@]}" -cp "$d/sc:$SL" "$MAIN" > "$d/run.out" 2>&1 || code=$?
    [ "$code" = 124 ] && code=timeout
    python3 tests/right-assoc/lines.py run "$cell" "$code" < "$d/run.out" > "$d/line"
    # The definitions alone, for their descriptors: the text above `run`.
    if [ -f "$dir/Defs.scala" ]; then cp "$dir/Defs.scala" "$d/Lib.scala"; else python3 tests/right-assoc/lines.py lib < "$src" > "$d/Lib.scala"; fi
    if [ -s "$d/Lib.scala" ]; then
      # The definitions build where the whole cell built: any other end fails the capture, so that no descriptor row
      # is dropped silently.
      if timeout 300 "${JVM_JAVA[@]}" -cp "$SC" dotty.tools.dotc.Main $OPTS -classpath "$SL" -d "$d/lib" "$d/Lib.scala" > "$d/lib.log" 2>&1; then
        find "$d/lib" -name '*.class' -print0 | sort -z | xargs -0 -r "${JVM_JAVAP[@]}" -s -p > "$d/javap.txt" 2> /dev/null
        python3 tests/right-assoc/lines.py descriptors "$cell" < "$d/javap.txt" > "$d/desc"
      else
        echo "$cell: the definitions' scalac build failed where the cell built: $(head -n 1 "$d/lib.log" | cut -c1-160)" > "$d/failed"
      fi
    fi
  fi
}
export -f capture_one
asked=$(cut -f1 "$out/table/cells.tsv" | { if [ $# -gt 0 ]; then grep -E "^($(IFS='|'; echo "$*"))"; else cat; fi; })
[ -n "$asked" ] || { echo "right-assoc capture: the prefixes $* name no cell; nothing written"; exit 1; }
workers=0
printf '%s\n' "$asked" | xargs -P "${JOBS:-8}" -I{} bash -c 'capture_one "$@"' _ {} || workers=$?
# A failed capture writes nothing: the expectations stay as they were. Every cell asked must have ended with its line
# or its failure: a worker that ended having written neither (killed, or ended by its environment) fails it too.
unwritten=0
for cell in $asked; do
  if [ ! -s "$out/work/$cell/line" ] && [ ! -f "$out/work/$cell/failed" ]; then
    echo "$cell: its worker ended having written no line"; unwritten=$((unwritten + 1))
  fi
done
if ls "$out"/work/*/failed > /dev/null 2>&1 || [ "$unwritten" != 0 ] || [ "$workers" != 0 ]; then
  cat "$out"/work/*/failed 2> /dev/null | head -n 20
  echo "right-assoc capture: $(ls "$out"/work/*/failed 2> /dev/null | wc -l) cells' scalac did not end as a build or a refusal, $unwritten cells' workers wrote nothing, the workers' status $workers; nothing written"
  exit 1
fi
# A kept line (one the prefixes leave out) must be bound to its cell's sources as they are now: one whose sources
# moved is captured again, never carried; then every record is bound to its cell's sources (tests/support/inputs.py).
if [ $# -gt 0 ] && ! python3 tests/support/inputs.py check tests/right-assoc/inputs.tsv tests/right-assoc/expected.tsv "$out/table" "$ORACLE" "$@"; then
  echo "right-assoc capture: kept records are not bound to their sources; nothing written"
  exit 1
fi
# The three files are written staged, each step checked, and moved into the tree only when every step held: a step
# that fails (the merge, the binding, its check) fails the capture, and the tree keeps what it had.
staged=$out/staged
fail() { echo "right-assoc capture: $1 failed; nothing written"; exit 1; }
mkdir -p "$staged" || fail "the staging directory"
cp tests/right-assoc/expected.tsv tests/right-assoc/descriptors.tsv "$staged/" || fail "the staging copy"
python3 tests/right-assoc/lines.py merge "$out" "$staged/expected.tsv" "$staged/descriptors.tsv" "$@" || fail "the merge"
python3 tests/support/inputs.py write "$staged/inputs.tsv" "$staged/expected.tsv" "$out/table" "$ORACLE" || fail "the binding"
python3 tests/support/inputs.py check "$staged/inputs.tsv" "$staged/expected.tsv" "$out/table" "$ORACLE" || fail "the written binding's check"
mv "$staged/expected.tsv" tests/right-assoc/expected.tsv && mv "$staged/descriptors.tsv" tests/right-assoc/descriptors.tsv \
  && mv "$staged/inputs.tsv" tests/right-assoc/inputs.tsv || fail "the move into the tree"
