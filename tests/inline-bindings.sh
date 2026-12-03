#!/usr/bin/env bash
# tests/inline-bindings.sh [--self-test] [--update] [--add] [--suite where|receiver] [--jobs <n>] [--cells <a,b>]: an
# inline method of a static object called through a receiver expands as scalac 3.8.4 expands it, on every target. Two
# tables of cells, each a library file and a client file (tests/inline-bindings/gen.py, written into
# out/inline-bindings/): where in the inline body a reference to the class's `this` stands (where: 1,285 cells, 7,710
# legs), and what the body reads through which receiver (receiver: 487 cells, 5,844 legs). Each cell's legs are run
# by teq (tests/inline-bindings/run.py: built whole, against the library's products, against the library's jar as teq
# and as scalac write it; on the JVM, JavaScript and the interpreter) and judged against scalac's answers,
# tests/inline-bindings/oracle/<table>.tsv (judge.py). A cell passes when every leg prints scalac's output (a cell
# scalac refuses is judged `scalac REFUSES` on every leg, a failure); the cells expected to fail are
# tests/pending/inline-<table>.txt (tests/support/pending.py), each with its legs' verdicts in a fixed order, and a
# listed cell is held to its line leg by leg (judge.py --hold): a leg whose verdict differs from its line fails the run.
# --update takes out the cells that pass now and writes again the line of a listed cell whose changed legs are all
# now as scalac (a leg away from as-scalac, or from one failing verdict to another, is never written by a flag); --add
# writes in the failing cells the list lacks (the first list is written by --add). A cell with a leg not judged (past
# its bound, a panic, a jar missing), listed or not, fails the run, named, its line kept; no flag writes it. A run
# whose records the judge finds a problem in (a record missing, cut, stray, holding a machine's path) is held to no
# list and fails; one whose records the runner did not make whole (its own error, a binary changed during the run)
# fails and is held to the list as it is, neither --update nor --add written.
# The receiver table's scalacjar legs read scalac's library jars: compiled once by tests/inline-bindings/scalac.py
# --lib-jars and kept while their sources are the same, or read from SCALAC_JARS, a directory of <cell>.jar.
# The self-tests of the judge, the runner, the oracle's tools and the cost programs' generator (perf/gen.py) run
# first, every time; --self-test runs them alone. INLINE_BINDINGS_ONLINE=1 (the GitHub gate's job) fetches scalac's
# compiler into the coursier cache first (`cs fetch`), which the receiver table's library jars are compiled by.
# --cells runs those cells of one suite alone, held to no list. --jobs: the cells run at once (default 4). Without
# node, java or scala-library's jar nothing runs, and the run fails, naming what is missing; a judged run of zero cells
# fails too. --add refuses a cell the board holds as passing that fails now (a regression is never written in). TEQ
# names the binary (default: the repository's release build).
cd "$(dirname "$0")/.." || exit 1
root=$PWD
d=tests/inline-bindings
usage="usage: tests/inline-bindings.sh [--self-test] [--update] [--add] [--suite where|receiver] [--jobs <n>] [--cells <a,b>]"
selftest= update= add= suites="where receiver" jobs=4 cells=
while [ $# -gt 0 ]; do
  case $1 in
    --self-test) selftest=1 ;;
    --update) update=--update ;;
    --add) add=--add ;;
    --suite) shift; case $1 in where|receiver) suites=$1 ;; *) echo "$usage" >&2; exit 2 ;; esac ;;
    --jobs) shift; case $1 in ''|*[!0-9]*|0) echo "$usage" >&2; exit 2 ;; esac; jobs=$1 ;;
    --cells) shift; case $1 in ''|-*) echo "$usage" >&2; exit 2 ;; esac; cells=$1 ;;
    *) echo "$usage" >&2; exit 2 ;;
  esac
  shift
done
if [ -n "$cells" ] && [ "$suites" != where ] && [ "$suites" != receiver ]; then
  echo "tests/inline-bindings.sh: --cells needs --suite" >&2
  exit 2
