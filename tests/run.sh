#!/usr/bin/env bash
# Runs every tests/cases/*.scala through teq and compares the output with the .expected file.
# Missing .expected files are produced with real Scala (scala-cli, the version below) on the
# JDK the suites run on (`--jvm system`: without JAVA_HOME scala-cli takes a JDK 17 of its own,
# which prints some Float and Double values otherwise than JDK 19 and later); pass --regen to
# redo all.
# A `// teq: <flags>` line in a test passes those flags to teq, a `// jars: <names>` line puts
# those jars on its class path (tests/support/jars.sh); without one of them in the coursier cache
# the test is not run: its skip line, which the gate fails, and no pass. A test whose output depends on
# the platform (doubles print as in Scala.js) carries `//> using platform js`, which scala-cli
# honours; linking takes longer than a JVM run, the first time by a download. A test of the JVM's
# platform, the files and the process JavaScript has none of, carries `//> using platform jvm`:
# its expectation is written as any other's, run from the repository's root, and it does not run
# here (tests/run_interp.sh and tests/run_jvm.sh run it). A test of a departure the lean targets keep
# (docs/internal/DIFFERENCES.md: the std's erased `ClassTag` evidence) is compared with
# tests/lean-expected/<name>.expected here and in tests/run_interp.sh, written by hand; its .expected
# stays scalac's, which tests/run_jvm.sh compares with.
# A test whose expectation is not scalac's output carries `// expected: by hand`: teq's lines where scalac's
# answer is not taken, on every back end. scala-cli never writes it, with --regen or for a missing file; a
# regeneration prints a line for each such test, and one without its file fails.
# The cases expected to fail are tests/pending/cases.txt (tests/support/pending.py): the run fails when a listed
# case passes and when an unlisted one fails; --update takes the cases that pass now out of the list, --add
# writes the unlisted failures in (for the change that brings the cases), and either writes the suite's row of
# the board, tests/board/suites/cases.tsv. A listed case's difference is not printed.
# --threads=<n> sets the worker count for cases without their own --threads flag.
# --known=<file> lists failures for this run (case, two spaces, reason). A listed case that passes fails the run.
# --dir=<directory> runs the programs of another directory the same way, as a suite of the directory's name with
# a list of its own (tests/pending-cases: the programs teq does not pass yet, which no other suite runs); there a
# program without an .expected beside it is skipped, never given one.
cd "$(dirname "$0")/.."
TEQ=${TEQ:-./target/release/teq}
export TZ=UTC  # an archive entry's DOS time is local time: the recorded bytes are UTC's
# Where the outputs and the actual results go, and a case's bound: a binary run under an emulator writes
# beside the native run's and takes longer (bench/cross-ship.sh linux-arm).
out=${TEQ_TEST_OUT:-out/tests}
limit_case=${TEQ_TEST_TIMEOUT:-20}
. tests/support/jars.sh
scala_version=${SCALA_VERSION:-3.8.4}
regen=0
update=
add=
dir=tests/cases
threads=()
known_file=
for arg in "$@"; do
  case $arg in
    --threads=*) threads=(--threads "${arg#--threads=}") ;;
    --known=*) known_file=${arg#--known=} ;;
    --regen) regen=1 ;;
    --update) update=--update ;;
    --add) add=--add ;;
    --dir=*) dir=${arg#--dir=}; dir=${dir%/} ;;
  esac
done
suite=$(basename "$dir")
# TEQ_CASES names the programs of the run alone (tests/support/cases.sh): its line says so, no list is written
. tests/support/cases.sh
cases_filter_begin "$suite" "$dir" TEQ_CASES "$@"
if [ "$dir" = tests/cases ] && [ -z "$CASES_FILTERED" ]; then
  python3 tests/support/alias_parent.py check || exit 1
fi
[ "$dir" = tests/cases ] || out=$out-$suite
mkdir -p "$out"
: > "$out/results.txt"
declare -A listed known
if [ -n "$known_file" ]; then
  [ -r "$known_file" ] || { echo "cannot read $known_file" >&2; exit 2; }
  while read -r name _; do
    [ -n "$name" ] && known[$name]=1
  done < "$known_file"
fi
known_pass=0
while IFS=$'\t' read -r listed_name _; do [ -n "$listed_name" ] && listed[$listed_name]=1; done < <(cat "tests/pending/$suite.txt" 2> /dev/null)
pass=0
fail=0
for src in $(case_sources "$dir" TEQ_CASES); do
  name=$(basename "$src" .scala)
  expected="$dir/$name.expected"
  if [ "$dir" != tests/cases ] && [ ! -f "$expected" ]; then
    echo "skip $name: no .expected beside it"
    printf 'skip %s\tno .expected beside it\n' "$name" >> "$out/results.txt"
    continue
  fi
  by_hand=0
  grep -q -h '^// expected: by hand' "$src" "$src"/*.scala 2>/dev/null && by_hand=1
  if [ $by_hand = 1 ] && [ ! -f "$expected" ]; then
    echo "REF FAIL $name (its expectation is written by hand and is missing)"
    fail=$((fail + 1))
    printf 'fail %s\tno expectation: written by hand and missing\n' "$name" >> "$out/results.txt"
    continue
  fi
  if [ $by_hand = 1 ] && [ $regen = 1 ]; then
    echo "kept $name: its expectation is written by hand"
  fi
  if [ $by_hand = 0 ] && { [ $regen = 1 ] || [ ! -f "$expected" ]; }; then
    limit=120
    oracle_deps=()
    if grep -q -h '^//> using platform js' "$src" "$src"/*.scala 2>/dev/null; then
      limit=300
    else
      while read -r dep; do oracle_deps+=(--dep "$dep"); done < <(dependency_coordinates "$src")
    fi
    if ! timeout $limit scala-cli run "${oracle_deps[@]}" -S "$scala_version" --jvm system "$src" --server=false -q > "$expected" 2> "$out/$name.ref.err"; then
      echo "REF FAIL $name (see $out/$name.ref.err)"
      rm -f "$expected"
      fail=$((fail + 1))
      printf 'fail %s\tno expectation: scala-cli gave none\n' "$name" >> "$out/results.txt"
      continue
    fi
  fi
  [ -f "tests/lean-expected/$name.expected" ] && expected="tests/lean-expected/$name.expected"
  if grep -q -h '^//> using platform jvm' "$src" "$src"/*.scala 2>/dev/null; then
    echo "skip $name: the JVM's platform"
    printf 'skip %s\tthe JVM'"'"'s platform\n' "$name" >> "$out/results.txt"
    continue
  fi
  flags=$(grep -h -o '^// teq: .*' "$src" "$src"/*.scala 2>/dev/null | head -1 | sed 's|^// teq: ||')
  jars_of "$src"
  if [ -n "$JARS_MISSING" ]; then
    echo "skip $name: not in the coursier cache:$JARS_MISSING"
    printf 'skip %s\tnot in the coursier cache:%s\n' "$name" "$JARS_MISSING" >> "$out/results.txt"
    continue
  fi
  [ -n "$JARS_CP" ] && flags="$flags --classpath $JARS_CP"
  if run_js "$limit_case" "$out/$name.js" "$src" "${threads[@]}" $flags > "$out/$name.actual" 2>&1 \
    && diff -q "$expected" "$out/$name.actual" > /dev/null; then
    if [ -n "${known[$name]:-}" ]; then
      echo "$name listed in $known_file but passes: take its line out"
      known_pass=1
    fi
    pass=$((pass + 1))
    printf 'pass %s\n' "$name" >> "$out/results.txt"
  else
    if [ "${TEQ_MERGE_SWEEP:-}" = 1 ] && grep -Fq "the merge left the workers' ids in the merged program:" "$out/$name.actual"; then
      echo "FAIL $name"
      cat "$out/$name.actual"
      exit 1
    fi
    verdict=fail
    if [ -n "${known[$name]:-}" ]; then
      verdict=known
    elif [ -z "${listed[$name]:-}" ]; then
      echo "FAIL $name"
      diff "$expected" "$out/$name.actual" | head -${DIFF_LINES:-10}
    fi
    fail=$((fail + 1))
    printf '%s %s\t%s\n' "$verdict" "$name" "$(diff "$expected" "$out/$name.actual" | grep -m1 '^[<>]' | cut -c1-200 | tr '\t' ' ')" >> "$out/results.txt"
  fi
done
echo "$pass passed, $fail failed"
[ "$known_pass" = 0 ] || exit 1
# A machine without python3 (the floor's container of bench/cross-ship.sh) names TEQ_TEST_PENDING=later: the one
# that started it holds $out/results.txt to the list.
[ "${TEQ_TEST_PENDING:-}" != later ] || exit 0
if [ -n "$CASES_FILTERED" ]; then
  held=$(python3 tests/support/pending.py "$suite" "$out/results.txt" --partial)
  code=$?
  cases_judged "$out/results.txt" || code=1
  printf '%s\n' "$held" | sed '$d'
  cases_line "$(printf '%s\n' "$held" | tail -1)"
  exit $code
fi
python3 tests/support/pending.py "$suite" "$out/results.txt" $update $add
