#!/usr/bin/env bash
# Runs every tests/cases program through `teq interp` and compares the output with
# the same .expected files as tests/run.sh. The tests whose expectations come from Scala.js (a
# `//> using platform js` directive: doubles print as JS prints them) are compared with
# tests/jvm-expected/<name>.expected, since the interpreter formats numbers as the JVM does;
# without such a file the test is skipped. A `// interp-expected: js` line keeps the Scala.js
# expectation: the interpreter runs the std's JavaScript platform layer, so where that layer is
# a Scala.js library's (scala-java-locales' java.text) its output is Scala.js's. A test with
# tests/lean-expected/<name>.expected, a departure the lean targets keep, is compared with that.
#
# The cases expected to fail are tests/pending/interp.txt (tests/support/pending.py): the run fails when a listed
# case passes, an unlisted one fails, or a listed failure needs a new signal note. `--update` refreshes those
# notes and takes the cases that pass now out of the list, `--add`
# writes the unlisted failures in (for the change that brings the cases), and either writes the suite's row of
# the board, tests/board/suites/interp.tsv, whose passing cases the other suites over them read. Failures are classified:
#   unsupported the interpreter reported an IR shape or a builtin it lacks (exit code 3), or the test depends
#               on a Scala 2 artifact, whose classes the interpreter does not read
#   compile     any other compile failure
#   exception   the program threw
#   output      the program ran and printed something else
#   timeout     the program ran too long
#   signal      the program died by the named signal
# A `// jars: <names>` line puts those jars on the class path (tests/support/jars.sh); a test with
# one of them missing from the coursier cache is not run: no pass, `cannot run` on the board, and a line
# naming it that the gate fails.
# The tests of the JVM's platform (`//> using platform jvm`: files, the process) run here as the
# others do, from the repository's root, where their files go under target/. One of them,
# sys_exit_status, runs a second time with an argument, where it calls `sys.exit(2)`: the status
# has to be 2, its line on stderr out and nothing printed after the call, as scalac's run has it;
# shutdown_hooks runs again ending by `System.exit`, a SIGTERM and an uncaught exception, and
# stdin_lines with lines on its stdin.
# The interpreter runs on the lean std: a case whose `// std:` line names the modes its expectations
# hold under, and not the lean std's, is skipped (tests/run_stdlib.sh leaves out `// std: lean`).
# The programs under tests/using include sources through their headers' directives, which no case
# can (every other suite builds a case alone): each runs once, its output against its .expected.
# Several tests run at once (JOBS, by default the number of cores).
cd "$(dirname "$0")/.."
# The lists are sorted bytewise: `sort -u` and `comm` under a locale's collation would take
# `tail_calls` and `tailcalls` for one name. The character set stays the locale's, which java's
# output encoding follows.
export LC_COLLATE=C
TEQ=${TEQ:-./target/release/teq}
export TZ=UTC  # an archive entry's DOS time is local time: the recorded bytes are UTC's
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}
update=
add=
for arg in "$@"; do
  case $arg in
    --update) update=--update ;;
    --add) add=--add ;;
  esac
done
# TEQ_CASES names the cases of the run alone (tests/support/cases.sh): its line says so, no list is written
. tests/support/cases.sh
cases_filter_begin interp tests/cases TEQ_CASES "$@"
out=out/interp-tests
rm -rf "$out"
mkdir -p "$out"