fi
# tools_missing: the runtime tools a run needs that are not there (none: empty).
tools_missing() {
  local m=
  command -v "${NODE:-node}" > /dev/null 2>&1 || m="$m node"
  command -v "${JAVA:-java}" > /dev/null 2>&1 || m="$m java"
  [ -f "${SL:-}" ] || m="$m scala-library-3.8.4"
  echo "${m# }"
}
# The runner's own plant: a missing tool must be named, never a pass.
plant=$(NODE=/nonexistent/node SL=/nonexistent/scala-library.jar tools_missing)
case "$plant" in *node*scala-library*) ;; *) echo "tests/inline-bindings.sh self-test: a missing tool was not named ($plant)" >&2; exit 2 ;; esac
echo "runner self-test: 1 of a missing tool named"
timeout 300 python3 -I -B $d/judge.py --self-test || exit 2
timeout 300 python3 -I -B $d/run.py --self-test || exit 2
timeout 300 python3 -I -B $d/scalac.py --self-test || exit 2
timeout 300 python3 -I -B $d/perf/gen.py --self-test || exit 2
[ -n "$selftest" ] && exit 0
TEQ=${TEQ:-./target/release/teq}
case $TEQ in /*) ;; *) TEQ=$root/$TEQ ;; esac
[ -x "$TEQ" ] || { echo "tests/inline-bindings.sh: no binary $TEQ" >&2; exit 2; }
. tests/support/jars.sh
SL=$(jar_of scala-library)
out=$root/out/inline-bindings
# gen.py writes into a directory that is new or its own (its mark file), and nowhere else
timeout 300 python3 -I -B $d/gen.py "$out" > /dev/null || exit 2
# A missing tool is a failure, never a pass of zero cells (NODE and JAVA name the tools, for the self-test's plant).
missing=$(tools_missing)
if [ -n "$missing" ]; then
  for s in $suites; do
    echo "inline-$s: not run: $missing missing ($(grep -c '"id":' "$out/$s/manifest.json") cells): a failure"
  done
  exit 1
fi
status=0
for s in $suites; do
  t=$out/$s
  rm -rf "$t/records" "$t/build" "$t/tmp" "$t"/table.tsv "$t"/table.md "$t"/record-*.txt "$t"/results-*.txt
  jars=()
  if [ $s = receiver ]; then
    if [ -n "$SCALAC_JARS" ]; then
      jars=(--scalac-jars "$SCALAC_JARS")
    elif [ -n "${INLINE_BINDINGS_ONLINE:-}" ] && ! timeout 900 cs fetch org.scala-lang:scala3-compiler_3:3.8.4 > /dev/null; then
      echo "inline-$s: scala3-compiler 3.8.4 was not fetched (INLINE_BINDINGS_ONLINE): not run"
      status=1
      continue
    elif ! timeout 3600 python3 -I -B $d/scalac.py --lib-jars "$t" --scala-library "$SL"; then
      echo "inline-$s: scalac's library jars were not made (scala3-compiler 3.8.4 in the coursier cache, or a library scalac refuses): not run"
      status=1
      continue
    fi
  fi
  timeout 21600 python3 -I -B $d/run.py "$t" --teq "$TEQ" --scala-library "$SL" --who teq --jobs "$jobs" \
    "${jars[@]}" ${cells:+--cells "$cells"}
  rc=$?
  [ $rc = 0 ] || { echo "inline-$s: the runner's records are not whole (exit $rc)"; status=1; }
  [ $rc -le 1 ] || continue
  timeout 1200 python3 -I -B $d/judge.py "$t" --oracle "$d/oracle/$s.tsv" --binaries teq ${cells:+--cells "$cells"}
  case $? in
    0) ;;
    1) echo "inline-$s: the judge found problems in the records ($t${cells:+/tmp}/table.md): held to no list"; status=1; continue ;;
    *) echo "inline-$s: the judge did not run"; exit 2 ;;
  esac
  if [ -n "$cells" ]; then
    r=$t/tmp/results-teq.txt
    echo "inline-$s: $(grep -c '^pass ' "$r") passed, $(grep -c '^fail ' "$r") failed, $(grep -c '^skip ' "$r") not judged of the cells named (held to no list)"
    continue
  fi
  # each listed cell's legs held to its line, then the list's names (pending.py)
  if [ $rc != 0 ]; then
    echo "inline-$s: held to tests/pending/inline-$s.txt as it is (no --update or --add from a run not whole)"
    timeout 1200 python3 -I -B $d/judge.py "$t" --hold "inline-$s" --binaries teq || status=1
    timeout 120 python3 tests/support/pending.py "inline-$s" "$t/results-teq.txt" || status=1
  else
    timeout 1200 python3 -I -B $d/judge.py "$t" --hold "inline-$s" --binaries teq $update || status=1
    # --add writes in the cells the list lacks, never a cell the board holds as passing that fails now
    if [ -n "$add" ] && ! timeout 120 python3 -I -B $d/judge.py "$t" --refuse-regressions "inline-$s" --binaries teq; then
      status=1
      continue
    fi
    timeout 120 python3 tests/support/pending.py "inline-$s" "$t/results-teq.txt" $update $add || status=1
  fi
done
exit $status
