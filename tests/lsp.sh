#!/usr/bin/env bash
# The language server (`teq lsp`, docs/TARGETS.md "The language server"): tests/lsp/driver.mjs
# starts it over a copy of tests/lsp/ws (two projects sharing a root, one for the JVM and one
# for JavaScript with a macro, the teq.lock describing them written by the driver, and a
# file of no project) and of tests/lsp/bare (a root without export), and of tests/lsp/libs
# (projects reading jars with and without their sources jars and an upstream module's products),
# then over the sessions' cap and idle stop and the sbt fallback (tests/lsp/fake-sbt), and checks
# every answer against what the sources say; the builds a newer edit overtakes are driven through
# the server's test hooks (TEQ_LSP_TRACE_FILE, TEQ_LSP_TEST_BARRIER), never by sleeps. Without node, scala-library in the coursier cache (which the JVM
# project needs) or the sources jars the libraries' scenario reads, it fails as incomplete
# validation. Under TEQ_FORK=1 the sessions the server starts build through the parallel typer's
# fork and merge with one worker, their navigation index merged with the rest;
# with the assertion-enabled build the checks' log is the evidence
# that the children forked, the forks its end lines count summed, and a run in which none did
# fails. Then the driver runs again with each session's first full build typed by two and by
# sixteen workers through the merge (`TEQ_SESSION_THREADS`, the state give-way bypassed), whose navigation index holds several workers' records: every answer is checked as at one,
# and the assertion-enabled build's checks' log proves the joins: every session (a `watch` process)
# that typed a program joined its first build's workers, once and at that count, the driver's own
# build kept at one worker, and as many sessions at sixteen as at two. The first pass types every
# session's full builds at the automatic count (tests/support/sessions.sh), its line saying which
# forked. After it, once, the driver's `idleMinute` alone: an idle session's polls over a minute,
# read from the server's trace against the rule, its line giving their count and spacing; its `jarFetch`
# alone: a pinned jar fetched from a repository on the loopback interface, the fetch told in the client's log
# before the transfer ends, its sources fetched beside, and nothing asked of the repository by a second server
# over the same cache; and the sources of the libraries, each scenario alone (`librarySources`, `sourcesFailures`,
# `sourcesHeld`, `sourcesBackoff`, `sourcesPaths`, the last over every request that reaches a library document): a jar's sources found beside it, in coursier's cache or in teq's sources store,
# fetched from a repository on the loopback interface whose every URL is a route of its own (one transfer for the
# binaries that share a sources artifact), and retried after a miss, a failed open, none published, refused
# credentials, a bad checksum or directory, a cut transfer and every request refused, the backoff's waits read
# from the server's trace, never by sleeps.
# `--piece <k>/<n>` runs piece k of n alone (tests/support/pieces.sh): a unit is one of the driver's scenarios at all
# three counts, or one of those run once; the evidence of forks and joins is the whole suite's then, the gate
# summing it over the pieces.
cd "$(dirname "$0")/.."
. tests/support/pieces.sh
# The scenarios run once, at the automatic count: the server's schedule and its transfers are no worker count's.
once='idleMinute jarFetch librarySources sourcesFailures sourcesHeld sourcesBackoff sourcesPaths'
suite_units() {
  sed -n 's/^const scenarios = { \(.*\) }$/\1/p' tests/lsp/driver.mjs | tr -d ' ' | tr ',' '\n' | grep -v -x -E "${once// /|}" | sed 's/$/ auto 2 16/'
  printf '%s auto\n' $once
}
! pieces_option lsp "$1" "$2" || shift 2
[ $# = 0 ] || pieces_usage
TEQ=${TEQ:-./target/release/teq}
TEQ=$(cd "$(dirname "$TEQ")" && pwd)/$(basename "$TEQ")
if ! command -v node > /dev/null; then
  echo "FAIL: no node, which drives the language server (incomplete validation)"
  exit 1
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
. tests/support/sessions.sh
if ! "$TEQ" compiler check tests/lsp/ws/shared/src --target jvm > "$work/jar.log" 2>&1; then
  echo "FAIL: the JVM project does not check under scala-library (incomplete validation): $(tail -1 "$work/jar.log")"
  exit 1
fi
# A jar for the scenario that removes one from a class path and restores it, and another version
# of it for the libraries' scenario, which reads both with their sources jars.
. tests/support/jars.sh
jar=$(jar_of sourcecode)
jar2=$(jar_of sourcecode-0.4.4)
for j in "$jar" "$jar2" "$(jar_of scala-library)"; do
  if [ ! -f "${j%.jar}-sources.jar" ]; then
    echo "FAIL: no sources jar beside $j, which the libraries' scenario reads (incomplete validation)"
    exit 1
  fi
done
if [ "${TEQ_FORK:-}" = 1 ]; then
  export TEQ_VIEW_CHECKS_LOG=$work/checks.log
  : > "$TEQ_VIEW_CHECKS_LOG"
fi
if [ ! -d integrations/vite/node_modules/yaml ] && ! timeout 120 npm --prefix integrations/vite install --legacy-peer-deps --prefer-offline --no-audit --no-fund > "$work/vite-npm.log" 2>&1; then
  echo "FAIL: npm install in integrations/vite, whose lock.js the driver imports (see $work/vite-npm.log)"
  exit 1
fi
# A piece's scenarios of the three counts, every one of them in a whole run, which names none to the driver; the
# driver's own list of scenarios is held to the units.
scenarios=
for s in $(suite_units | cut -d' ' -f1 | grep -v -x -E "${once// /|}"); do piece_has "$s" && scenarios=$scenarios,$s; done
only=()
[ -z "$PIECE" ] || only=(LSP_ONLY="${scenarios#,}" LSP_UNITS="$work/units")
ran() { [ -z "$PIECE" ] || [ -n "$scenarios" ]; }
# tally <log>: a run's counts of checks into the suite's, a run without them one failure.
passed=0
failed=0
tally() {
  local p f
  read -r p f < <(sed -n 's/^\([0-9]*\) passed, \([0-9]*\) failed$/\1 \2/p' "$1" | tail -1)
  passed=$((passed + ${p:-0}))
  failed=$((failed + ${f:-1}))
}
evidence=
status=0
sessions_log "$work/workers.log"
if ran; then
  timeout 330 env "${only[@]}" node tests/lsp/driver.mjs "$TEQ" "$work/run" "$jar" "$jar2" | tee "$work/driver.log"
  status=${PIPESTATUS[0]}
  tally "$work/driver.log"
fi
sessions_forked lsp
unset TEQ_SESSION_WORKERS_LOG
# The idle minute, once: the server's schedule, which the worker count does not touch.
if piece_has idleMinute; then
  timeout 150 env LSP_ONLY=idleMinute ${PIECE:+LSP_UNITS="$work/units"} node tests/lsp/driver.mjs "$TEQ" "$work/idle" "$jar" "$jar2" > "$work/idle.log" 2>&1
  code=$?
  grep -E '^(lsp: an idle|FAIL)' "$work/idle.log"
  echo "lsp: the idle minute: $(tail -1 "$work/idle.log")"
  tally "$work/idle.log"
  [ $code = 0 ] || status=1
fi
# A jar fetched for a session from a repository on the loopback interface, once: the transfer is no worker count's.
if piece_has jarFetch; then
  timeout 150 env LSP_ONLY=jarFetch ${PIECE:+LSP_UNITS="$work/units"} node tests/lsp/driver.mjs "$TEQ" "$work/fetch" "$jar" "$jar2" > "$work/fetch.log" 2>&1
  code=$?
  grep -E '^FAIL' "$work/fetch.log"
  echo "lsp: a jar fetched over the loopback interface: $(tail -1 "$work/fetch.log")"
  tally "$work/fetch.log"
  [ $code = 0 ] || status=1
fi
# The libraries' sources found, fetched and retried, each scenario once.
for s in librarySources sourcesFailures sourcesHeld sourcesBackoff sourcesPaths; do
  piece_has "$s" || continue
  timeout 150 env LSP_ONLY=$s ${PIECE:+LSP_UNITS="$work/units"} node tests/lsp/driver.mjs "$TEQ" "$work/$s" "$jar" "$jar2" > "$work/$s.log" 2>&1
  code=$?
  grep -E '^FAIL' "$work/$s.log"
  echo "lsp: the libraries' sources, $s: $(tail -1 "$work/$s.log")"
  tally "$work/$s.log"
  [ $code = 0 ] || status=1
done
if [ "${TEQ_FORK:-}" = 1 ]; then
  if "$TEQ" --version | grep -q assertions; then
    forks=$(sed -nE 's/^view checks: end [0-9]+: (typed|not typed), ([0-9]+) forks.*/\2/p' "$TEQ_VIEW_CHECKS_LOG" | awk '{ n += $1 } END { print n + 0 }')
    echo "lsp: under TEQ_FORK=1 the sessions forked and merged $forks times"
    evidence="$evidence pos:forks=$forks"
    [ "$forks" -gt 0 ] || [ "$PIECE_N" -gt 1 ] || { echo "FAIL: no session forked under TEQ_FORK=1"; status=1; }
  else
    echo "lsp: under TEQ_FORK=1, the forks unproven: the evidence is the assertion-enabled build's checks' log"
  fi
fi
for n in 2 16; do
  ran || continue
  log=$work/checks-$n.log
  : > "$log"
  env -u TEQ_FORK TEQ_SESSION_THREADS=$n TEQ_STATE_GIVEWAY=off TEQ_VIEW_CHECKS_LOG=$log "${only[@]}" \
    timeout 330 node tests/lsp/driver.mjs "$TEQ" "$work/run-$n" "$jar" "$jar2" > "$work/driver-$n.log" 2>&1
  code=$?
  echo "lsp: the sessions' first builds at $n workers: $(tail -1 "$work/driver-$n.log")"
  tally "$work/driver-$n.log"
  if [ $code != 0 ]; then
    grep -E '^FAIL' "$work/driver-$n.log" | head -5
    status=1
  fi
  if "$TEQ" --version | grep -q assertions; then
    verdict=$(python3 - "$log" "$n" <<'PY'
import re, sys
log, n = sys.argv[1], sys.argv[2]
sessions, joins, typed = set(), {}, set()
for line in open(log):
    if m := re.match(r"view checks: start (\d+) watch ", line):
        sessions.add(m.group(1))
    elif m := re.match(r"view checks: join (\d+): the \S+ namespace, (\d+) workers,", line):
        joins.setdefault(m.group(1), []).append(m.group(2))
    elif m := re.match(r"view checks: end (\d+): typed,", line):
        typed.add(m.group(1))
wrong = [p for p, js in joins.items() if p not in sessions or js != [n]]
unjoined = [p for p in sessions & typed if p not in joins]
print(f"{len(joins)} {len(wrong)} {len(unjoined)} {len(sessions)}")
PY
)
    read -r joined wrong unjoined started <<< "$verdict"
    echo "lsp: $joined of $started sessions joined their first build's $n workers, once each"
    evidence="$evidence pos:joins-$n=$joined"
    { [ "$joined" -gt 0 ] || [ "$PIECE_N" -gt 1 ]; } && [ "$wrong" = 0 ] && [ "$unjoined" = 0 ] || { echo "FAIL: at $n workers $wrong joins not one session's first at that count, $unjoined sessions typed without one"; status=1; }
    if [ -n "${first_joined:-}" ] && [ "$joined" != "$first_joined" ]; then
      echo "FAIL: $joined sessions joined at $n workers, $first_joined at 2"
      status=1
    fi
    first_joined=${first_joined:-$joined}
  fi
done
if [ -n "$PIECE" ] && [ -z "$PIECES_DRY" ] && [ "$(sort "$work/units" 2> /dev/null)" != "$(suite_units | cut -d' ' -f1 | sort)" ]; then
  echo "FAIL: the driver's scenarios are not the units tests/lsp.sh lists: $(sort "$work/units" 2> /dev/null | tr '\n' ' ')"
  status=1
fi
pieces_end $status passed=$passed failed=$failed$evidence
exit $status