# A `// os: windows` or `// os: unix` line keeps a case to that system (Git's bash is Windows): on the other
# it is skipped, and its line in the list stands as it is.
case $(uname -s) in MINGW* | MSYS* | CYGWIN*) HERE_OS=windows ;; *) HERE_OS=unix ;; esac
other_os() {
  local os
  os=$(grep -h -o '^// os: [a-z]*' "$1" "$1"/*.scala 2> /dev/null | head -1)
  [ -n "$os" ] && [ "${os#// os: }" != "$HERE_OS" ]
}
export HERE_OS
export -f other_os

run_one() {
  src=$1
  name=$(basename "$src" .scala)
  out=out/interp-tests
  expected="tests/cases/$name.expected"
  sjs=
  if other_os "$src"; then
    echo "skip $name" > "$out/$name.result"
    echo "$name" > "$out/$name.otheros"
    return
  fi
  modes=$(grep -h -o '^// std: .*' "$src" "$src"/*.scala 2> /dev/null | head -1 | sed 's|^// std: ||')
  if [ -n "$modes" ] && [[ " $modes " != *" lean "* ]]; then
    echo "skip $name" > "$out/$name.result"
    echo "$name" > "$out/$name.otherstd"
    return
  fi
  if [ -f "tests/lean-expected/$name.expected" ]; then
    expected="tests/lean-expected/$name.expected"
  elif grep -q -h '^// interp-expected: js' "$src" "$src"/*.scala 2>/dev/null; then
    :
  elif grep -q -h '^//> using platform js' "$src" "$src"/*.scala 2>/dev/null; then
    expected="tests/jvm-expected/$name.expected"
    if [ ! -f "$expected" ]; then
      echo "skip $name" > "$out/$name.result"
      return
    fi
  fi
  flags=$(grep -h -o '^// teq: .*' "$src" "$src"/*.scala 2>/dev/null | head -1 | sed 's|^// teq: ||')
  . tests/support/jars.sh
  jars_of "$src"
  # A Scala.js program's `//> using dep` lines name Scala.js's artifacts, which teq interp checks as the JVM's
  # against --classpath (src/scriptdeps.rs): the run takes those coordinates' JVM jars (deps_jars_of). A test
  # whose dependency is a Scala 2 artifact (Scala.js's test runtimes) is unsupported, not run: the interpreter
  # reads none of its classes, which would stand where the std's ports of them do.
  grep -q -h '^//> using platform js' "$src" "$src"/*.scala 2>/dev/null && sjs=1
  if [ -n "$sjs" ] && grep -q -h '^//> using dep' "$src" "$src"/*.scala 2>/dev/null; then
    deps_jars_of "$src"
    if [ -n "$DEPS_SCALA2" ]; then
      echo "unsupported $name" > "$out/$name.result"
      return
    fi
    JARS_MISSING="$JARS_MISSING$DEPS_MISSING"
    JARS_CP="${JARS_CP:+$JARS_CP:}$DEPS_CP"
  fi
  if ! jars_require "$name"; then
    echo "nojar $name" > "$out/$name.result"
    echo "$name" > "$out/$name.nojar"
    return
  fi
  [ -n "$JARS_CP" ] && flags="$flags --classpath $JARS_CP"
  timeout 30 "$TEQ" interp "$src" $flags > "$out/$name.actual" 2> "$out/$name.err"
  code=$?
  # On Windows a line ends with CRLF, as the JDK's println ends it there.
  if [ $code -eq 0 ] && diff -q $([ $HERE_OS = windows ] && echo --strip-trailing-cr) <(expectation_without_summary "$expected") "$out/$name.actual" > /dev/null; then
    echo "pass $name" > "$out/$name.result"
  elif [ $code -eq 124 ]; then
    echo "timeout $name" > "$out/$name.result"
  elif [ "$code" -gt 128 ] && sig=$(kill -l "$code" 2>/dev/null) && [ -n "$sig" ]; then
    echo "signal $name SIG$sig" > "$out/$name.result"
  elif [ $code -eq 3 ]; then
    echo "unsupported $name" > "$out/$name.result"
  elif [ $code -eq 1 ] && grep -q 'Exception in thread' "$out/$name.err"; then
    echo "exception $name" > "$out/$name.result"
  elif [ $code -eq 1 ] || [ $code -eq 2 ]; then
    if grep -q 'error' "$out/$name.err"; then echo "compile $name" > "$out/$name.result"; else echo "exception $name" > "$out/$name.result"; fi
  else
    echo "output $name" > "$out/$name.result"
  fi
}
export -f run_one
export TEQ

. tests/support/jars.sh
export JARS_FATAL; JARS_FATAL=$(mktemp "${TMPDIR:-/tmp}/jars-fatal.XXXXXX")
case_sources tests/cases TEQ_CASES | xargs -P "$JOBS" -I{} bash -c 'run_one {}'
jars_fatal_check
# a case whose run_one ended before writing its result (killed, out of memory) fails, named
case_sources tests/cases TEQ_CASES | while read -r src; do
  name=$(basename "$src" .scala)
  [ -f "$out/$name.result" ] || echo "noresult $name" > "$out/$name.result"
done

cat "$out"/*.result | sort > "$out/results.txt"
status=0
for kind in unsupported compile exception output timeout signal noresult; do
  names=$(awk -v kind="$kind" '$1 == kind { print $2 ($1 == "signal" ? " (" $3 ")" : "") }' "$out/results.txt" | tr '\n' ' ')
  [ -n "$names" ] && echo "$kind: $names"
done
nojar=$(cat "$out"/*.nojar 2> /dev/null | tr '\n' ' ')
[ -n "$nojar" ] && echo "not run, a jar of theirs not in the coursier cache: $nojar"
cat "$out"/*.otheros 2> /dev/null | sort > "$out/otheros.txt"
otherstd=$(cat "$out"/*.otherstd 2> /dev/null | sort)
skipped=$(grep '^skip ' "$out/results.txt" | cut -d' ' -f2 | sort | comm -23 - "$out/otheros.txt" | comm -23 - <(printf '%s\n' "$otherstd") | tr '\n' ' ')
[ -n "$skipped" ] && echo "skipped (expectations from Scala.js): $skipped"
[ -n "$otherstd" ] && echo "skipped (another std's): $(tr '\n' ' ' <<< "$otherstd")"
otheros=$(tr '\n' ' ' < "$out/otheros.txt")
[ -n "$otheros" ] && echo "skipped (another system's): $otheros"
grep '^pass ' "$out/results.txt" | cut -d' ' -f2 | sort > "$out/passing.txt"
# The run held to the list of the cases expected to fail (tests/support/pending.py): a case that is skipped, or
# not run for a jar the cache lacks, is not judged, and its place in the list stands.
cat "$out"/*.nojar 2> /dev/null | sort > "$out/nojar.txt"
printf '%s\n' "$otherstd" | grep . > "$out/otherstd.txt"
awk 'FILENAME == ARGV[1] { os[$1]; next } FILENAME == ARGV[2] { nojar[$1]; next } FILENAME == ARGV[3] { std[$1]; next }
  $2 in os { print "skip " $2 "\tanother system'"'"'s"; next }
  $2 in std { print "skip " $2 "\tanother std'"'"'s"; next }
  $2 in nojar { print "skip " $2 "\ta jar of its not in the coursier cache"; next }
  $1 == "skip" { print "skip " $2 "\tits expectation is Scala.js'"'"'s"; next }
  $1 == "pass" { print "pass " $2; next }
  { print "fail " $2 "\t" $1 ($1 == "signal" ? " " $3 : "") }' "$out/otheros.txt" "$out/nojar.txt" "$out/otherstd.txt" "$out/results.txt" > "$out/pending.txt"
python3 tests/support/pending.py interp "$out/pending.txt" --refresh-signals ${CASES_FILTERED:+--partial} $update $add || status=1
cases_judged "$out/pending.txt" || status=1
if [ -z "$CASES_FILTERED" ]; then
exit_out=$(timeout 30 "$TEQ" interp tests/cases/sys_exit_status.scala -- exit 2> "$out/sys_exit_status.exit.err")
exit_code=$?
if [ $exit_code != 2 ] || [ "$exit_out" != "before the exit" ] || [ "$(cat "$out/sys_exit_status.exit.err")" != "usage: sys_exit_status" ]; then
  echo "EXIT STATUS: sys_exit_status with an argument exited $exit_code, not 2, printing \"$exit_out\" and \"$(cat "$out/sys_exit_status.exit.err")\""
  status=1
fi
# An exception a thread does not catch is reported on stderr as the JDK reports it (its stack's lines
# aside), the program going on: thread_uncaught's worker.
if grep -qx 'thread_uncaught' "$out/passing.txt" && ! grep -qx 'Exception in thread "worker" java.lang.IllegalStateException: boom' "$out/thread_uncaught.err"; then
  echo "UNCAUGHT: thread_uncaught printed \"$(head -1 "$out/thread_uncaught.err")\" on stderr"
  status=1
fi
# The cases whose expectation holds one run alone run again, with arguments (and stdin): the status
# and stdout of each, scalac's under Scala CLI, written here.
again() {
  local name=$1 want=$2 expected=$3 input=$4
  shift 4
  local actual code
  actual=$(printf '%b' "$input" | timeout 30 "$TEQ" interp "tests/cases/$name.scala" -- "$@" 2> "$out/$name.again.err")
  code=$?
  if [ $code != "$want" ] || [ "$actual" != "$(printf '%b' "$expected")" ]; then
    echo "AGAIN: $name $* exited $code, not $want, printing \"$actual\""
    status=1
  fi
}
hooks='twice: Hook previously registered\nremoved: true\nremoved again: false\nmain runs'
if [ $HERE_OS = unix ]; then
  again shutdown_hooks 3 "$hooks\nthe hook runs" "" exit
  again shutdown_hooks 143 "$hooks\nthe hook runs" "" term
  again shutdown_hooks 1 "$hooks\nfinally\nthe hook runs" "" throw
fi
again stdin_lines 0 'first: one\nsecond: twö\nrest: no end (6)\nafter the end: null -1' 'one\ntwö\nno end' read
# A stream holds no descriptor once closed or its child ended (the reaper closes the child's pipes):
# stream_descriptors again under a limit of 256 descriptors, which 400 kept ones would exceed.
if [ $HERE_OS = unix ]; then
  limited=$( (ulimit -n 256 && timeout 120 "$TEQ" interp tests/cases/stream_descriptors.scala) 2> "$out/stream_descriptors.limited.err")
  if [ "$limited" != "$(cat tests/cases/stream_descriptors.expected)" ]; then
    echo "DESCRIPTORS: stream_descriptors under ulimit -n 256 printed \"$limited\""
    status=1
  fi
fi
# A signal stops a program blocked in a native and runs its hooks, and the library's children die
# with the script: socket_write_signal (a write the peer does not take) and script_owned_signal (the
# child of a blocking `Sh.run`) run with a directory, SIGTERM sent to the process its pid file names a
# second after its ready file is there; each ends with 143 and the JDK's lines, no child left.
signalled() {
  local name=$1 ready=$2 want=$3 dir pid code i
  dir=$(mktemp -d)
  "$TEQ" interp "tests/cases/$name.scala" -- "$dir" > "$out/$name.signal.out" 2> "$out/$name.signal.err" &
  pid=$!
  i=0
  while [ ! -s "$dir/$ready" ] && [ $i -lt 300 ]; do sleep 0.1; i=$((i + 1)); done
  sleep 1
  [ -s "$dir/pid" ] && kill -TERM "$(cat "$dir/pid")" 2> /dev/null
  i=0
  while kill -0 $pid 2> /dev/null && [ $i -lt 100 ]; do sleep 0.1; i=$((i + 1)); done
  if kill -0 $pid 2> /dev/null; then
    kill -KILL $pid
    echo "SIGNAL: $name still ran 10 s after SIGTERM"
    status=1
  fi
  wait $pid
  code=$?
  if [ $code != 143 ] || [ "$(cat "$out/$name.signal.out")" != "$(printf '%b' "$want")" ]; then
    echo "SIGNAL: $name exited $code, not 143, printing \"$(cat "$out/$name.signal.out")\""
    status=1
  fi
  if [ -s "$dir/child" ] && kill -0 "$(cat "$dir/child")" 2> /dev/null; then
    kill "$(cat "$dir/child")"
    echo "SIGNAL: $name left its child running"
    status=1
  fi
  rm -rf "$dir"
}
if [ $HERE_OS = unix ]; then
  signalled socket_write_signal pid 'hook'
  signalled script_owned_signal child 'cleanup-second\ncleanup-first'
  # A signal ends a program that reads, sleeps, waits for a child or accepts, as the JVM's do; one teq's parent left
  # blocked ends the JVM's too, where teq keeps the mask (a listed departure); a SIGTERM still ends a process down to
  # its first thread (tests/support/inherited_signals.py, its plants first).
  if ! { timeout -k 10 600 python3 -B tests/support/inherited_signals.py --self-test && timeout -k 10 600 python3 -B tests/support/inherited_signals.py "$TEQ"; } > "$out/inherited_signals.out" 2>&1; then
    cat "$out/inherited_signals.out"
    status=1
  fi
fi
# The sources a script's header includes (`//> using file`, `//> using files`; tests/using/), which
# tests/cases cannot hold, every other suite building a case alone: each main's output, its exit
# when it is not 0, against its .expected (scalac's under Scala CLI, but where the file says it is
# teq's).
for src in tests/using/*.scala; do
  name=$(basename "$src" .scala)
  actual=$(timeout 30 "$TEQ" interp "$src" 2>&1)
  code=$?
  [ $code = 0 ] || actual="$actual"$'\n'"exit $code"
  if [ "$actual" != "$(cat "tests/using/$name.expected")" ]; then
    echo "USING FILE: $src printed \"$actual\""
    status=1
  fi
done
else
  cases_skipped "sys_exit_status's exit, the cases run again with input and signals, tests/using"
fi
count() { grep -c "^$1 " "$out/results.txt"; }
cases_line "$(count pass) passed, $(count unsupported) unsupported, $(count compile) compile, $(count exception) exception, $(count output) output, $(count timeout) timeout, $(count signal) signal, $(count skip) skipped"
exit $status
