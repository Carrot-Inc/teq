#!/usr/bin/env bash
# Checks of the gate's harnesses' own decisions, each against a stand-in that fails as a loaded or broken machine
# fails (docs/DEVELOPING.md, "The landing gate"):
#   oracle   tests/modules.sh over its misuse case with scala-cli a stand-in that exits as a timeout (124), is
#            killed (137) or exits 1 before scalac reports (a dependency not resolved offline): each fails the
#            case's negative check with the status in its detail; scalac 3.8.4 itself refuses it (the control).
#   workers  tests/modules.sh over two cases at two at once, the first case's worker killed by its first build: the
#            case fails as one whose worker ended without its counts, the other's lines and counts still printed in
#            the cases' order, and the run exits 1.
#   overerrors  tests/modules.sh over givenrankambiguous with a teq whose build of module b over scalac's module a
#            prints that case's over-scalac-errors.txt (the case passes) and one that prints another refusal (the case
#            fails, the check's difference printed), whether tests/pending/modules.txt lists the case or not.
#   operands tests/java-reader.sh's --sample with no value, with an option for its value, or 0: refused at once with
#            exit 2 and its words, each under a bound, so that a run that waits on the operand fails here.
#   parts    tests/tasty-exec.scala over six programs of its closure with a java whose first part of the
#            regenerations is killed at once: the suite fails, naming the part, its status and its stderr, and keeps
#            its work directory.
#   pairs    bench/pairs.py --self-test: the budget line's CPUs on planted topologies (one thread of each core kept, and
#            as given, said why, for a file missing, unreadable or not parsing, a set of one thread per core already
#            and a call refused), a row over runs of two sets of CPUs refused, a planted over row with the control
#            under it and a green line without one, the aggregate over at a 4-point shift and within at 1.
#   fork-one tests/fork-one.sh --self-test whole: its last line counting its 62 cells, required; a copy with one cell
#            removed says 61 and is refused.
#   mill     tests/mill-export.sh's Mill against tests/mill-export/mill.txt: under --offline a cache without its
#            distributions fails at the start, each named, nothing fetched; a file of other bytes differs, never held.
#   nodes    the runtime line's node and java are bench/runtime-machine.txt's by their recorded paths: with another
#            node first on the PATH, bench/pairs.py's preflight takes the pinned one; a pinned path with nothing
#            there refuses the line (exit 2), and --unpinned takes the PATH's; tests/asymptotics.sh runs the node
#            NODE names and says which.
#   skips    tests/gate.sh's want-of rule over each runner's wording: the by-design skips admitted (Scala.js's
#            expectations, another system's, another std's, a budget of one platform, the JVM's platform, a split
#            watch case of another std or of the JVM alone), the want-of ones refused (a jar, a tool, a note of a
#            check a tool's absence leaves undone).
#   pin      tests/gate.sh's app-fix pin (app_fix_pin) over a repository of a migration commit, a later one and a side
#            branch's: the migration an ancestor of HEAD holds it, the side branch's commit or no commit predates it,
#            and a depth-one clone without the migration commit fails with git's error, never a skip.
#   appfix   bench/app/fix.sh over a stand-in checkout and teq: its check `teq fix --check` alone with the checkout's
#            HEAD as SOURCE_VERSION, a check, the coverage or the fixtures failing failing the line (a check's exit 1
#            among them), a check that writes no record or an empty one failing it though an earlier run's record is
#            there, the copy removed after each run and the checkout untouched.
#   pieces   the long suites' pieces (tests/support/pieces.sh): a run that counted nothing failing, whole and as a
#            piece, for every pieced suite (a dry piece and any count passing), the gate dealing no piece of no units;
#            each of lsp, jvm-watch, modules and split deals every
#            unit it lists to exactly one piece of 1 to 8, in its order, its listing of three the units dealt; the
#            module-only checks and split programs, the programs on both of jvm-watch's lists and the language
#            server's idle minute, jar fetch and libraries' sources among the units; selectors out of range or misspelled refused before
#            any setup, another option refused there too, a piece of no units passed; every listed unit asked for once
#            by the suite's places that run units (PIECES_DRY=1); a unit asked for twice, never or unlisted, a body
#            run twice, never or unasked failing a stand-in suite's piece; the execution identities, each unit's body
#            stamping its name and site as it starts over stand-in binaries (PIECES_STAMP_ONLY=1): every piece of
#            every n of 1 to 8 running each site of each of its units once, the pieces of each n together the whole
#            run's bodies and the whole run's 1/1's (tests/lsp.sh's scenarios each at the automatic count, two and
#            sixteen workers, the idle minute, the jar fetch and the libraries' sources once); on a copy of tests/jvm-watch.sh, a program's body
#            run twice behind its guard, another's dropped behind it, a section's dropped, a retype session called
#            twice and another's call deleted each failing the piece;
#            tests/support/pieces.py's merge summing counters, counting a whole suite's verdict and a failure any
#            piece finds once, summing evidence before its check, and failing on a piece missing, doubled, unexpected,
#            of another number, without its summary or failed; tests/all.sh running the four whole.
#   records  the reference projects' records (bench/reference/records.scala) through bench/reference/ratchet.scala's
#            verbs over a stand-in project in a repository of its own: a baseline from a transcript, its paths the
#            checkout's and its evidence beside it, a rerun within it; an error outside the record failing, printed in
#            full; one gone passing, listed; one twice where the record holds it once, and one fixed beside a new one
#            of its message a line lower, failing; the same errors from another checkout's root passing; an empty or
#            cut transcript, a timeout, a configuration not covered or covered twice, a panic, a daemon gone, a count
#            or an exit not the diagnostics' each failing; a failed run's --record leaving the record as it was; a
#            passing improvement recorded, staged and installed, the check against master's counting it; after it
#            landed, the error reintroduced failing the run and the record widened back failing the check; a record
#            widened beside the run that needs it passing the run and failing the check; a baseline over a record
#            and a migration over unchanged inputs refused, one that moves an accepted error or words it otherwise
#            at its place admitted, one that adds an error, or words one otherwise at another line, under another
#            configuration or twice at one place, refused; new generated inputs failing the run until a migration,
#            admitted with its reason and evidence; a record removed failing the check and its line, a deliberately
#            empty one holding a clean run to none; a configuration whose build failed outright one item of its whole
#            block (a generator's run under teq interp, its diagnostics among it), the next configuration's summary
#            claiming its own, another explanation of the same first line failing; a crash, a panic and an error
#            counted without its diagnostic recorded by no baseline or migration and failing a judged run; a baseline
#            over a configuration covered twice recording nothing; a project's directory removed whole, its pin with
#            its records, failing the check; a head forked before master stepped a record down refused against master
#            until rebased onto it.
#   setup    bench/gate-projects/setup.scala over a stand-in project in a copy of the tree: a machine made ready, its
#            npm fixture deleted and installed again by a second run before the machine is ready again, a run whose
#            checkout fails removing the ready mark.
#   driver   tests/gate.sh over stand-in machines (tests/gate-agent; cargo and rustc stand-ins whose build writes a
#            binary naming the revision asked for and running TEQ), on a copy of this tree in a repository of its
#            own: the first shard's machine builds the head and the others take its binary, one whose
#            copy is spoilt refuses it and builds; the machine whose pool line holds lila is left to the project
#            lines, which fail there without the checkout, and fail as not run without such a machine; a file whose
#            name git quotes mirrored with the head's tree; the eighteen
#            project lines run unnamed on the holder of the five projects, --without leaving one out; --record
#            leaves tests/gate-times.txt as it was after a failing run and records the suites' times after a passing
#            one; the last line is the gate's total; and with five machines the comparison (bench/pairs.py a stand-in
#            in the landing) prepares three, each over the builder's binary, and measures its lines after the shards'
#            suites end on one of them, on three when the recorded times put one machine's end past thirty minutes,
#            on two of the two that GATE_COMPARE_MACHINES leaves it (the third free machine a shard's) when they put it
#            past GATE_COMPARE_TARGET, either setting past its digits or holding one other than ASCII's stopping the
#            gate before a claim; a
#            suites end on one of them (the shards' status read every GATE_POLL_SECONDS throughout), on three when the recorded times put one machine's end past thirty minutes; a
#            run whose only line not passed is a timing line inconclusive records the times; and with tests/lsp.sh a
#            stand-in of six units, its four pieces dealt as lines of their own under the suite's merged row, their
#            times recorded and the suite's left, then read again by the dealer and the comparison's planner beside a
#            planted failure, a killed piece, one past the suite's bound and a skip for want of a jar, each failing
#            the suite, nothing recorded; and a shard whose list holds jvm-assertions builds the assertion-enabled
#            binary beside its suites (the cargo stand-in honours --profile and CARGO_TARGET_DIR) and hands it to the
#            suite as TEQ_CHECKS with its build's log and seconds, cold on a fresh mirror and warm on one holding the
#            binary, a failed build failing the row with the suite not run; and the agent's contract: the stand-ins
#            refuse what the real scripts refuse (tests/gate-agent/contract.txt's usage lines), the gate's start
#            compares a real agent's argument forms with that file (one changed stopping it before a claim, exit 2,
#            naming both lines; the stand-in skipped by name), and a gate stopped by TERM while a shard runs ends that
#            shard by its runner's marker before its claims go, and says so.
#   outcomes the board counts no check that did not run (docs/DEVELOPING.md): tests/support/pending.py over a copy of
#            its lists, a skipped listed check kept on the list, no pass and `cannot run`; one outcome a test (a
#            failure, then not run, then a pass), a `known` one a failure on the board held by its own list; another
#            system's test not run, no earlier machine's pass kept; tests/board/board.py's project rows over a
#            made-up record, an ignored test not run; tests/modules.sh's known list held both ways (a listed check that
#            passes fails the run, under --update it leaves the list); the split watch's opening check failing on a
#            type error and not run without the jar; tests/run_jvm.sh's checks without javap or their jars a skip
#            line each, not run; an empty selection of tests/scala3/run.py and of tests/board/dotty.py failing; an
#            empty results file taking no entry out of a fails-only list (a line naming the check passing does);
#            tests/run_stdlib.sh --update without its jar writing every case cannot run; tests/support/identity.sh
#            counting no program identical whose runs were killed on both sides (a jar's build too), its self-test's
#            line, a run of every build failing alike void by its canary, a program failed alike that the lists pass
#            failing the run and one they fail counted, a program not
#            run for want of its jars failing the run unless IDENTITY_SKIPS lists it, a FAIL line under TEQ_GATE; tests/workers.sh's checks whose
#            command was killed failing with that reason.
#   words    the first words' readers: master's code on the head's output rendered back whole, deciding as on master's
#            (run.py, the typing harness, tests/parser/run.py, bench/app/diagnostics.py; a term named `type X` the
#            pinned row); tests/run_errors.sh
#            holding a placed expectation by a diagnostic's header, never by its text inside a quoted value.
#   board    the conformance board's decision on a neg or warn test (tests/board/dotty.py, neg_or_warn) over made-up
#            sources, records of teq's and oracles of scalac's, no compiler run but teq's where said: diagnostics
#            equal to scalac's passing; one word of a message, a later line of it, a line past its end, a column,
#            a severity, a file, one more, one fewer and another order each failing with its first line; white
#            space inside a line, a
#            full stop, a letter's case, a column of 0 and a message of no line each compared; no entry, an entry of
#            another digest or without one, one not valid and one not stable (or silent on either) `marks` where the
#            marks hold and a failure where they fail, the digest that of every file's bytes; a summary of unprinted
#            warnings equal by count and kind under either compiler's flag, failing by another count or kind, on one
#            side alone, out of its place, as an error or with a second line; the -Werror line on both sides passing,
#            on one side standing for nothing of the other's, and compared where it has a place or more lines; another
#            diagnostic without a place compared whole, its severity too; an info and a build's outcome record changing nothing, an
#            unknown severity on either side compared; a box the reader of scalac's did not read `marks` where all it
#            read is equal (the reader cannot decide), a failure where a read one differs, its own severity, file
#            or line does, or teq gives nothing against it; an identity hash (after a word character, of eight digits at most), a colour sequence and
#            the corpus' own path no part of a message, anything else of it compared; a warn test, its build's failure
#            without a record and an entry of no diagnostic against a warning failing, one without a mark passing on
#            no diagnostic, and one without a mark under an option whose warnings teq does not give failing before
#            the oracle is asked, a .check beside it or not; an oracle of another corpus commit or scalac, without a
#            head, with a test twice, another row's entry or a broken line ending the run; the summary teq itself
#            prints read as one by the judge's pattern and as the build's line of tests/support/jars.sh; and the
#            oracle's own validation (tests/board/oracle.py validate) over a made-up corpus: a row's file of its
#            test validating, an entry twice, one silent on its validity, its stability or its digest and one of
#            another scalac than the head's each failing, a run taking those failures, and the runner itself (a
#            copy of it, with --update --add) ending on such a file with exit 2 and the cause, no list written.
#            And the record the runner keeps of scalac's -Werror error, by teq run as a test's groups are: added
#            once a compilation that warned under --werror, an error beside the warning or not (a test marking both
#            its error and that one holds its marks), a summary of unprinted warnings and a migration warning being
#            warnings; none for an error alone, for an info, without --werror, or where teq's build did not fail
#            (a stand-in teq that takes the flag out); two groups, one a compilation, and none for the group that
#            tells an error alone after one that warned.
#   tools    bench/actions/tools.sh, the gate's cs and scala-cli at pinned versions by their digests, the workflow taking
#            them from it and never from coursier/setup-action (whose apps channel was resolved on Maven Central in every
#            job), its three tries a download 10 s apart and each bounded at 120 s within the step's 900 s: against a
#            stand-in curl, two 429s and then the archives served (both unpacked and runnable, the pinned releases asked
#            again after each refusal, the directory added to GITHUB_PATH), three 429s the bound, cs of another digest
#            refused, scala-cli of another digest refused after a good cs, a try that hangs given up at its bound and tried
#            again, the tries a delay apart, another system refused, and a directory where a tool goes refused (each
#            refusal exit 1, said, nothing of it installed and nothing added to GITHUB_PATH).
# Every run is bounded; the script exits 1 on a failure. Needs the release binary (TEQ), scala-cli and the coursier
# cache the suites read.
cd "$(dirname "$0")/.." || exit 1
. tests/support/pieces.sh
# The units, in the order this script runs them: a group of cells, or one run of the gate's driver that its cells read.
# A piece of them (--piece <k>/<n>; --pieces <n> lists them) runs its units alone, each building the trees it reads
# (need_stand, need_driver); the gate deals the pieces as lines of their own (tests/gate.sh's `pieced`).
suite_units() { printf '%s\n' early pieces-lists pieces-stamps pieces-merge records setup pieces-mutants driver-ship driver-unheld driver-record driver-wait driver-cpus driver-steps driver-checks driver-kind driver-off driver-guest-compare driver-holders driver-held-later driver-unnamed driver-without driver-two-holders driver-record-step driver-compare driver-extra driver-extra-faults driver-keys driver-kept driver-host driver-pieces driver-contract board board-cap outcomes pending-cases tools members-self ref-form-self library-vals-self tail; }
! pieces_option gate-scripts "$1" "$2" || shift 2
pieces_refuse gate-scripts "$@"
[ $# = 0 ] || { echo "tests/gate-scripts.sh: no argument $1" >&2; pieces_usage; }
# a piece's own stamps: the suites this script runs keep theirs apart
export -n PIECES_RAN
export TEQ=${TEQ:-$PWD/target/release/teq}
work=$(mktemp -d "${TMPDIR:-/tmp}/gate-scripts.XXXXXX") || exit 1
trap 'rm -rf "$work"' EXIT
pass=0
fail=0
# check <name> <log> <command...>: the command's success counts; a failure prints the log's last lines.
check() {
  local name=$1 log=$2
  shift 2
  if "$@"; then
    pass=$((pass + 1))
  else
    fail=$((fail + 1))
    echo "FAIL $name"
    [ -f "$log" ] && tail -15 "$log" | sed 's/^/  /'
  fi
}
# Each unit's seconds, from its body's start (piece_ran) to the next unit's or the last check's end, held at the end
# to its bound (tests/support/pieces.py bounds: three times its weight in tests/support/piece-weights.txt, 180 s at
# least), so that a unit grown by minutes fails at its own gate, not as the gate's last shard: a unit over its bound
# fails the suite and is named on the summary's line with its seconds and its bound (`note:units-over`). The weights
# are one machine's seconds on sixteen CPUs, and a machine of fewer multiplies the bound by 16 over its CPUs (a gate's
# units ran up to 2.6 times their weights on eight, within half of six times).
eval "piece_stamp() $(declare -f piece_ran | sed 1d)"
unit_name=
unit_started=0
: > "$work/unit-seconds"
unit_close() {
  [ -z "$unit_name" ] || echo "$unit_name $((SECONDS - unit_started))" >> "$work/unit-seconds"
  unit_name=
}
piece_ran() {
  unit_close
  unit_name=$1
  unit_started=$SECONDS
  piece_stamp "$@"
}
for tool in scala-cli java node python3; do
  command -v $tool > /dev/null || { echo "gate-scripts: no $tool (incomplete validation)"; echo "gate-scripts: 0 passed, 1 failed"; exit 1; }
done
[ -x "$TEQ" ] || { echo "gate-scripts: no binary at $TEQ"; echo "gate-scripts: 0 passed, 1 failed"; exit 1; }

# stand_in <dir> <body>: a scala-cli in <dir> that runs <body> instead of scala-cli.
stand_in() {
  mkdir -p "$1"
  printf '#!/bin/bash\n%s\n' "$2" > "$1/scala-cli"
  chmod +x "$1/scala-cli"
}
# need_stand: the stand-in binaries of the long suites' pieces (a teq whose sessions answer at once and whose builds
# fail, a node that runs the language server's driver as a list of its scenarios, a java and a scala-cli that fail),
# once a run: made where `stand` is not its own directory yet, whatever another unit left in that name.
need_stand() {
  [ "$stand" != "$work/stand" ] || return 0
  stand=$work/stand
  mkdir -p "$stand"
  printf '%s\n' '#!/bin/bash' 'case "$1 $2" in' \
    '  "compiler watch") echo "{\"ok\":false}"; while read -r line; do case $line in quit) exit 0 ;; build*) echo "{\"ok\":false}" ;; esac; done; exit 0 ;;' \
    '  "compiler check") exit 0 ;;' '  "--version "*) echo "teq 0.0.0 stand-in"; exit 0 ;;' 'esac' 'exit 1' > "$stand/teq"
  printf '%s\n' '#!/bin/bash' 'case $1 in tests/lsp/driver.mjs) ;; *) exec "$REAL_NODE" "$@" ;; esac' \
    'names=$(sed -n "s/^const scenarios = { \(.*\) }$/\1/p" tests/lsp/driver.mjs | tr -d " " | tr "," "\n")' \
    '[ -z "$LSP_UNITS" ] || echo "$names" > "$LSP_UNITS"' \
    'for name in $names; do' \
    '  case ,${LSP_ONLY:-}, in *,$name,*) ;; ,,) case $name in idleMinute|jarFetch|librarySources|sourcesFailures|sourcesHeld|sourcesBackoff|sourcesPaths) continue ;; esac ;; *) continue ;; esac' \
    '  [ -z "$PIECES_RAN" ] || echo "$name ${TEQ_SESSION_THREADS:-auto}" >> "$PIECES_RAN"' 'done' 'echo "0 passed, 0 failed"' > "$stand/node"
  for tool in java javap scala-cli; do printf '#!/bin/sh\nexit 1\n' > "$stand/$tool"; done
  chmod +x "$stand"/*
  real_node=$(command -v node)
}
stand=
# the gate's want-of rule (`lacking`), which the skips' and the JVM runner's cells read
source <(sed -n '/^skips=/,/^lacking()/p' tests/gate.sh)

if piece_has early; then
piece_ran early
# An option's missing value is refused before anything runs: a shift past it looped, so each run is bounded.
for a in "--sample" "--sample --allow-missing" "--sample 0"; do
  timeout 20 tests/java-reader.sh $a > "$work/operand.log" 2>&1
  code=$?
  check "operands: java-reader.sh $a refused at once (exit 2)" "$work/operand.log" \
    eval '[ $code = 2 ] && grep -q "^java-reader: --sample needs a positive count" "$work/operand.log"'
done
# The module oracle: a negative check passes on scalac's refusal alone.
stand_in "$work/timeout" 'echo "stand-in: the oracle ran out of time" >&2; exit 124'
stand_in "$work/killed" 'kill -9 $$'
stand_in "$work/resolution" 'echo "Error: Could not resolve org.scala-lang:scala3-compiler_3:3.8.4 offline" >&2; exit 1'
for kind in timeout:124 killed:137 resolution:1; do
  k=${kind%%:*}
  PATH=$work/$k:$PATH timeout 300 tests/modules.sh misuse > "$work/oracle-$k.log" 2>&1
  code=$?
  check "oracle: a stand-in scala-cli's $k (exit ${kind#*:}) refuses the misuse case" "$work/oracle-$k.log" \
    eval '[ $code = 1 ] && grep -q "^FAIL misuse scalac-b$" "$work/oracle-$k.log" && grep -q "^the oracle did not refuse b as scalac: scalac exit ${kind#*:}" "$work/oracle-$k.log" && grep -q "refused 0 misuses" "$work/oracle-$k.log"'
done
timeout 300 tests/modules.sh misuse > "$work/oracle-scalac.log" 2>&1
code=$?
check "oracle: scalac 3.8.4 refuses the misuse case" "$work/oracle-scalac.log" \
  eval '[ $code = 0 ] && grep -q "refused 1 misuses as expected" "$work/oracle-scalac.log"'

# A worker that dies is a failure of its case, never a case dropped.
mkdir -p "$work/killer"
printf '#!/bin/bash\ncase " $* " in *" tests/modules/enumorder/"*) kill -9 $PPID; exit 1 ;; esac\nexec "%s" "$@"\n' "$TEQ" > "$work/killer/teq"
chmod +x "$work/killer/teq"
JOBS=2 TEQ=$work/killer/teq timeout 300 tests/modules.sh enumorder misuse > "$work/workers.log" 2>&1
code=$?
check "workers: a killed worker fails its case and the run" "$work/workers.log" \
  eval '[ $code = 1 ] && [ "$(head -1 "$work/workers.log")" = "FAIL enumorder worker: the case'"'"'s worker ended without its counts (exit 137)" ] && grep -q "^modules: 2 passed, 1 failed, .* refused 1 misuses" "$work/workers.log"'

# A refusal over scalac's classes is held to its file: the right one passes the check, a wrong one fails it. A listed
# case's FAIL lines are not printed, so its failure is read from the list's line and the check's difference.
mkdir -p "$work/overright" "$work/overwrong"
want=tests/modules/givenrankambiguous/over-scalac-errors.txt
printf '#!/bin/bash\ncase " $* " in *"/overe-b "*) cat "%s"; exit 1 ;; esac\nexec "%s" "$@"\n' "$PWD/$want" "$TEQ" > "$work/overright/teq"
printf '#!/bin/bash\ncase " $* " in *"/overe-b "*) echo "stand-in: a wrong refusal"; exit 1 ;; esac\nexec "%s" "$@"\n' "$TEQ" > "$work/overwrong/teq"
chmod +x "$work/overright/teq" "$work/overwrong/teq"
TEQ=$work/overright/teq timeout 300 tests/modules.sh givenrankambiguous > "$work/overright.log" 2>&1
TEQ=$work/overwrong/teq timeout 300 tests/modules.sh givenrankambiguous > "$work/overwrong.log" 2>&1
check "overerrors: the expected refusal over scalac's classes passes the check" "$work/overright.log" \
  eval 'grep -qE "^modules: (1 pass, 0 fail as tests/pending/modules.txt lists|1 listed in tests/pending/modules.txt pass now \(take them out: --update\): givenrankambiguous)$" "$work/overright.log"'
check "overerrors: a wrong refusal over scalac's classes fails the check" "$work/overwrong.log" \
  eval 'grep -qx "FAIL givenrankambiguous over-scalac-errors" "$work/overwrong.log" || { grep -qx "modules: 0 pass, 1 fail as tests/pending/modules.txt lists" "$work/overwrong.log" && grep -qx "> stand-in: a wrong refusal" "$work/overwrong.log"; }'

# Calling through the generic base still prints the same value.
mkdir -p "$work/bridgeclient"
sed 's/def direct(d: D): String = d.get/def direct(d: D): String = (d: G[String]).get/' \
  tests/modules/bridgeowner/b/Use.scala > "$work/bridgeclient/Use.scala"
cat > "$work/bridgeclient/teq" <<'SH'
#!/bin/bash
case " $* " in
  *"/bridgeowner/main.jar "*) set -- "${@:1:$#-1}" "$BRIDGE_CLIENT" ;;
esac
exec "$REAL_TEQ" "$@"
SH
chmod +x "$work/bridgeclient/teq"
BRIDGE_CLIENT=$work/bridgeclient/Use.scala REAL_TEQ=$TEQ TEQ=$work/bridgeclient/teq \
  timeout 300 tests/modules.sh bridgeowner > "$work/bridgeclient.log" 2>&1
code=$?
check "calls: changing the receiver to the generic base fails only the client instruction check" "$work/bridgeclient.log" \
  eval '[ $code = 1 ] && [ "$(grep "^FAIL " "$work/bridgeclient.log")" = "FAIL bridgeowner calls" ] &&
    grep -q "^+call bridgeowner/Use.* direct bridgeowner/G get ()Ljava/lang/Object; invokeinterface$" "$work/bridgeclient.log"'

# A part of tasty-exec's regenerations that dies is reported with its status and stderr.
mkdir -p "$work/parts"
printf '#!/bin/bash\ncase " $* " in *" gate part.0 "*) echo "stand-in: part.0 killed" >&2; kill -9 $$ ;; esac\nexec "%s" "$@"\n' "$(command -v java)" > "$work/parts/java"
chmod +x "$work/parts/java"
PATH=$work/parts:$PATH timeout 600 ./teq interp tests/tasty-exec.scala -- $(grep -v '^#' tests/tasty/exec/closure.txt | head -6) > "$work/parts.log" 2>&1
code=$?
check "parts: a killed part of the regenerations fails the suite with its status and stderr" "$work/parts.log" eval '[ $code = 1 ] &&
  grep -q "^FAIL part 0 of [0-9]*: exit 137, killed by signal 9, after [0-9]* s, 0 of [0-9]* jobs answered; kept in " "$work/parts.log" &&
  grep -q "^  stderr: stand-in: part.0 killed$" "$work/parts.log" && grep -q "no answer from part 0" "$work/parts.log"'
kept=$(sed -n 's/^FAIL part 0 of [0-9]*: .*; kept in //p' "$work/parts.log")
case $kept in */tasty-exec.*) rm -rf "$kept" ;; esac

# The suites that need one node name it, whatever the PATH's order.
mkdir -p "$work/nodes/path" "$work/nodes/pinned"
printf '#!/bin/sh\necho v22.0.0-stand-in\n' > "$work/nodes/path/node"
printf '#!/bin/sh\necho v25.9.0-stand-in\n' > "$work/nodes/pinned/node"
chmod +x "$work/nodes/path/node" "$work/nodes/pinned/node"
PATH=$work/nodes/path:$PATH python3 - "$work/nodes" > "$work/nodes.log" 2>&1 <<'PY'
import os, subprocess, sys
sys.path.insert(0, "bench")
import pairs
d = sys.argv[1]
java = pairs.tool_identity("java")
pinned = os.path.join(d, "pinned", "node")
open(os.path.join(d, "pin"), "w").write(f"node {pinned} v25.9.0-stand-in\n{java}\n")
open(os.path.join(d, "gone"), "w").write(f"node {os.path.join(d, 'gone', 'node')} v25.9.0-stand-in\n{java}\n")
got = pairs.check_runtimes({"unpinned": False}, os.path.join(d, "pin"))
assert got == [f"node {pinned} v25.9.0-stand-in", java], got
got = pairs.check_runtimes({"unpinned": True}, os.path.join(d, "gone"))
assert got[0] == f"node {os.path.join(d, 'path', 'node')} v22.0.0-stand-in", got
try:
    pairs.check_runtimes({"unpinned": False}, os.path.join(d, "gone"))
    raise AssertionError("a pinned node with nothing at its path was taken")
except SystemExit as e:
    assert e.code == 2, e.code
print("pin: ok")
PY
check "nodes: the runtime line runs the pinned node and java by their paths" "$work/nodes.log" grep -q "^pin: ok$" "$work/nodes.log"
printf '#!/bin/sh\n[ "$1" = --version ] && { echo v0-stand-in; exit 0; }\ntouch "%s"\nexit 1\n' "$work/nodes/ran" > "$work/nodes/node0"
chmod +x "$work/nodes/node0"
NODE=$work/nodes/node0 ASYMPTOTICS_BASE=100 timeout 300 tests/asymptotics.sh > "$work/asymptotics.log" 2>&1
check "nodes: tests/asymptotics.sh runs the node NODE names" "$work/asymptotics.log" eval '[ -e "$work/nodes/ran" ] && tail -1 "$work/asymptotics.log" | grep -q "(node v0-stand-in)$"'

# The API's type phase (bench/pairs.py api, the gate's app-api-time) over stand-ins of the two binaries: one command
# line for both sides; within, over and inconclusive by the paired judge; a run that times out, prints no type phase
# or a zero one, or changes the diagnostics fails the line; an input that is not there leaves it not run.
mkdir -p "$work/api"
python3 - "$work/api" > "$work/api.log" 2>&1 <<'PY'
import os, sys
sys.path.insert(0, "bench")
import pairs
d = sys.argv[1]
os.makedirs(os.path.join(d, "app", "src"), exist_ok=True)
open(os.path.join(d, "lib.jar"), "w").close()
open(os.path.join(d, "modules.txt"), "w").write("# the stand-in's module\nsrc\n")
open(os.path.join(d, "classpath.txt"), "w").write(os.path.join(d, "lib.jar") + "\n")
os.environ.update(APP_ROOT=os.path.join(d, "app"), APP_MODULES=os.path.join(d, "modules.txt"),
                  APP_CLASSPATH=os.path.join(d, "classpath.txt"), APP_FLAGS="--werror -Wall")
def standin(name, ms, warning="w.scala:1:2: warning: a stand-in's", sleep=0, phases=True):
    path = os.path.join(d, name)
    report = f"phases\n  lines  1\n  read  1.00 ms\n  parse  2.00 ms\n  type  {ms} ms\n  total  9.00 ms\n" if phases else ""
    open(path + ".err", "w").write(f"{warning}\n  x\n  ^\n1 warning found\nworkers\n  phase: fork  {sleep}.{ms} ms\n{report}")
    open(path, "w").write("#!/bin/bash\n"
        "[ \"$1\" = --version ] && { echo teq 0.1.8 stand-in; exit 0; }\n"
        "[ \"$1 $2\" = 'compiler --help' ] && exit 0\n"
        f"echo \"$*\" >> {path}.args\nsleep {sleep}\ncat {path}.err >&2\n")
    os.chmod(path, 0o755)
    return path
def line(master, head, *options):
    opts, _ = pairs.parse_options(["--out", os.path.join(d, "out"), "--cycles", "3", *options])
    try:
        return pairs.run_line("api", master, head, opts)
    except SystemExit as e:
        return f"exit {e.code}"
m = standin("master", "100.00")
results = {
    "within": line(m, standin("same", "100.00")),
    "over": line(m, standin("slow", "150.00")),
    "inconclusive": line(m, standin("near", "108.00")),
    "diagnostics": line(m, standin("other", "100.00", warning="w.scala:1:2: warning: another")),
    "no phase": line(m, standin("bare", "100.00", phases=False)),
    "zero": line(m, standin("zero", "0.00")),
}
pairs.API_TIMEOUT = 1
results["timeout"] = line(m, standin("late", "100.00", sleep=3))
pairs.API_TIMEOUT = 170
os.environ["APP_MODULES"] = os.path.join(d, "nowhere.txt")
results["no input"] = line(m, m)
os.environ["APP_MODULES"] = os.path.join(d, "modules.txt")
open(os.path.join(d, "classpath.txt"), "w").write(os.path.join(d, "gone.jar") + "\n")
results["no jar"] = line(m, m)
want = {"within": 0, "over": 1, "inconclusive": 3, "diagnostics": 1, "no phase": 1, "zero": 1, "timeout": 1, "no input": "exit 2", "no jar": "exit 2"}
assert results == want, results
args = {open(os.path.join(d, n + ".args")).read().splitlines()[0] for n in ("master", "same", "slow")}
assert len(args) == 1, args
words = args.pop().split()
assert words[:2] == ["compiler", "check"] and "--werror" not in words and "-Wall" in words, words
assert words[-8:] == ["--std", "scala-library", "--target", "jvm", "--all-mains", "--threads", "8", "--time"], words
print("api: ok")
PY
check "api: the API's type phase is judged in pairs and fails closed" "$work/api.log" grep -q "^api: ok$" "$work/api.log"
# The budget line's shape, its records, its control and budget8's aggregate (bench/pairs.py --self-test): planted
# topologies and planted runs, no binary run.
timeout 120 python3 bench/pairs.py --self-test > "$work/pairs-self-test.log" 2>&1
pairs_code=$?
# the self-test exited 0 and its last line counts more than none passed and none failed: a tool that cannot start,
# fails, or checks nothing is never a pass
check "pairs: the budget line's affinity, records, control and aggregate on their plants" "$work/pairs-self-test.log" eval \
  '[ "$pairs_code" = 0 ] && [[ $(tail -1 "$work/pairs-self-test.log") =~ ^pairs\ self-test:\ ([0-9]+)\ passed,\ 0\ failed$ ]] && [ "${BASH_REMATCH[1]}" -gt 0 ]'
# fork-one's self-test whole (tests/fork-one.sh --self-test): its last line counts its cells, and the cell requires
# every one of them, said once; a copy with one cell removed (its first `expect` line), beside the tree's support
# files, says one fewer, and the whole one's log with its count line said twice: each refused by the same requirement.
# fork_one_whole <exit> <log>: the self-test exited 0, its one count line its last, counting its 62 cells, none failed
fork_one_whole() {
  [ "$1" = 0 ] && [ "$(tail -1 "$2")" = "fork-one self-test: 62 passed, 0 failed" ] && [ "$(grep -c '^fork-one self-test: ' "$2")" = 1 ]
}
timeout 120 tests/fork-one.sh --self-test > "$work/fork-one-self-test.log" 2>&1
fork_code=$?
check "fork-one: its self-test exits 0 and runs every cell, its last line counting them" "$work/fork-one-self-test.log" fork_one_whole $fork_code "$work/fork-one-self-test.log"
mkdir -p "$work/fork-one-cut/tests" && ln -sfn "$PWD/tests/support" "$work/fork-one-cut/tests/support"
awk 'cut || !/^ *expect "/ {print; next} {cut = 1}' tests/fork-one.sh > "$work/fork-one-cut/tests/fork-one.sh"
timeout 120 bash "$work/fork-one-cut/tests/fork-one.sh" --self-test > "$work/fork-one-cut.log" 2>&1
cut_code=$?
check "fork-one: a self-test with one cell removed is refused by the same requirement" "$work/fork-one-cut.log" eval \
  '! fork_one_whole $cut_code "$work/fork-one-cut.log" && [ "$(tail -1 "$work/fork-one-cut.log")" = "fork-one self-test: 61 passed, 0 failed" ]'
{ cat "$work/fork-one-self-test.log"; tail -1 "$work/fork-one-self-test.log"; } > "$work/fork-one-twice.log"
check "fork-one: a self-test saying its count twice is refused by the same requirement" "$work/fork-one-twice.log" eval \
  '! fork_one_whole 0 "$work/fork-one-twice.log" && [ "$(grep -c "^fork-one self-test: 62 passed, 0 failed$" "$work/fork-one-twice.log")" = 2 ]'
# mill-export's Mill against the tree's list (tests/mill-export/mill.txt, tests/mill-export/held.py): under --offline,
# the gate's form, a machine whose cache lacks a distribution fails at the start, each missing file named, the last
# line counting the failures, and nothing fetched (a curl that records its calls first on the PATH); a file of the
# right name and other bytes reads as differing, never as held.
mkdir -p "$work/mill/bin" "$work/mill/cache" "$work/mill/dl"
printf '#!/bin/sh\necho "$@" >> "%s/curl-calls"\nexit 1\n' "$work/mill" > "$work/mill/bin/curl" && chmod +x "$work/mill/bin/curl"
PATH=$work/mill/bin:$PATH TEQ_MILL_CACHE=$work/mill/cache MILL_DOWNLOAD_PATH=$work/mill/dl timeout 60 tests/mill-export.sh --offline > "$work/mill-missing.log" 2>&1
code=$?
check "mill-export: a missing distribution fails the gate's form at its start, by name, fetching nothing" "$work/mill-missing.log" eval '[ $code = 1 ] &&
  grep -q "^FAIL mill-export: Mill 1.1.10.s distribution is missing against tests/mill-export/mill.txt" "$work/mill-missing.log" &&
  [ "$(tail -1 "$work/mill-missing.log")" = "mill-export: 0 passed, 3 failed" ] && [ ! -e "$work/mill/curl-calls" ]'
echo planted > "$work/mill/dl/1.1.10-native-linux-amd64"
MILL_DOWNLOAD_PATH=$work/mill/dl TEQ_MILL_CACHE=$work/mill/cache timeout 60 python3 tests/mill-export/held.py --versions 1.1.10 > "$work/mill-differs.log" 2>&1
code=$?
check "mill-export: a distribution of other bytes differs from the tree's list, never held" "$work/mill-differs.log" eval '[ $code = 1 ] &&
  grep -q "^dist 1.1.10 differs " "$work/mill-differs.log"'
# The list itself holds one row per launcher version and per distribution's version and platform: a second row, of
# other bytes or of the same, is refused by name (exit 2), never read in place of the first.
mkdir -p "$work/mill/twice"
cp tests/mill-export/held.py "$work/mill/twice/"
: > "$work/mill-twice.log"
for kind in other same; do
  { cat tests/mill-export/mill.txt
    if [ $kind = other ]; then awk '$1 == "dist" {$5 = "0000000000000000000000000000000000000000000000000000000000000000"; print; exit}' tests/mill-export/mill.txt
    else awk '$1 == "dist" {print; exit}' tests/mill-export/mill.txt; fi; } > "$work/mill/twice/mill.txt"
  row=$(awk '$1 == "dist" {print "dist " $2 " " $3; exit}' tests/mill-export/mill.txt)
  out=$(timeout 60 python3 "$work/mill/twice/held.py" 2>&1)
  code=$?
  [ $code = 2 ] && [ "$out" = "tests/mill-export/mill.txt lists $row twice: one row each" ] || echo "a row twice ($kind bytes): exit $code: $out" >> "$work/mill-twice.log"
done
check "mill-export: a distribution listed twice, of other bytes or the same, is refused by name" "$work/mill-twice.log" eval '[ ! -s "$work/mill-twice.log" ]'
# The gate's form runs with no network (tests/mill-export/no-network.sh, a network namespace of its own): where none can
# be made (unshare refused), where its loopback cannot be brought up, or where the one made has another interface up,
# the helper runs nothing and says why, exit 1. Stand-ins first on the PATH, so that the cells hold on any machine:
# an unshare that refuses; an unshare that runs its command in this machine's own network, with an ip that fails to
# raise the loopback or that lists another interface up.
mkdir -p "$work/mill/nons/refused" "$work/mill/nons/lofail" "$work/mill/nons/eth"
printf '#!/bin/sh\necho "unshare: unshare failed: Operation not permitted" >&2\nexit 1\n' > "$work/mill/nons/refused/unshare"
printf '#!/bin/sh\nwhile [ "$1" != sh ]; do shift; done\nexec "$@"\n' > "$work/mill/nons/lofail/unshare"
cp "$work/mill/nons/lofail/unshare" "$work/mill/nons/eth/unshare"
printf '#!/bin/sh\n[ "$1" = link ] && exit 2\nexit 0\n' > "$work/mill/nons/lofail/ip"
printf '#!/bin/sh\n[ "$1" = link ] && exit 0\nprintf "1: lo: <LOOPBACK,UP>\\n2: eth0: <UP>\\n"\n' > "$work/mill/nons/eth/ip"
chmod +x "$work"/mill/nons/*/unshare "$work"/mill/nons/*/ip
: > "$work/mill-nons.log"
for nons_case in "refused|no network namespace: unshare --user --map-current-user --keep-caps --net: unshare: unshare failed: Operation not permitted" \
  "lofail|no network namespace: its loopback could not be brought up" "eth|no network namespace: interfaces up besides its loopback: lo eth0"; do
  out=$(PATH=$work/mill/nons/${nons_case%%|*}:$PATH timeout 30 tests/mill-export/no-network.sh touch "$work/mill/nons/ran-${nons_case%%|*}" 2>&1)
  code=$?
  [ $code = 1 ] && [ "$out" = "${nons_case#*|}" ] && [ ! -e "$work/mill/nons/ran-${nons_case%%|*}" ] ||
    echo "${nons_case%%|*}: exit $code, ran $([ -e "$work/mill/nons/ran-${nons_case%%|*}" ] && echo yes || echo no): $out" >> "$work/mill-nons.log"
done
check "mill-export: where no network namespace can be made, or the one made is not loopback alone, nothing runs and the helper says why" "$work/mill-nons.log" eval '[ ! -s "$work/mill-nons.log" ]'
# tests/support/jars.sh builds a jar once however many ask for it at once, from the inputs as they stand, and the same
# bytes for the same contents. On a tree of its own (its tests/support: jars.sh and a planted builder's input, which the
# builder reads and writes into its jar's one entry, counting its builds; JARS_PLANT_WAIT holds a build between its read
# of the input and its publication, until a file appears; each asker leaves a mark before it asks, and the cells wait
# for the marks, not for a time, so that a loaded machine cannot change what they see):
# - eight workers asking one missing jar at once (the build held until all eight ask): one path, one build, the entry
#   the input's content;
# - two jars of two names asked at once build side by side (each build held until both have started: under one lock
#   for every name the second starts only after the first ends);
# - the input changed and the jar asked again: rebuilt, the entry the new content;
# - a build that read the old input and publishes after the input changed (to content of the same size, its time
#   set back to the old one's: an edit inside one tick of the file system's clock): a worker that waited for it builds anew
#   from the new input, never taking the stale jar; the same where jar_of is asked from a directory holding none of
#   the inputs (its fingerprint empty, which matches no build);
# - a build that fails: the asker fails with it and nothing is handed on, a later ask builds;
# - a cold ask under `set -e`: the jar's path, exit 0;
# - the controls: the builder run unlocked eight times builds eight times; two plain builds a second apart differ, the
#   published one rebuilt keeps its digest.
jt=$work/jars-tree
mkdir -p "$jt/tests/support" "$jt/tmp" && cp tests/support/jars.sh "$jt/tests/support/" && printf 'first\n' > "$jt/tests/support/plant-input.txt"
cat > "$work/jars-plant.sh" << 'EOF'
cd "$1" || exit 1
export TMPDIR=$2
. tests/support/jars.sh
# JARS_PLANT_FROM: the directory the jar is asked from (the tree's by default), JARS_PLANT_INPUT the input's path
cd "${JARS_PLANT_FROM:-.}" || exit 1
plant_build() {  # plant_build <name> <publish or plain>: a jar of one entry, the input's content, its build counted
  local jar=$scratch/$1.jar content
  echo "start $1 $(date +%s%N)" >> "$TMPDIR/builds"
  content=$(cat "${JARS_PLANT_INPUT:-tests/support/plant-input.txt}")
  [ -z "${JARS_PLANT_WAIT:-}" ] || { : > "$TMPDIR/read"; while [ ! -e "$JARS_PLANT_WAIT" ]; do sleep 0.05; done; }
  [ -z "${JARS_PLANT_SLEEP:-}" ] || sleep "$JARS_PLANT_SLEEP"
  [ -z "${JARS_PLANT_FAIL:-}" ] || return 1
  python3 -c 'import sys, time, zipfile
with zipfile.ZipFile(sys.argv[1], "w") as z:
    z.writestr(zipfile.ZipInfo("a/entry.txt", date_time=time.localtime()[:6]), sys.argv[2])' "$jar.$$" "$content" || return 1
  if [ "$2" = plain ]; then mv -f "$jar.$$" "$jar"; else jar_publish "$jar.$$" "$jar"; fi
  echo "end $1 $(date +%s%N)" >> "$TMPDIR/builds"
  echo "$jar"
}
jar_of_unlocked() { case $1 in plant | plant-b) plant_build "$1" publish ;; plant-plain) plant_build plant-plain plain ;; *) echo "unknown jar $1" >&2; exit 2 ;; esac; }
case $3 in
  locked) : > "$TMPDIR/asking.$$"; jar_of "${4:-plant}" ;;
  unlocked) jar_of_unlocked plant ;;
  plain) jar_of_unlocked plant-plain ;;
  strict) set -e; jar_of plant; echo "strict exit 0" ;;
esac
EOF
entry() { python3 -c 'import sys, zipfile; print(zipfile.ZipFile(sys.argv[1]).read("a/entry.txt").decode(), end="")' "$1" 2> /dev/null; }
asked() { bash "$work/jars-plant.sh" "$jt" "$jt/tmp" "$@"; }
builds() { grep -c '^start ' "$jt/tmp/builds" 2> /dev/null || echo 0; }
# until <n> <what>: wait, ten seconds at most, until n askers have left their mark (asking) or n builds have started
until_n() {
  local _
  for _ in $(seq 200); do
    case $2 in asking) [ "$(find "$jt/tmp" -maxdepth 1 -name 'asking.*' | wc -l)" -ge "$1" ] && return 0 ;; started) [ "$(builds)" -ge "$1" ] && return 0 ;; esac
    sleep 0.05
  done
  return 1
}
: > "$work/jars-once.log"
fresh_scratch() { rm -rf "${jt:?}/tmp" && mkdir -p "$jt/tmp"; }
# eight at once
fresh_scratch
for i in 1 2 3 4 5 6 7 8; do JARS_PLANT_WAIT=$jt/tmp/go asked locked > "$jt/tmp/out.$i" 2>&1 & done
until_n 8 asking
sleep 1  # from an asker's mark to its first look at the jar's stamp: one statement
touch "$jt/tmp/go"
wait
paths=$(cat "$jt"/tmp/out.* | sort -u | wc -l)
jar=$(head -1 "$jt/tmp/out.1")
[ "$paths" = 1 ] && [ "$(builds)" = 1 ] && [ "$(entry "$jar")" = first ] || echo "eight at once: $paths paths, $(builds) builds, entry '$(entry "$jar")'" >> "$work/jars-once.log"
# two names at once, side by side
fresh_scratch
JARS_PLANT_WAIT=$jt/tmp/go asked locked plant > /dev/null 2>&1 &
JARS_PLANT_WAIT=$jt/tmp/go asked locked plant-b > /dev/null 2>&1 &
until_n 2 started
touch "$jt/tmp/go"
wait
[ "$(builds)" = 2 ] && [ "$(head -2 "$jt/tmp/builds" | grep -c '^start ')" = 2 ] ||
  echo "two names at once: $(builds) builds, not side by side: $(cut -d' ' -f1,2 "$jt/tmp/builds" | tr '\n' ',')" >> "$work/jars-once.log"
# the input changed, the jar asked again
printf 'second\n' > "$jt/tests/support/plant-input.txt"
jar=$(asked locked)
[ "$(entry "$jar")" = second ] || echo "the input changed: the jar holds '$(entry "$jar")'" >> "$work/jars-once.log"
# race <what> [env...]: a build that read the old input, the input changed before it publishes (the same size, its time
# set back), a worker waiting for it: the waiter builds anew and is handed the new input's jar
race() {
  local what=$1 holder waiter
  shift
  fresh_scratch
  printf 'old\n' > "$jt/tests/support/plant-input.txt"
  env "$@" JARS_PLANT_WAIT="$jt/tmp/release" bash "$work/jars-plant.sh" "$jt" "$jt/tmp" locked > "$jt/tmp/holder" 2>&1 &
  holder=$!
  for _ in $(seq 200); do [ -e "$jt/tmp/read" ] && break; sleep 0.05; done
  touch -r "$jt/tests/support/plant-input.txt" "$jt/tmp/when"
  printf 'new\n' > "$jt/tests/support/plant-input.txt"
  touch -r "$jt/tmp/when" "$jt/tests/support/plant-input.txt"
  env "$@" bash "$work/jars-plant.sh" "$jt" "$jt/tmp" locked > "$jt/tmp/waiter" 2>&1 &
  waiter=$!
  until_n 2 asking
  sleep 1
  touch "$jt/tmp/release"
  wait "$holder" "$waiter"
  [ "$(entry "$(cat "$jt/tmp/waiter")")" = new ] && [ "$(builds)" = 2 ] ||
    echo "the input changed under a build ($what): the waiter's jar holds '$(entry "$(cat "$jt/tmp/waiter")")', $(builds) builds" >> "$work/jars-once.log"
}
race "asked from the tree"
mkdir -p "$jt/elsewhere"
race "asked from a directory holding none of the inputs" JARS_PLANT_FROM="$jt/elsewhere" JARS_PLANT_INPUT="$jt/tests/support/plant-input.txt"
# a build that fails
fresh_scratch
JARS_PLANT_FAIL=1 asked locked > "$jt/tmp/failed" 2>&1
failed_code=$?
jar=$(asked locked)
[ "$failed_code" != 0 ] && [ ! -s "$jt/tmp/failed" ] && [ "$(entry "$jar")" = new ] && [ "$(builds)" = 2 ] ||
  echo "a failed build: exit $failed_code, it printed '$(cat "$jt/tmp/failed")'; then $(builds) builds, the entry '$(entry "$jar")'" >> "$work/jars-once.log"
# a cold ask under set -e
fresh_scratch
out=$(asked strict 2>&1)
[[ "$out" == *"strict exit 0"* ]] || echo "a cold ask under set -e: $out" >> "$work/jars-once.log"
# the controls: unlocked, eight builds; a plain build's bytes move with its time, a published one's do not
fresh_scratch
for i in 1 2 3 4 5 6 7 8; do asked unlocked > /dev/null 2>&1 & done
wait
[ "$(builds)" = 8 ] || echo "unlocked, eight at once: $(builds) builds, not 8" >> "$work/jars-once.log"
fresh_scratch
jar=$(asked locked) && d1=$(sha256sum < "$jar" | cut -c1-64)
sleep 1
jar=$(asked locked) && d2=$(sha256sum < "$jar" | cut -c1-64)
p1=$(asked plain) && e1=$(sha256sum < "$p1" | cut -c1-64)
sleep 2
p2=$(asked plain) && e2=$(sha256sum < "$p2" | cut -c1-64)
[ -n "$d1" ] && [ "$d1" = "$d2" ] && [ -n "$e1" ] && [ "$e1" != "$e2" ] ||
  echo "the bytes: published $d1 then $d2, plain $e1 then $e2" >> "$work/jars-once.log"
check "jars: one build for eight askers, two names side by side, a changed input rebuilt, no waiter handed a jar of older inputs (inputs found or none), a failed build handed on to none, a cold ask under set -e, the same bytes rebuilt; unlocked eight builds" "$work/jars-once.log" \
  eval '[ ! -s "$work/jars-once.log" ]'
# The fingerprint reads what the builders read: every path under tests/ or src/ that a code line of jars.sh names
# lies in one of its jar_input_paths; a copy of jars.sh with a builder line reading a path outside them (planted)
# reports that path and no other.
uncovered() {  # uncovered <jars.sh>: the paths under tests/ or src/ its code lines name that none of its jar_input_paths holds
  local roots p r
  roots=$(cd "$work" && TMPDIR=$work bash -c '. "$1" > /dev/null 2>&1 && printf "%s\n" $jar_input_paths' _ "$1") || return 1
  [ -n "$roots" ] || { echo "(no jar_input_paths)"; return; }
  grep -vE '^[[:space:]]*#' "$1" | grep -oE "(^|[[:space:]\"'(=])(tests|src)/[A-Za-z0-9_.\$/-]+" | sed -E "s|^[[:space:]\"'(=]||" | LC_ALL=C sort -u |
    while read -r p; do
      for r in $roots; do case $p in "$r" | "$r"/*) continue 2 ;; esac; done
      echo "$p"
    done
}
cp tests/support/jars.sh "$work/jars-planted.sh" && printf 'planted_reader() { cat tests/planted/input.txt src/planted.rs; }\n' >> "$work/jars-planted.sh"
# and what a tool writes beside a source (a directory the .gitignore names: .scala-build, __pycache__) leaves the
# fingerprint as it was, where a source added moves it (on the plant's tree, the tree's .gitignore copied in)
fingerprint() { (cd "$jt" && bash -c '. tests/support/jars.sh > /dev/null 2>&1 && jar_inputs'); }
cp .gitignore "$jt/.gitignore"
f0=$(fingerprint)
mkdir -p "$jt/tests/support/lib/.scala-build/x" "$jt/tests/support/__pycache__" && printf 'out\n' > "$jt/tests/support/lib/.scala-build/x/A.class" &&
  printf 'out\n' > "$jt/tests/support/__pycache__/m.pyc"
f1=$(fingerprint)
printf 'edited\n' > "$jt/tests/support/lib/Source.scala"
f2=$(fingerprint)
{
  [ -n "$f0" ] && [ "$f0" = "$f1" ] && [ "$f1" != "$f2" ] || echo "the fingerprint: $f0, with tools' outputs $f1, a source added $f2"
  got=$(uncovered "$PWD/tests/support/jars.sh")
  [ -z "$got" ] || echo "paths the builders read that the fingerprint does not: $(echo "$got" | tr '\n' ' ')"
  got=$(uncovered "$work/jars-planted.sh" | tr '\n' ' ')
  [ "$got" = "src/planted.rs tests/planted/input.txt " ] || echo "the planted copy: '$got', not its two planted paths"
} > "$work/jars-inputs.log" 2>&1
check "jars: the inputs' fingerprint reads every path under tests/ or src/ that the builders name (a planted path outside it reported), not a tool's outputs beside them" "$work/jars-inputs.log" eval '[ ! -s "$work/jars-inputs.log" ]'
# A real jar the same bytes wherever it is built: reflect-lib (tests/support/reflect_lib.scala for Scala.js, whose IR
# records its sources by URI) built in two scratch directories of their own, one digest, its entries whole.
: > "$work/jars-real.log"
command -v scala-cli > /dev/null 2>&1 || echo "scala-cli is not on PATH: reflect-lib cannot be built" >> "$work/jars-real.log"
for k in 1 2; do
  mkdir -p "$work/jars-real/t$k"
  (TMPDIR=$work/jars-real/t$k timeout 400 bash -c '. tests/support/jars.sh && jar_of reflect-lib') > "$work/jars-real/p$k" 2>&1
done
r1=$(head -1 "$work/jars-real/p1") r2=$(head -1 "$work/jars-real/p2")
for k in 1 2; do
  [ -f "$(head -1 "$work/jars-real/p$k")" ] || echo "reflect-lib could not be built (scratch $k): $(tail -3 "$work/jars-real/p$k" | tr '\n' ' ')" >> "$work/jars-real.log"
done
n1=$(python3 -c 'import sys, zipfile; print(sum(1 for n in zipfile.ZipFile(sys.argv[1]).namelist() if n.endswith(".sjsir")))' "$r1" 2> /dev/null)
[ -f "$r1" ] && [ -f "$r2" ] && [ "$r1" != "$r2" ] && [ "$(sha256sum < "$r1")" = "$(sha256sum < "$r2")" ] && [ "${n1:-0}" -gt 0 ] ||
  echo "reflect-lib built twice: '$r1' and '$r2', $n1 IR files, digests $(sha256sum < "$r1" 2> /dev/null | cut -c1-16) and $(sha256sum < "$r2" 2> /dev/null | cut -c1-16)" >> "$work/jars-real.log"
check "jars: the real Scala.js jar reflect-lib built in two scratch directories is the same bytes" "$work/jars-real.log" eval '[ ! -s "$work/jars-real.log" ]'

# The gate's want-of rule: what is skipped by design passes, what is skipped for want of something fails.
: > "$work/skips.log"
while IFS='|' read -r verdict line; do
  [ -n "$line" ] || continue
  printf '%s\n' "$line" > "$work/skip.txt"
  if [ -n "$(lacking "$work/skip.txt")" ]; then got=refused; else got=admitted; fi
  [ "$got" = "$verdict" ] || echo "$line: $got, not $verdict" >> "$work/skips.log"
done <<'WORDINGS'
admitted|skipped (expectations from Scala.js): alias_expected_shapes anon_js_object_undefined
admitted|skipped (another system's): windows_paths windows_process
admitted|skipped (another std's): anyval_extractor_view java_varargs_spread
admitted|skipped (a budget of one platform): a session
admitted|skip array_index_bounds: the JVM's platform
admitted|skip anyval_extractor_view: its std is scala-library
admitted|skip jvm_only_case: the JVM's alone
admitted|skip scalameta-parser: recorded not runnable (tests/support/not-runnable.txt)
refused|skip scalameta-parser: no .expected beside it
refused|skip p: recorded not runnable (elsewhere)
refused|skip x: not in the coursier cache: cats-core
refused|counted as passed, a jar of theirs not in the coursier cache: x
refused|not run, a jar of theirs not in the coursier cache: x
admitted|2954 passed, 10 backend, 108 compile, 10 verify, 11 exception, 81 output, 0 timeout, 0 not run for a jar, 0 checks not run, 71 skipped
admitted|cases: 2879 pass, 188 fail as tests/pending/cases.txt lists, 178 not run
admitted|modules: 367 pass, 31 fail as tests/pending/modules.txt lists, 57 fail as the suite's own lists of checks hold them
admitted|workers: 756 passed, 0 failed, 4 known
refused|skip forwarder_order: no javap
refused|skip the corpus's determinism: not in the coursier cache: cats-core
refused|skip the classpath session: not in the coursier cache: scala-library
refused|stdlib: skipped, no scala-library 3.x jar in the coursier cache
refused|app: skipped, not in the coursier cache: cats-core
refused|analysis-bytes: skipped, no scala-library jar
refused|skip the jvm session: error: scala-library
refused|skip javap comparison: no javap or no ct.sym
refused|skip: scala-cli not found
refused|note: esbuild not found, the minified column is skipped
refused|task: note: no wine here, teq.cmd not run
refused|task: note: no shellcheck here, the launcher not linted
refused|task: note: no npm here, the jsdom run not checked
refused|runner-classes: note: javac 24.0.2's output differs from the committed classes, which javac 17 writes (not checked: run with JAVAC naming javac 17)
refused|runner-classes: note: no javac (javac), not checked: set JAVAC or JAVA_HOME
refused|skip the corpus: no /scala3/tests/warn
WORDINGS
check "skips: the want-of rule admits the by-design skips and refuses the others" "$work/skips.log" eval '[ ! -s "$work/skips.log" ]'

# The app-fix line's pin: git's answer alone skips it, a lookup git cannot answer fails it.
source <(sed -n '/^app_fix_pin() {/,/^}/p' tests/gate.sh)
pin=$work/pin
commit_pin() { git -C "$pin/origin" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q --allow-empty -m "$1" && git -C "$pin/origin" rev-parse HEAD; }
{ git init -q -b main "$pin/origin" && migration=$(commit_pin migration) && git -C "$pin/origin" checkout -q -b side &&
  side=$(commit_pin side) && git -C "$pin/origin" checkout -q main && later=$(commit_pin later) &&
  git clone -q "$pin/origin" "$pin/full" && git clone -q --depth 1 "file://$pin/origin" "$pin/shallow"; } > "$work/pin.log" 2>&1
for row in "full|$migration|0|holds" "full|$side|0|predates" "full||0|predates" "shallow|$later|0|holds" "shallow|$migration|1|the migration's ancestry not known (git exit 128): "; do
  IFS='|' read -r clone since want_code want <<< "$row"
  got=$(app_fix_pin "$pin/$clone" "$since")
  code=$?
  [ "$code" = "$want_code" ] && [[ $got == "$want"* ]] || echo "$clone ${since:-(none)}: exit $code, $got; not exit $want_code, $want" >> "$work/pin.log"
done
check "pin: an ancestor holds the migration, another commit or none predates it, a depth-one clone's lookup fails" "$work/pin.log" \
  eval '[ -n "$later" ] && ! grep -q ": exit " "$work/pin.log"'

# bench/app/fix.sh over a stand-in checkout and teq: the check `teq fix --check` alone with the checkout's HEAD as
# SOURCE_VERSION (the stand-in teq exits 3 otherwise), each step's failure the line's, a record left by an earlier run
# never counted (none written, or the empty one of a run of no configuration, fails the coverage), a failing check with no exception though the comparator would
# accept anything asked of it; the copy removed after and the checkout untouched.
appfix=$work/appfix
mkdir -p "$appfix/repo/fix/fixtures" "$appfix/repo/fix/reference" "$appfix/bin"
printf '#!/bin/bash\necho "fixtures: 1 passed"\nexit "${FIXTURE_STATUS:-0}"\n' > "$appfix/repo/fix/fixtures/run.sh"
echo '// a stand-in' > "$appfix/repo/fix/Compare.scala"
echo stand-in > "$appfix/repo/fix/reference/manifest.tsv"
cat > "$appfix/bin/teq" << 'STANDIN'
#!/bin/bash
# `fix --check` with the checkout's HEAD as SOURCE_VERSION writes a record of one document, an empty one under SKIP_ALL
# (every configuration skipped), none under NO_RECORD; the coverage counts the record's documents against one source.
if [ "$*" = "fix --check" ] && [ "$SOURCE_VERSION" = "$(cat "$APPFIX_HEAD")" ]; then
  if [ -n "${SKIP_ALL:-}" ]; then : > "$TEQ_FIX_RECORD"; elif [ -z "${NO_RECORD:-}" ]; then echo "doc path=a.scala" > "$TEQ_FIX_RECORD"; fi
  touch made-in-copy
  exit "${CHECK_STATUS:-0}"
fi
[ "$1 $2" = "interp fix/Compare.scala" ] || exit 3
if [ "$4" = coverage ]; then
  documents=$(grep -c "^doc " "$6")
  echo "coverage: 1 sources of sbt's tasks, $documents documents of teq's"
  [ "$documents" = 1 ] || exit 1
  exit "${COVERAGE_STATUS:-0}"
fi
echo "compare $4: stand-in"
STANDIN
chmod +x "$appfix/repo/fix/fixtures/run.sh" "$appfix/bin/teq"
{ git -C "$appfix/repo" init -q && git -C "$appfix/repo" add -A &&
  git -C "$appfix/repo" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m stand-in; } > "$work/appfix.log" 2>&1
git -C "$appfix/repo" rev-parse HEAD > "$appfix/head"
# Each row after the clean one finds the record a passing run left: a check that writes none, or an empty one, fails.
for row in "|0|1 documents" "NO_RECORD=1|1|wrote no record" "|0|1 documents" "SKIP_ALL=1|1|0 documents" "CHECK_STATUS=1|1|" "CHECK_STATUS=2|1|" "COVERAGE_STATUS=1|1|" "FIXTURE_STATUS=1|1|"; do
  IFS='|' read -r setting want says <<< "$row"
  env $setting APPFIX_HEAD="$appfix/head" timeout 60 bench/app/fix.sh "$appfix/repo" "$appfix/bin/teq" "$appfix/out" > "$appfix/run.log" 2>&1
  code=$?
  [ $code = "$want" ] && [[ $(tail -1 "$appfix/run.log") == *"$says"* ]] && [ ! -e "$appfix/out/copy" ] && [ -z "$(git -C "$appfix/repo" status --porcelain)" ] ||
    echo "${setting:-clean}: exit $code, not $want${says:+ saying $says}; $(tail -1 "$appfix/run.log")" >> "$work/appfix.log"
done
check "appfix: the check teq fix --check alone, a failing check, coverage or fixture failing the line, no record or an empty one failing it, the copy removed, the checkout untouched" "$work/appfix.log" \
  eval '! grep -q ": exit " "$work/appfix.log"'
# watch-memory's recording (tests/watch-memory.sh). A judging run ends a recording as it starts, whatever its own end;
# a RECORD=max reads its mark under the suite's lock, so that a mark a judging run removed while it waited leaves
# nothing to raise; a recording that cannot take the lock records nothing. On a copy of the suite's scripts in a
# directory of its own (its out/ holds the mark, the lock is a file there), a mark planted as RECORD=1 leaves it,
# for the binary's platform, placement and version. The copies lack the corpora's generator, so a run that goes on
# past these steps fails there, never reaching a session.
wm=$work/wm
mkdir -p "$wm/tests/support" "$wm/out" && cp tests/watch-memory.sh "$wm/tests/" && cp -R tests/watch-memory "$wm/tests/" &&
  cp tests/support/jars.sh "$wm/tests/support/"
wm_place=
if [ "$(uname -s)" = Linux ]; then wm_place=$(stat -f -c %T "$TEQ" 2> /dev/null); wm_place=${wm_place//[[:space:]]/_}; wm_place=${wm_place:-unread}; fi
wm_mark() { PLATFORM=$(uname -s)-$(uname -m) PLACEMENT=$wm_place TEQ_VERSION=$("$TEQ" --version) python3 tests/watch-memory/judge.py recording begin "$wm/out/watch-memory-recording" peak-core@1; }
: > "$work/wm-recording.log"
# a judging run, which fails at its corpora: the mark is gone all the same
wm_mark
WATCH_MEMORY_RECORD= WATCH_MEMORY_LOCK=$wm/lock WATCH_MEMORY_ONLY=peak-core@1 timeout 60 bash "$wm/tests/watch-memory.sh" > "$wm/judging.log" 2>&1
code=$?
[ $code != 0 ] && [ ! -e "$wm/out/watch-memory-recording" ] || echo "a judging run that failed (exit $code) left the mark: $(tail -2 "$wm/judging.log" | tr '\n' ' ')" >> "$work/wm-recording.log"
# RECORD=max waiting on the lock while a judging run removes the mark: a stand-in holds the lock until told
wm_mark
rm -f "$wm/held" "$wm/release"
python3 -c 'import fcntl, os, sys, time
f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close()
end = time.time() + 60
while not os.path.exists(sys.argv[3]) and time.time() < end: time.sleep(0.05)' "$wm/lock" "$wm/held" "$wm/release" &
holder=$!
for _ in $(seq 200); do [ -e "$wm/held" ] && break; sleep 0.05; done
WATCH_MEMORY_RECORD=max WATCH_MEMORY_LOCK=$wm/lock WATCH_MEMORY_LOCK_SECONDS=60 WATCH_MEMORY_ONLY=peak-core@1 timeout 90 bash "$wm/tests/watch-memory.sh" > "$wm/max.log" 2>&1 &
max=$!
# its wait on the lock: the suite's own waiter, a child of the suite's shell (timeout's child)
wm_waiting() { local sh; for sh in $(pgrep -P "$max"); do pgrep -P "$sh" -f 'fcntl.flock' > /dev/null && return 0; done; return 1; }
for _ in $(seq 400); do wm_waiting && break; kill -0 "$max" 2> /dev/null || break; sleep 0.05; done
waited=$(wm_waiting && echo yes || echo no)
rm -f "$wm/out/watch-memory-recording"
touch "$wm/release"
wait "$max"
code=$?
wait "$holder"
[ "$waited" = yes ] && [ $code = 1 ] && grep -q "^watch-memory: nothing recorded, RECORD=max raises only inside one recording begun by RECORD=1 .*no RECORD=1 began" "$wm/max.log" ||
  echo "RECORD=max past a mark removed while it waited (waited on the lock: $waited, exit $code): $(tail -2 "$wm/max.log" | tr '\n' ' ')" >> "$work/wm-recording.log"
# a recording that cannot take the lock: nothing recorded
wm_mark
rm -f "$wm/held" "$wm/release"
python3 -c 'import fcntl, os, sys, time
f = open(sys.argv[1], "a"); fcntl.flock(f, fcntl.LOCK_EX); open(sys.argv[2], "w").close()
end = time.time() + 60
while not os.path.exists(sys.argv[3]) and time.time() < end: time.sleep(0.05)' "$wm/lock" "$wm/held" "$wm/release" &
holder=$!
for _ in $(seq 200); do [ -e "$wm/held" ] && break; sleep 0.05; done
WATCH_MEMORY_RECORD=max WATCH_MEMORY_LOCK=$wm/lock WATCH_MEMORY_LOCK_SECONDS=2 WATCH_MEMORY_ONLY=peak-core@1 timeout 60 bash "$wm/tests/watch-memory.sh" > "$wm/locked.log" 2>&1
code=$?
touch "$wm/release"
wait "$holder"
[ $code = 1 ] && grep -q "^watch-memory: nothing recorded: another run of the suite held $wm/lock for 2 s, and a recording runs alone" "$wm/locked.log" ||
  echo "a recording that could not take the lock (exit $code): $(tail -2 "$wm/locked.log" | tr '\n' ' ')" >> "$work/wm-recording.log"
check "watch-memory: a judging run ends a recording whatever its end, RECORD=max reads the mark under the lock, a recording without the lock records nothing" "$work/wm-recording.log" \
  eval '[ ! -s "$work/wm-recording.log" ]'
# The app-export line's listed refusals (bench/app/export-identity.sh, APP_EXPECTED_REFUSALS, bench/app/refusals.py),
# on a copy of bench/app in the cell's own tree (master's saved build goes under its out/), with no application: the
# stand-in teq of tests/gate-agent/app, whose refused build writes tests/gate-agent/app/refused.jsonl as its account
# (`--diagnostics`: invented library members, as teq records a library body's errors), and a list written from that
# account by refusals.py write. Each case is held to its exit and its last line, the wording of the unset and empty
# cases the base's own. The reader's own self-test runs first.
timeout 60 python3 bench/app/refusals.py --self-test > "$work/refusals-self.log" 2>&1
refusals_code=$?
check "app-export: the refusals reader's self-test exits 0, its plants counted" "$work/refusals-self.log" eval \
  '[ $refusals_code = 0 ] && [[ $(tail -1 "$work/refusals-self.log") =~ ^refusals\ self-test:\ 0\ failed\;\ plants:\ red\ [1-9][0-9]*,\ green\ [1-9][0-9]*$ ]]'
ar=$work/app-refusals
fixture=$PWD/tests/gate-agent/app/refused.jsonl
mkdir -p "$ar/tree/bench/app" && cp bench/app/export-identity.sh bench/app/export-build.mjs bench/app/refusals.py "$ar/tree/bench/app/" &&
  cp -R tests/gate-agent/app "$ar/app" && cp tests/gate-agent/app/teq "$ar/head-teq" && cp tests/gate-agent/app/teq "$ar/master-teq"
python3 bench/app/refusals.py write "$fixture" "ends with the plant's typed bodies" > "$ar/list.txt"
# the accounts the cases plant, each made from the fixture's records: one refusal more, one less, another message at a
# listed place, an error in a file whose name holds a space, a tab or a no-break space, and a count that disagrees
python3 - "$fixture" "$ar" <<'PY'
import json, sys
fixture, ar = sys.argv[1], sys.argv[2]
recs = [json.loads(l) for l in open(fixture)]
errors, outcome = [r for r in recs if r["severity"] == "error"], recs[-1]
def account(name, errs, count=None):
    out = [json.dumps(r) for r in errs] + [json.dumps(dict(outcome, errors=len(errs) if count is None else count))]
    open(f"{ar}/{name}.jsonl", "w").write("\n".join(out) + "\n")
def error(file, line, col, message):
    return {"severity": "error", "file": file, "line": line, "col": col, "message": message, "shown": ""}
account("more", errors + [error("lib-d_sjs1_3-1.0.jar!d/D.scala", 1, 1, "too many type arguments (in the body of d.D.loop)")])
account("less", [r for r in errors if not r["file"].endswith("b/C.scala")])
account("other", [dict(r, message=r["message"].replace("Required: Y", "Required: Z")) for r in errors])
for tag, name in (("space", "Bad Name.scala"), ("tab", "Bad\tName.scala"), ("nbsp", "Bad Name.scala")):
    account(f"named-{tag}", errors + [error(name, 1, 1, "Not found: x")])
account("count", errors, count=len(errors) + 1)
open(f"{ar}/nooutcome.jsonl", "w").write("\n".join(json.dumps(r) for r in errors) + "\n")
PY
cp "$fixture" "$ar/stale.jsonl" && touch -d '2001-01-01 00:00:00' "$ar/stale.jsonl"
{ cat "$ar/list.txt"; grep -v '^#' "$ar/list.txt" | head -1; } > "$ar/twice.txt"
: > "$ar/empty.txt"
# identity <name> <list or -> <head's refusal or -> <master's refusal or -> [env...]: export-identity.sh on the
# stand-ins, its exit and its output in <name>.code and <name>.log; master's saved build removed first, but under
# keep_tree (a priming run's files left for the next)
identity() {
  local name=$1 list=$2 head=$3 master=$4
  shift 4
  rm -rf "$ar/out-$name"
  [ -n "${keep_tree:-}" ] || rm -rf "$ar/tree/out"
  (cd "$ar/tree" && env $([ "$list" = - ] || echo "APP_EXPECTED_REFUSALS=$list") STAND_REFUSAL=$([ "$head" = - ] || echo "$head") \
    STAND_MASTER_REFUSAL=$([ "$master" = - ] || echo "$master") "$@" timeout 120 bash bench/app/export-identity.sh "$ar/app/build.json" "$ar/head-teq" "$ar/master-teq" "$ar/out-$name") > "$ar/$name.log" 2>&1
  echo $? > "$ar/$name.code"
}
said() { [ "$(cat "$ar/$1.code")" = "$2" ] && tail -1 "$ar/$1.log" | grep -q -- "$3"; }
identity listed "$ar/list.txt" "$fixture" -
identity master-listed "$ar/list.txt" "$fixture" "$fixture"
identity more "$ar/list.txt" "$ar/more.jsonl" -
identity less "$ar/list.txt" "$ar/less.jsonl" -
identity other "$ar/list.txt" "$ar/other.jsonl" -
for tag in space tab nbsp; do identity "named-$tag" "$ar/list.txt" "$ar/named-$tag.jsonl" -; done
identity count "$ar/list.txt" "$ar/count.jsonl" -
identity nooutcome "$ar/list.txt" "$ar/nooutcome.jsonl" -
identity stale "$ar/list.txt" "$fixture" - STAND_STALE="$ar/stale.jsonl"
identity builds "$ar/list.txt" - -
identity unset - "$fixture" -
identity empty "$ar/empty.txt" "$fixture" -
identity twice "$ar/twice.txt" "$fixture" -
identity nofile "$ar/no-such-list.txt" "$fixture" -
identity master-other "$ar/list.txt" "$fixture" "$ar/other.jsonl"
identity unset-builds - - -
# a launcher that fails before the compiler starts, after a priming run left a refused account on that side: the
# head's side (its out dir's account), then master's (no saved build under its key, so it is built again)
identity primed "$ar/list.txt" "$fixture" -
cp "$ar/primed.log" "$ar/primed-first.log"
keep_tree=1 identity primed "$ar/list.txt" "$fixture" - NODE_OPTIONS=--require=/no/such/module.cjs
identity primed-master "$ar/list.txt" "$fixture" "$fixture"
keep_tree=1 identity primed-master "$ar/list.txt" "$fixture" "$fixture" NODE_OPTIONS=--require=/no/such/module.cjs
: > "$work/app-refusals.log"
for row in \
  'listed|4|^export-identity: REFUSED AS LISTED: 3 members, 4 errors: a.A.mounted (1), b.B.fromFlat (2), b.C.unsafe (1); ends with the plant.s typed bodies (master.s build: built)$' \
  'master-listed|4|(master.s build: refused as listed)$' \
  'more|1|^export-identity: the build failed, not as .* lists: not listed: lib-d_sjs1_3-1.0.jar!d/D.scala:1:1: too many type arguments (in the body of d.D.loop)$' \
  'less|1|^export-identity: the build failed, not as .* lists: listed, not refused: lib-b_sjs1_3-2.0.jar!core/shared/src/main/scala/b/C.scala:30:1' \
  'other|1|not listed: lib-a_sjs1_3-1.0.jar!core/src/main/scala/a/A.scala:10:5: Found:    (x : X) (in the body of a.A.mounted); listed, not refused: lib-a_sjs1_3-1.0.jar!core/src/main/scala/a/A.scala:10:5' \
  'named-space|1|not listed: Bad.*Name.scala:1:1: Not found: x$' \
  'named-tab|1|not listed: Bad.*Name.scala:1:1: Not found: x$' \
  'named-nbsp|1|not listed: Bad.*Name.scala:1:1: Not found: x$' \
  'count|1|the account cannot be read whole: the compiler counts 5 errors and its account holds 4 error records$' \
  'nooutcome|1|the account cannot be read whole: the account holds no outcome record: the compiler.s own count of its errors is missing$' \
  'stale|1|^export-identity: the build failed, not as .* lists: the account .* is no newer than this build.s launch: not this run.s$' \
  'builds|1|^export-identity: the build succeeds while .* lists 4 refusals (master.s build: built): the list ends where the refusals do$' \
  'unset|1|^export-identity: the build failed: root .*; exit 1; ' \
  'empty|1|^export-identity: the build failed: root .*; exit 1; ' \
  'twice|1|^export-identity: APP_EXPECTED_REFUSALS: .*: the refusal of line [0-9]* again: the list refused whole$' \
  'nofile|1|^export-identity: APP_EXPECTED_REFUSALS names .*no-such-list.txt, which is no file$' \
  'master-other|1|^export-identity: master.s build failed, not as .* lists: not listed: ' \
  'unset-builds|0|^export-identity: 1 files identical to master.s build ' \
  'primed|1|^export-identity: the build failed, not as .* lists: the build ended with 1 and teq wrote no account of it' \
  'primed-master|1|^export-identity: master.s build failed, not as .* lists: the build ended with 1 and teq wrote no account of it'; do
  IFS='|' read -r name want says <<< "$row"
  said "$name" "$want" "$says" || echo "$name: exit $(cat "$ar/$name.code"), $want wanted: $(tail -1 "$ar/$name.log")" >> "$work/app-refusals.log"
done
grep -q "^export-identity: REFUSED AS LISTED: " "$ar/primed-first.log" || echo "primed: its priming run was not refused as listed: $(tail -1 "$ar/primed-first.log")" >> "$work/app-refusals.log"
check "app-export: a build refused exactly as listed is its own state; one refusal more, one less, another message, an error in a file named with white space, a count the account does not hold, an account with no count, an account older than the launch, a launcher that never started teq after a priming run (each side), a list over a build that succeeds, a list given twice or naming no file, master refused otherwise: failed by name; unset or empty: a failed build as ever" "$work/app-refusals.log" \
  eval '[ ! -s "$work/app-refusals.log" ]'

fi
if piece_has pieces-lists; then
piece_ran pieces-lists
# The long suites' pieces (tests/support/pieces.sh): every unit a suite lists in exactly one piece, in the suite's
# order, for every number of pieces; the units only a whole run used to reach among them.
for suite in lsp jvm-watch modules split gate-scripts analysis; do
  tests/$suite.sh --pieces 1 > "$work/pieces-$suite.1" 2>&1
  tests/$suite.sh --pieces 3 > "$work/pieces-$suite.3" 2>&1
  python3 - "$suite" "$work/pieces-$suite.1" "$work/pieces-$suite.3" > "$work/pieces-$suite.log" 2>&1 <<'PY'
import collections, subprocess, sys
suite, one, three = sys.argv[1:]
units = [l.split()[1] for l in open(one) if not l.startswith("#")]
assert units and all(l.startswith("1/1 ") for l in open(one) if not l.startswith("#")), "the whole is not one piece"
for n in range(1, 9):
    listing = subprocess.run(["python3", "tests/support/pieces.py", "list", suite, str(n)], input="\n".join(units),
                             capture_output=True, text=True, check=True).stdout
    if n == 3:
        assert listing == open(three).read(), "the suite's listing of three pieces is not its units dealt"
    rows = [l.split() for l in listing.splitlines() if not l.startswith("#")]
    count = collections.Counter(u for _, u in rows)
    assert len(rows) == len(units) and set(count) == set(units) and set(count.values()) == {1}, f"{n} pieces: {count.most_common(2)}"
    for k in range(1, n + 1):
        mine = [u for p, u in rows if p == f"{k}/{n}"]
        assert mine == [u for u in units if u in set(mine)], f"piece {k}/{n} is out of the suite's order"
print("ok", len(units))
PY
  check "pieces: $suite deals each of its units to exactly one piece, in its order, of 1 to 8" "$work/pieces-$suite.log" grep -q "^ok " "$work/pieces-$suite.log"
done
units_of() { grep -v '^#' "$work/pieces-$1.1" | cut -d' ' -f2; }
# The modules suite's checks made once a run, by their list (tests/modules.sh's suite_units): each a unit once, the
# split programs the units named split-, and the rest the cases, one per directory under tests/modules.
modules_checks="own-twice own-moved own-cut own-shared quoted-member"
check "pieces: modules lists the checks once a run and the split programs as units" "$work/pieces-modules.1" eval \
  '[ "$(units_of modules | grep -x -F -f <(printf "%s\n" $modules_checks) | sort)" = "$(printf "%s\n" $modules_checks | sort)" ] &&
  [ "$(units_of modules | grep -c "^split-")" = "$(grep -c -v -E "^[[:space:]]*(#|$)" tests/modules/split-programs.txt)" ] &&
  [ "$(units_of modules | grep -v "^split-" | grep -c -v -x -F -f <(printf "%s\n" $modules_checks))" = "$(ls -d tests/modules/*/ | wc -l)" ]'
check "pieces: jvm-watch lists a program by its list, the two on both lists twice, and its nine sessions one after another" "$work/pieces-jvm-watch.1" eval \
  '[ "$(units_of jvm-watch | grep -c -x -E "(passing|watch-only)/(inline_definition_gaps|scala3_typeclass-derivation3)")" = 4 ] &&
  [ "$(units_of jvm-watch | grep -c "^passing/")" = "$(python3 tests/support/pending.py passing jvm | wc -w)" ] && [ "$(units_of jvm-watch | grep -c "^retype/")" = 9 ]'
check "pieces: lsp lists every scenario of the driver once, the idle minute, the jar fetch and the libraries' sources among them" "$work/pieces-lsp.1" eval \
  '[ "$(units_of lsp | sort)" = "$(sed -n "s/^const scenarios = { \(.*\) }$/\1/p" tests/lsp/driver.mjs | tr -d " " | tr "," "\n" | sort)" ] &&
  [ "$(units_of lsp | grep -c -x -E "idleMinute|jarFetch|librarySources|sourcesFailures|sourcesHeld|sourcesBackoff|sourcesPaths")" = 7 ]'
# A selector out of range or misspelled, or another option, is refused before any setup; a piece of no units passes
# as one.
: > "$work/selectors.log"
for suite in lsp jvm-watch modules split gate-scripts analysis; do
  for bad in "--piece 0/2" "--piece 3/2" "--piece 1/0" "--piece a/b" "--piece" "--pieces 0" "--peice 1/2" "--bogus"; do
    out=$(TEQ=/nonexistent COURSIER_CACHE=$work/no-cache timeout 60 tests/$suite.sh $bad 2> /dev/null)
    code=$?
    [ $code = 2 ] && [ -z "$out" ] || echo "$suite $bad: exit $code, $out" >> "$work/selectors.log"
  done
done
TEQ=/nonexistent timeout 60 tests/modules.sh --piece 1/2 misuse > /dev/null 2>&1
[ $? = 2 ] || echo "modules --piece 1/2 misuse: not refused" >> "$work/selectors.log"
# analysis's selector beside an option or a case, the empty piece's and the listing's paths among them: refused, exit 2,
# before pieces_option ends the run (an empty piece once accepted --update).
for bad in "--piece 1000/1000 --update" "--piece 1/3 --update" "--piece 1/3 basic" "--pieces 3 --update" "--pieces 3 basic"; do
  out=$(TEQ=/nonexistent timeout 60 tests/analysis.sh $bad 2>&1)
  code=$?
  [ $code = 2 ] && [[ $out == "analysis: --piece"*" takes its one value"* || $out == "analysis: --pieces"*" takes its one value"* ]] ||
    echo "analysis $bad: exit $code, $out" >> "$work/selectors.log"
done
# The piece past the suite's units' count is one of no units.
n=$(( $(units_of lsp | wc -l) + 1 ))
out=$(TEQ=/nonexistent timeout 60 tests/lsp.sh --piece $n/$n 2>&1)
code=$?
[ $code = 0 ] && [ "$out" = "$(printf 'pieces: lsp %s/%s: 0 units:\npieces: lsp %s/%s summary: exit=0 units=0' $n $n $n $n)" ] || echo "lsp --piece $n/$n: exit $code, $out" >> "$work/selectors.log"
check "pieces: selectors out of range or misspelled refused before setup, a piece of no units passed, analysis's selector beside an option or a case refused" "$work/selectors.log" eval '[ ! -s "$work/selectors.log" ]'
# The dealer never deals a piece of no units: each `pieced` suite of tests/gate.sh, at its count there, gives every
# piece a unit.
: > "$work/dealt.log"
for entry in $(sed -n 's/^pieced="\(.*\)"$/\1/p' tests/gate.sh); do
  suite=${entry%:*} n=${entry#*:}
  [ -s "$work/pieces-$suite.1" ] || { echo "$suite: no listing of its units" >> "$work/dealt.log"; continue; }
  empty=$(units_of "$suite" | python3 tests/support/pieces.py list "$suite" "$n" | awk -v n="$n" '!/^#/ {seen[$1]} END {for (k = 1; k <= n; k++) if (!((k "/" n) in seen)) print k "/" n}')
  [ -z "$empty" ] || echo "$suite at $n pieces: $empty of no units" >> "$work/dealt.log"
done
check "pieces: the gate deals no piece of no units, each pieced suite at its count" "$work/dealt.log" eval \
  '[ ! -s "$work/dealt.log" ] && [ "$(sed -n "s/^pieced=\"\(.*\)\"$/\1/p" tests/gate.sh | wc -w)" -gt 0 ]'
# Each suite's places that run units ask for every unit it lists once (PIECES_DRY=1: none runs).
for suite in lsp jvm-watch modules split gate-scripts analysis; do
  PIECES_DRY=1 timeout 300 tests/$suite.sh --piece 1/2 > "$work/dry-$suite.log" 2>&1
  code=$?
  check "pieces: every unit of $suite's list is asked for once by the places that run it" "$work/dry-$suite.log" eval \
    '[ $code = 0 ] && ! grep -q "^FAIL" "$work/dry-$suite.log" && tail -1 "$work/dry-$suite.log" | grep -q "^pieces: $suite 1/2 summary: exit=0 "'
done
# A unit asked for twice, never, or not listed, a body run twice, never, or not asked for, each fails the piece.
printf '%s\n' '#!/bin/bash' "cd '$PWD'" '. tests/support/pieces.sh' 'suite_units() { printf "%s\n" a "b - again" c; }' \
  '! pieces_option stub "$1" "$2" || shift 2' 'for u in $STUB_ASK; do piece_has $u || continue; done' \
  'for u in $STUB_RUN; do piece_ran ${u/:/ }; done' 'pieces_end 0 passed=1 failed=0' > "$work/stub.sh"
: > "$work/stub.log"
while IFS='|' read -r ask run said; do
  STUB_ASK=$ask STUB_RUN=$run bash "$work/stub.sh" --piece 1/1 > "$work/stub.out" 2>&1
  code=$?
  if [ -z "$said" ]; then
    [ $code = 0 ] && ! grep -q "^FAIL" "$work/stub.out" || { echo "asked $ask, ran $run: $(cat "$work/stub.out")" >> "$work/stub.log"; }
  else
    [ $code = 1 ] && grep -q -x -F "FAIL pieces: $said" "$work/stub.out" || { echo "asked $ask, ran $run: not '$said': $(cat "$work/stub.out")" >> "$work/stub.log"; }
  fi
done <<'CASES'
a b c|a b b:again c|
a a b c|a b b:again c|the unit a was asked for 2 times, not once
a b|a b b:again|the unit c was asked for 0 times, not once
a b c d|a b b:again c|a unit d was asked for that the suite does not list
a b c|a a b b:again c|the unit a ran 2 times, 1 due
a b c|a b c|the unit b never ran at again
a b c|a b b:again c d|the unit d ran 1 times, 0 due
CASES
check "pieces: a unit asked for twice, never or unlisted, a body run twice, never or unasked fails the piece" "$work/stub.log" eval '[ ! -s "$work/stub.log" ]'
# A run that counted nothing fails, whatever pieced suite it is (tests/support/pieces.sh's `pieces_end`, which every
# one of them ends by): a stub that runs its units and counts none fails whole (exit 1, by name) and as a piece
# (exit=1); one count above 0 passes both; a dry piece and a stamps-only run, which count nothing by design, pass.
printf '%s\n' '#!/bin/bash' "cd '$PWD'" '. tests/support/pieces.sh' 'suite_units() { printf "%s\n" a b; }' \
  '! pieces_option zero "$1" "$2" || shift 2' 'for u in a b; do piece_has $u && piece_ran $u; done' 'pieces_end 0 $ZERO_FIELDS' 'echo returned' > "$work/zero.sh"
: > "$work/zero.log"
zero_case() {  # zero_case <fields> <whole: exit, text> <piece: exit, text> [dry]
  local fields=$1 we=$2 wt=$3 pe=$4 pt=$5 out code
  out=$(ZERO_FIELDS=$fields bash "$work/zero.sh" 2>&1); code=$?
  [ $code = "$we" ] && [[ $out == *"$wt"* ]] || echo "whole, $fields: exit $code, $out" >> "$work/zero.log"
  out=$(ZERO_FIELDS=$fields PIECES_DRY=${6:-} bash "$work/zero.sh" --piece 1/1 2>&1); code=$?
  [ $code = "$pe" ] && [[ $out == *"$pt"* ]] || echo "piece${6:+ (dry)}, $fields: exit $code, $out" >> "$work/zero.log"
}
zero_case "passed=0 failed=0" 1 "FAIL pieces: zero: a whole run that counted nothing (passed=0 failed=0)" 1 "FAIL pieces: zero 1/1: units dealt and nothing counted"
zero_case "passed=0 failed=0 projects=0" 1 "a whole run that counted nothing" 1 "summary: exit=1 units=2"
zero_case "passed=1 failed=0" 0 "returned" 0 "summary: exit=0 units=2 passed=1 failed=0"
zero_case "passed=0 failed=0 known=3" 0 "returned" 0 "summary: exit=0 units=2"
zero_case "passed=0 failed=0" 1 "counted nothing" 0 "summary: exit=0 units=2 passed=0 failed=0" 1
out=$(ZERO_FIELDS="passed=0 failed=0" PIECES_STAMP_ONLY=1 bash "$work/zero.sh" 2>&1); code=$?
[ $code = 0 ] && [[ $out == *returned* ]] || echo "whole (stamps only): exit $code, $out" >> "$work/zero.log"
out=$(ZERO_FIELDS="passed=0 failed=0" PIECES_STAMP_ONLY=1 bash "$work/zero.sh" --piece 1/1 2>&1); code=$?
[ $code = 0 ] && [[ $out == *"summary: exit=0 units=2"* ]] || echo "piece (stamps only): exit $code, $out" >> "$work/zero.log"
check "pieces: a run that counted nothing fails, whole and as a piece, a count or a dry piece passing" "$work/zero.log" eval '[ ! -s "$work/zero.log" ]'
fi
if piece_has pieces-stamps; then
piece_ran pieces-stamps
# Execution identities: each unit's body stamps its name and site as it starts (PIECES_STAMPS), over stand-in
# binaries (a teq whose sessions answer at once and whose builds fail, a node that runs the language server's driver
# as a list of its scenarios, a java and a scala-cli that fail) and PIECES_STAMP_ONLY=1 (a program's body ends at its
# stamp, a section runs on): every piece of every n of 1 to 8 runs each site of each of its units once and nothing
# else, the pieces of each n together run the bodies the whole run runs, and the whole run's are 1/1's.
need_stand
mkdir -p "$work/stamps" "$work/exec"
# lsp.sh installs integrations/vite's modules where they are not (the driver imports its lock.js), into the tree the
# runs below share: run at once, the installs race npm into one directory (ENOTEMPTY, ENOENT) and a run that loses
# exits before its summary. They are installed here once, as a run alone would, before the runs start.
vite_ok=0
if [ -d integrations/vite/node_modules/yaml ] || timeout 300 npm --prefix integrations/vite install --legacy-peer-deps --prefer-offline --no-audit --no-fund > "$work/vite-npm.log" 2>&1; then
  vite_ok=1
fi
check "pieces: integrations/vite's modules installed once before the suites' runs share the tree" "$work/vite-npm.log" [ $vite_ok = 1 ]
for suite in split modules jvm-watch lsp; do
  echo "$suite whole -"
  for n in 1 2 3 4 5 6 7 8; do for k in $(seq 1 $n); do echo "$suite $n $k"; done; done
done | env PATH="$stand:$PATH" TEQ="$stand/teq" REAL_NODE="$real_node" JOBS=2 PIECES_STAMP_ONLY=1 \
  xargs -P "$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 4)" -L 1 bash -c 'if [ "$2" = whole ]; then piece=; else piece="--piece $3/$2"; fi
    PIECES_STAMPS=$0/stamps/$1.$2.$3 timeout 600 tests/$1.sh $piece > $0/exec/$1.$2.$3.log 2>&1' "$work" 2> "$work/exec/xargs.err"
python3 - "$work" > "$work/identities.log" 2>&1 <<'PY'
import collections, os, sys
work = sys.argv[1]
def stamps(name):
    path = os.path.join(work, "stamps", name)
    return collections.Counter(l.strip() for l in open(path) if l.strip()) if os.path.exists(path) else collections.Counter()
bad = []
for suite in ("lsp", "jvm-watch", "modules", "split"):
    whole, one = stamps(f"{suite}.whole.-"), stamps(f"{suite}.1.1")
    if not one or whole != one or max(one.values()) != 1:
        bad.append(f"{suite}: the whole run's bodies ({sum(whole.values())}) are not 1/1's ({sum(one.values())})")
    for n in range(1, 9):
        union = sum((stamps(f"{suite}.{n}.{k}") for k in range(1, n + 1)), collections.Counter())
        if union != one:
            bad.append(f"{suite}: the {n} pieces run {sorted((union - one).items())[:2]} more, {sorted((one - union).items())[:2]} fewer than 1/1")
        for k in range(1, n + 1):
            log = open(os.path.join(work, "exec", f"{suite}.{n}.{k}.log"), errors="replace").read()
            fails = [l for l in log.splitlines() if l.startswith("FAIL pieces:")]
            if fails or f"pieces: {suite} {k}/{n} summary:" not in log:
                bad.append(f"{suite} {k}/{n}: " + (fails[0] if fails else "no summary"))
print("\n".join(bad) or "identities: ok")
PY
for n in 1 2 3 4 5 6 7 8; do for k in $(seq 1 $n); do rm -rf "out/split.${k}of$n"; done; done
check "pieces: every unit's body runs once over the pieces of every n of 1 to 8, the whole run's bodies 1/1's" "$work/identities.log" \
  grep -q -x "identities: ok" "$work/identities.log"
fi
if piece_has pieces-merge; then
piece_ran pieces-merge
# The merge of the pieces' summaries: counters summed, a verdict of every piece's counted once, a failure any piece
# finds counted once, evidence summed before its check; a piece missing, doubled, unexpected, of another number or
# without its summary fails the suite.
python3 - "$work" > "$work/merge.log" 2>&1 <<'PY'
import os, sys
sys.path.insert(0, "tests/support")
from pieces import merge
work = sys.argv[1]
def log(name, line):
    path = os.path.join(work, name)
    open(path, "w").write(f"some output\n{line}\n")
    return path
def rows(*names):
    path = os.path.join(work, f"rows.{len(os.listdir(work))}")
    open(path, "w").write("".join(f"{n}\tm1\t{s}\t{c}\tlast\n" for n, s, c in names))
    return path
a = log("s.1of2.log", "pieces: s 1/2 summary: exit=0 units=3 passed=5 failed=0 and:parse=ok pos:joins=0")
b = log("s.2of2.log", "pieces: s 2/2 summary: exit=0 units=2 passed=4 failed=0 and:parse=ok pos:joins=2")
ok = rows(("s.1/2", "10", "0"), ("s.2/2", "20", "0"))
assert merge("s", 2, [a, b], ok) == (0, 30, "s: 2 pieces, 10 passed, 0 failed"), merge("s", 2, [a, b], ok)
bad = log("s.2of2.bad", "pieces: s 2/2 summary: exit=1 units=2 passed=4 failed=0 and:parse=fail pos:joins=0")
code, _, line = merge("s", 2, [a, bad], None)
assert code == 1 and line.startswith("s: 2 pieces, 9 passed, 2 failed;") and "parse failed in 1 of 2 pieces" in line and "no joins in any piece" in line and "piece 2/2 failed" in line, line
missing = [log(f"s.{k}of2.any", f"pieces: s {k}/2 summary: exit=1 units=2 passed=3 failed=0 any:scalac={k - 1}") for k in (1, 2)]
code, _, line = merge("s", 2, missing, None)
assert code == 1 and line.startswith("s: 2 pieces, 6 passed, 1 failed;") and "scalac in 1 pieces" in line, line
whole = log("s.whole", "pieces: s whole summary: exit=0 units=5 passed=9 failed=0 and:parse=ok pos:joins=2")
assert merge("s", 1, [whole], None)[2] == merge("s", 2, [a, b], None)[2].replace("2 pieces", "1 pieces"), "the whole and its pieces differ"
for what, results, logs, said in [
    ("missing", rows(("s.1/2", "10", "0")), [a, b], "piece 2/2: no result"),
    ("doubled", rows(("s.1/2", "10", "0"), ("s.2/2", "20", "0"), ("s.2/2", "20", "0")), [a, b], "piece 2/2: 2 results"),
    ("unexpected", rows(("s.1/2", "10", "0"), ("s.2/2", "20", "0"), ("s.3/2", "5", "0")), [a, b], "an unexpected result s.3/2"),
    ("another number", rows(("s.1/2", "10", "0"), ("s.2/2", "20", "0"), ("s.1/3", "5", "0")), [a, b], "an unexpected result s.1/3"),
    ("no summary", ok, [a, log("s.2of2.quiet", "2 passed")], "piece 2/2: no summary"),
    ("a summary of another number", ok, [a, log("s.2of2.other", "pieces: s 2/3 summary: exit=0 units=1 passed=1 failed=0")], "is the summary of piece 2/3, not of one of 2"),
    ("a failed row", rows(("s.1/2", "10", "0"), ("s.2/2", "20", "124")), [a, b], "piece 2/2 failed"),
]:
    code, _, line = merge("s", 2, logs, results)
    assert code == 1 and said in line, f"{what}: {line}"
# a note: carried onto the suite's line, each text once in the pieces' order, no verdict
n1 = log("s.1of2.note", "pieces: s 1/2 summary: exit=0 units=1 passed=1 failed=0 note:unit-bound=report_only note:units-over=x_200_s_of_180")
n2 = log("s.2of2.note", "pieces: s 2/2 summary: exit=0 units=1 passed=1 failed=0 note:unit-bound=report_only note:units-over=y_300_s_of_270,x_200_s_of_180")
code, _, line = merge("s", 2, [n1, n2], None)
assert code == 0 and line == "s: 2 pieces, 2 passed, 0 failed; unit-bound: report only; units-over: x 200 s of 180, y 300 s of 270", line
print("merge: ok")
PY
check "pieces: the merge sums counters, counts a whole suite's verdict once, fails on a missing or doubled piece and carries notes" "$work/merge.log" grep -q "^merge: ok$" "$work/merge.log"
check "pieces: tests/all.sh runs the long suites whole" /dev/null eval \
  '[ "$(grep -c -E "^suite (lsp|jvm-watch|modules|split) +\./tests/(lsp|jvm-watch|modules|split)\.sh$" tests/all.sh)" = 4 ]'
# A unit's bound (pieces.py bounds): three times its weight, 180 s at least, a unit of no weight at the suite's
# default's; one over it fails, named with its seconds and its bound, and those within pass.
printf 'gate-scripts light 55\ngate-scripts heavy 90\nother heavy 900\n' > "$work/bounds-weights"
printf 'light 166\nheavy 270\nno-weight 180\n' > "$work/bounds-in"
printf 'light 181\nheavy 271\nno-weight 180\n' > "$work/bounds-over"
PIECES_WEIGHTS=$work/bounds-weights python3 tests/support/pieces.py bounds gate-scripts "$work/bounds-in" > "$work/bounds-in.log" 2>&1
code_in=$?
PIECES_WEIGHTS=$work/bounds-weights python3 tests/support/pieces.py bounds gate-scripts "$work/bounds-over" > "$work/bounds-over.log" 2>&1
code_over=$?
check "pieces: a unit over its bound (three times its weight, 180 s at least) fails, named; within it passes" "$work/bounds-over.log" eval '
  [ $code_in = 0 ] && [ "$(cat "$work/bounds-in.log")" = "units: 3 timed, each within its bound (3 times its weight, 180 s at least)" ] && [ $code_over = 1 ] &&
  [ "$(cat "$work/bounds-over.log")" = "$(printf "%s\n" "FAIL units: light ran 181 s, over its bound of 180 s (3 times its weight of 55 s in tests/support/piece-weights.txt, 180 s at least)" \
    "FAIL units: heavy ran 271 s, over its bound of 270 s (3 times its weight of 90 s in tests/support/piece-weights.txt, 180 s at least)")" ]'
# on a machine of eight CPUs every bound doubles: 330 and 540
printf 'light 330\nheavy 541\n' > "$work/bounds-eight"
PIECES_WEIGHTS=$work/bounds-weights python3 tests/support/pieces.py bounds gate-scripts "$work/bounds-eight" --cpus=8 > "$work/bounds-eight.log" 2>&1
code_eight=$?
check "pieces: a unit's bound on a machine of fewer CPUs than the weights' sixteen is that many times larger" "$work/bounds-eight.log" eval '[ $code_eight = 1 ] &&
  [ "$(cat "$work/bounds-eight.log")" = "FAIL units: heavy ran 541 s, over its bound of 540 s (3 times its weight of 90 s in tests/support/piece-weights.txt, times 2 on this machine.s 8 CPUs, 180 s at least)" ] ||
  grep -q -x "FAIL units: heavy ran 541 s, over its bound of 540 s (3 times its weight of 90 s in tests/support/piece-weights.txt, times 2 on this machine.s 8 CPUs, 180 s at least)" "$work/bounds-eight.log"'
check "units: every unit of the suite's is timed and held to its bound, the last at the checks' end, a unit over it failing" /dev/null eval '
  [ "$(grep -c "^piece_ran [a-z-]*$" tests/gate-scripts.sh)" = "$(suite_units | wc -l)" ] && grep -q "^unit_close$" tests/gate-scripts.sh &&
  grep -q -x -F "check \"units: each unit within its bound (three times its weight, by the CPUs of its machine, 180 s at least)\" \"\$work/unit-bounds.log\" \\" tests/gate-scripts.sh &&
  grep -q -x -F "pieces_end \$((fail > 0)) passed=\$pass failed=\$fail \${over:+note:units-over=\$over}" tests/gate-scripts.sh'

fi
# The project records (bench/reference/records.scala) through bench/reference/ratchet.scala's verbs, the code the
# compile verbs hold their runs with, in a repository of their own: a stand-in project p whose transcripts name the
# errors a (an absolute path under the checkout, a message of two lines), a3 (a's message one line lower), b and c.
# need_records makes the repository once a run; the helpers below read it (the driver's record step too).
rec=
need_records() {
  [ -z "$rec" ] || return 0
  rec=$work/records
  mkdir -p "$rec/bench/reference" "$rec/bench/p" "$rec/bench/q" "$rec/tools" "$rec/co" "$rec/co2" "$rec/out" &&
    cp -R tools/script "$rec/tools/" && cp bench/reference/records.scala bench/reference/ratchet.scala "$rec/bench/reference/" &&
    for p in p q; do echo '{"commit": "c0ffee"}' > "$rec/bench/$p/pin.json" && echo '{}' > "$rec/bench/$p/generated.json"; done &&
    git -C "$rec" init -q || { echo "FAIL records: no repository in $rec"; fail=$((fail + 1)); }
}
commit_records() { git -C "$rec" add -A && git -C "$rec" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "$1"; }
diag() {
  local co=${2:-$rec/co}
  case $1 in
    a) printf '%s\n' "$co/modules/a/A.scala:2:15: error: Found:    (\"bad\" : String)" 'Required: Int' '  val a: Int = "bad"' '               ^^^^^' ;;
    a3) printf '%s\n' "$co/modules/a/A.scala:3:15: error: Found:    (\"bad\" : String)" 'Required: Int' '  val a: Int = "bad"' '               ^^^^^' ;;
    a3w) printf '%s\n' "$co/modules/a/A.scala:3:9: error: type mismatch: found String, required Int" '  val a: Int = "bad"' '         ^^^' ;;
    a3v) printf '%s\n' "$co/modules/a/A.scala:3:11: error: a String where an Int is required" '  val a: Int = "bad"' '           ^' ;;
    a4w) printf '%s\n' "$co/modules/a/A.scala:4:9: error: type mismatch: found String, required Int" '  val a: Int = "bad"' '         ^^^' ;;
    b) printf '%s\n' 'modules/b/B.scala:9:3: error: Not found: y' '  y' '  ^' ;;
    c) printf '%s\n' 'modules/c/C.scala:1:1: error: Not found: z' 'z' '^' ;;
  esac
}
# transcript <file> <exit> <errors...>: teq compile's transcript, core/compile with those errors (a warning between
# them), web/compile checked, the verb's end marker last.
transcript_of() {
  local f=$1 code=$2 d
  shift 2
  { echo "core/compile: ran"; for d in "$@"; do diag "$d" "${CO:-}"; printf '%s\n' 'modules/w/W.scala:1:1: warning: unused' 'w' '^'; done
    if [ $# = 0 ]; then echo "core/compile: checked in 5 ms"; else echo "core/compile: $# error$([ $# = 1 ] || echo s)"; fi
    echo "web/compile: 3 classes, 3 written in 4 ms"; echo "# exit $code"; } > "$f"
}
ratchet() { (cd "$rec" && timeout 120 "$TEQ" interp bench/reference/ratchet.scala -- "$@") > "$work/records.log" 2>&1; }
# held <transcript> [<project>] [options]: the transcript through the ratchet's compile verb as teq writes it, its
# builds' diagnostics recorded beside it (`<transcript>.out` and `.out.diagnostics`, tests/support/teq_channels.py).
held() {
  local t=$1 p=${2:-p}
  shift
  [ $# = 0 ] || shift
  python3 -u tests/support/teq_channels.py --records "$t.out.diagnostics" < "$t" > "$t.out" 2>&1
  ratchet compile "bench/$p" "$t.out" "${CWD:-$rec/co}" "$rec/co" "$rec/out" "$@"
}
if piece_has records; then
piece_ran records
need_records
transcript_of "$work/t-ab" 1 a b
held "$work/t-ab" p --baseline --binary "teq 0.1.8 aaaaaaaaa" && held "$work/t-ab"
code=$?
check "records: a baseline from master's binary, its evidence beside it and its paths the checkout's, a rerun within it" "$work/records.log" eval '[ $code = 0 ] &&
  grep -q -x "p: compile: 2 errors, within the record.s 2" "$work/records.log" && [ "$(grep -c "^error core/compile " "$rec/bench/p/errors.txt")" = 2 ] &&
  grep -q -x "kind baseline" "$rec/bench/p/errors.txt" && grep -q "^error core/compile modules/a/A.scala:2:15: error: Found: " "$rec/bench/p/errors.txt" &&
  ! grep -q -F "$rec" "$rec/bench/p/errors.txt" && [ -s "$rec/bench/p/errors.evidence.gz" ] && ! gzip -dc "$rec/bench/p/errors.evidence.gz" | grep -q -F "$rec" && grep -q -x "key web/compile" "$rec/bench/p/errors.txt"'
# A configuration's summary of ten seconds and more reads in seconds: the same judgment.
sed 's/^web\/compile: 3 classes, 3 written in 4 ms$/web\/compile: 3 classes, 3 written in 12.3 s/' "$work/t-ab" > "$work/t-ab-seconds"
held "$work/t-ab-seconds"
code=$?
check "records: a summary in seconds is a configuration's as one in milliseconds is" "$work/records.log" eval '[ $code = 0 ] && grep -q -x "p: compile: 2 errors, within the record.s 2" "$work/records.log" && grep -q "written in 12.3 s" "$work/t-ab-seconds"'
commit_records "master: the baseline"
transcript_of "$work/t-abc" 1 a b c
held "$work/t-abc"
code=$?
check "records: an error outside the record fails the line, printed in full" "$work/records.log" eval '[ $code = 1 ] &&
  grep -q -x "FAIL p: compile: 1 error new" "$work/records.log" && grep -q -x "  core/compile modules/c/C.scala:1:1: error: Not found: z" "$work/records.log" &&
  grep -q -x "  z" "$work/records.log"'
transcript_of "$work/t-b" 1 b
held "$work/t-b"
code=$?
check "records: an error gone passes, listed" "$work/records.log" eval '[ $code = 0 ] &&
  grep -q "^p: compile: gone 1 of the record.s 2" "$work/records.log" && grep -q "^  - core/compile modules/a/A.scala:2:15: " "$work/records.log" &&
  grep -q -x "p: compile: 1 error, within the record.s 2, gone 1" "$work/records.log"'
transcript_of "$work/t-aab" 1 a a b
held "$work/t-aab"
code=$?
check "records: an error twice where the record holds it once fails (the multiset's count)" "$work/records.log" eval '[ $code = 1 ] && grep -q -x "FAIL p: compile: 1 error new" "$work/records.log"'
transcript_of "$work/t-a3b" 1 a3 b
held "$work/t-a3b"
code=$?
check "records: an error fixed beside a new one of the same message one line lower fails, the fixed one gone" "$work/records.log" eval '[ $code = 1 ] &&
  grep -q -x "FAIL p: compile: 1 error new" "$work/records.log" && grep -q "^  core/compile modules/a/A.scala:3:15: " "$work/records.log" && grep -q "gone 1 of the record" "$work/records.log"'
CO=$rec/co2 transcript_of "$work/t-ab2" 1 a b
CWD=$rec/co2 held "$work/t-ab2"
code=$?
check "records: the same errors from another checkout's root are the record's" "$work/records.log" eval '[ $code = 0 ] && grep -q -x "p: compile: 2 errors, within the record.s 2" "$work/records.log"'
# Runs that are no evidence: each fails whatever its errors.
: > "$work/t-empty"
grep -v '^# exit' "$work/t-ab" > "$work/t-cut"
printf '%s\n' "core/compile: ran" "# exit 124" > "$work/t-timeout"
grep -v '^web/compile' "$work/t-ab" > "$work/t-uncovered"
{ grep -v '^web/compile\|^# exit' "$work/t-ab"; echo "teq: web/compile: the build's thread panicked"; echo "# exit 1"; } > "$work/t-panic"
{ grep -v '^# exit' "$work/t-ab"; echo "teq: the daemon ended without an answer (see x)"; echo "# exit 2"; } > "$work/t-daemon"
{ grep -v '^# exit' "$work/t-ab"; echo "web/compile: checked in 2 ms"; echo "# exit 1"; } > "$work/t-twice"
sed 's/^core\/compile: 2 errors$/core\/compile: 3 errors/' "$work/t-ab" > "$work/t-count"
sed 's/^# exit 1$/# exit 0/' "$work/t-ab" > "$work/t-exit"
missing=
for t in empty:"no end marker" cut:"no end marker" timeout:"teq timed out" uncovered:"web/compile: not covered" panic:"web/compile: teq crashed: the build's thread panicked" \
  daemon:"teq crashed: the daemon ended without an answer" twice:"web/compile: covered 2 times" count:"core/compile: 3 errors reported, 2 printed" exit:"teq exits 0, where its diagnostics give 1"; do
  held "$work/t-${t%%:*}" && missing="$missing ${t%%:*}(passed)"
  grep -q "^FAIL p: compile: .*${t#*:}" "$work/records.log" || missing="$missing ${t%%:*}(no '${t#*:}')"
done
check "records: an empty or cut transcript, a timeout, a configuration not covered or twice, a panic, a daemon gone, a count or an exit not the diagnostics' each fail" /dev/null eval '[ -z "$missing" ] || { echo "not as expected:$missing"; false; }'
cp "$rec/bench/p/errors.txt" "$work/errors-1.txt"
held "$work/t-abc" p --record
code=$?
check "records: a failed run records nothing" "$work/records.log" eval '[ $code = 1 ] && grep -q -x "FAIL p: compile: a failed run records nothing" "$work/records.log" &&
  cmp -s "$rec/bench/p/errors.txt" "$work/errors-1.txt" && [ ! -e "$rec/bench/p/errors.txt.proposed" ]'
held "$work/t-b" p --record --binary "teq 0.1.8 bbbbbbbbb" && ratchet check HEAD
code=$?
check "records: an improvement recorded from a passing run, staged and installed, the check counting it against master's" "$work/records.log" eval '[ $code = 0 ] &&
  [ "$(grep -c "^error " "$rec/bench/p/errors.txt")" = 1 ] && grep -q -x "kind record" "$rec/bench/p/errors.txt" && [ ! -e "$rec/bench/p/errors.txt.proposed" ] &&
  grep -q -x "records: bench/p/errors.txt: 1 error, 1 fewer than master.s 2" "$work/records.log"'
commit_records "master: the improvement landed with its record"
held "$work/t-ab"
code=$?
cp "$work/errors-1.txt" "$rec/bench/p/errors.txt" && sed -i 's/^kind baseline$/kind record/' "$rec/bench/p/errors.txt" && ratchet check HEAD
code2=$?
check "records: a resolved error reintroduced after its record landed fails the run, and the record widened back fails the check" "$work/records.log" eval '[ $code = 1 ] && [ $code2 = 1 ] &&
  grep -q "^FAIL records: bench/p/errors.txt: the record widens the accepted one by 1:" "$work/records.log"'
git -C "$rec" checkout -q bench/p/errors.txt
transcript_of "$work/t-bc" 1 b c
cp "$rec/bench/p/errors.txt" "$work/errors-2.txt"
{ cat "$work/errors-2.txt"; echo "error core/compile modules/c/C.scala:1:1: error: Not found: z\\nz\\n^"; } > "$rec/bench/p/errors.txt"
held "$work/t-bc"
code=$?
ratchet check HEAD
code2=$?
git -C "$rec" checkout -q bench/p/errors.txt
check "records: a record widened beside the run that needs it passes the run and fails the check against master's" "$work/records.log" eval '[ $code = 0 ] && [ $code2 = 1 ] &&
  grep -q "^FAIL records: bench/p/errors.txt: the record widens the accepted one by 1:" "$work/records.log" && grep -q "^  + core/compile modules/c/C.scala:1:1: " "$work/records.log"'
held "$work/t-b" p --baseline
code=$?
held "$work/t-b" p --migrate "nothing moved"
code2=$?
check "records: a baseline over a record, and a migration over unchanged inputs, are refused" "$work/records.log" eval '[ $code = 1 ] && [ $code2 = 1 ] &&
  grep -q "^FAIL p: compile: the migrate is refused: a migrate over the accepted record.s inputs" "$work/records.log" && git -C "$rec" diff --quiet &&
  [ ! -e "$rec/bench/p/errors.txt.proposed" ]'
# A migration over unchanged inputs that moves an accepted error (the same message, one line lower) is admitted; one
# that adds an error no lost item matches by its message is refused (a project of its own, m, so the record stays).
mkdir -p "$rec/bench/m" && echo '{"commit": "c0ffee"}' > "$rec/bench/m/pin.json" && echo '{}' > "$rec/bench/m/generated.json"
held "$work/t-ab" m --baseline --binary "teq 0.1.8 aaaaaaaaa" && commit_records "m: the baseline"
held "$work/t-a3b" m --migrate "the error moved one line lower" && ratchet check HEAD
code=$?
moved_kind=$(sed -n "s/^kind //p" "$rec/bench/m/errors.txt")
commit_records "m: the migration"
held "$work/t-abc" m --migrate "nothing moved, c added"
code2=$?
check "records: a migration over unchanged inputs is admitted when it moves an error and refused when it adds one" "$work/records.log" eval '[ $code = 0 ] && [ "$moved_kind" = migrate ] &&
  grep -q "modules/a/A.scala:3:15: " "$rec/bench/m/errors.txt" && ! grep -q "modules/a/A.scala:2:15: " "$rec/bench/m/errors.txt" && [ $code2 = 1 ] &&
  grep -q "adds 1 item no lost item matches by its message" "$work/records.log"'
git -C "$rec" checkout -q bench/m
# A migration that words an accepted error otherwise at its place (the same line of the same file, another message and
# column) is admitted: the place was in the debt and stays in it.
transcript_of "$work/t-a3wb" 1 a3w b
held "$work/t-a3wb" m --migrate "the error is worded otherwise" && ratchet check HEAD
code=$?
placed=$(grep -c "^records: bench/m/errors.txt: 2 errors, a migration (the error is worded otherwise) from master.s 2: 1 added, 0 paired with a lost item by the message, 1 by the place$" "$work/records.log")
check "records: a migration over unchanged inputs is admitted when it words an error otherwise at its place, the check saying so" "$work/records.log" eval '[ $code = 0 ] && [ "$placed" = 1 ] &&
  grep -q "modules/a/A.scala:3:9: error: type mismatch: found String, required Int" "$rec/bench/m/errors.txt" && ! grep -q "modules/a/A.scala:3:15: " "$rec/bench/m/errors.txt" &&
  [ "$(grep -c "^error core/compile " "$rec/bench/m/errors.txt")" = 2 ]'
git -C "$rec" checkout -q bench/m
# The place is the line of the file under its configuration, an item once: the new words one line lower, the same line
# under the other configuration, and a second item at the place of one lost are each refused, and a step of the record
# (--record) takes no new words at all; the record stays as it was.
unplaced="adds 1 item no lost item matches by its message or by its place"
transcript_of "$work/t-a4wb" 1 a4w b
held "$work/t-a4wb" m --migrate "other words one line lower"
c1=$?; n1=$(grep -c "$unplaced" "$work/records.log")
{ echo "core/compile: ran"; diag b; echo "core/compile: 1 error"; echo "web/compile: ran"; diag a3w; echo "web/compile: 1 error"; echo "# exit 1"; } > "$work/t-web-a3w"
held "$work/t-web-a3w" m --migrate "other words under the other configuration"
c2=$?; n2=$(grep -c "$unplaced" "$work/records.log")
transcript_of "$work/t-a3wvb" 1 a3w a3v b
held "$work/t-a3wvb" m --migrate "two items at the place of one"
c3=$?; n3=$(grep -c "$unplaced" "$work/records.log")
held "$work/t-a3wb" m --record
c4=$?
check "records: a migration is refused for other words at another line, under another configuration and twice at one place, and a record step for any" "$work/records.log" eval '[ "$c1 $c2 $c3 $c4" = "1 1 1 1" ] &&
  [ "$n1 $n2 $n3" = "1 1 1" ] && git -C "$rec" diff --quiet -- bench/m && [ ! -e "$rec/bench/m/errors.txt.proposed" ]'
git -C "$rec" checkout -q bench/m
echo '{"target/teq/p/compile/src_managed": "1234"}' > "$rec/bench/p/generated.json"
held "$work/t-b"
code=$?
held "$work/t-ab" p --migrate "the generated sources moved" && ratchet check HEAD
code2=$?
check "records: new generated inputs fail the run until a migration, admitted with its reason and evidence" "$work/records.log" eval '[ $code = 1 ] && [ $code2 = 0 ] &&
  grep -q -x "kind migrate" "$rec/bench/p/errors.txt" && grep -q -x "reason the generated sources moved" "$rec/bench/p/errors.txt" &&
  grep -q -x "records: bench/p/errors.txt: 2 errors, a migration (the generated sources moved) from master.s 1" "$work/records.log"'
git -C "$rec" checkout -q bench/p
git -C "$rec" rm -q bench/p/errors.txt && ratchet check HEAD
code=$?
held "$work/t-b"
code2=$?
git -C "$rec" checkout -q HEAD -- bench/p/errors.txt
transcript_of "$work/t-none" 0
transcript_of "$work/t-c" 1 c
held "$work/t-none" q --baseline && held "$work/t-none" q
code3=$?
held "$work/t-c" q
code4=$?
check "records: a record removed fails the check and its line, a deliberately empty one holds a clean run to none" "$work/records.log" eval '[ $code = 1 ] && [ $code2 = 1 ] && [ $code3 = 0 ] && [ $code4 = 1 ] &&
  [ "$(grep -c "^error " "$rec/bench/q/errors.txt")" = 0 ]'
# A configuration whose build failed outright: its whole block (a generator's run under teq interp, its own
# diagnostics among the lines) is one item, the next configuration's summary claiming its own errors; a failure of the
# same first line and another explanation is another item.
mkdir -p "$rec/bench/f" && cp "$rec/bench/q/pin.json" "$rec/bench/q/generated.json" "$rec/bench/f/"
failed_outright() {
  { echo 'teq: core/compile: command generator 0 of core/compile: `teq interp gen.scala` failed (exit status: 3): package p'
    printf '%s\n' "+> gen.scala:4:7: error: the constructor of $1 is private" '  new PrintStream(o)' '      ^' 'trait Generated'
    diag b; echo "web/compile: 1 error"; echo "# exit 1"; } > "$2"
}
failed_outright PrintStream "$work/t-failed"
failed_outright FileWriter "$work/t-failed-other"
held "$work/t-failed" f --baseline && held "$work/t-failed" f
code=$?
held "$work/t-failed-other" f
code2=$?
check "records: a build failed outright is its whole block, the next configuration's summary claiming its own; another explanation fails" "$work/records.log" eval '[ $code = 0 ] && [ $code2 = 1 ] &&
  grep -q -x "error core/compile teq: command generator 0 of core/compile: \`teq interp gen.scala\` failed (exit status: 3): package p\\\\ngen.scala:4:7: error: the constructor of PrintStream is private\\\\n  new PrintStream(o)\\\\n      ^\\\\ntrait Generated" "$rec/bench/f/errors.txt" &&
  grep -q "^error web/compile modules/b/B.scala:9:3: error: Not found: y" "$rec/bench/f/errors.txt" && [ "$(grep -c "^error " "$rec/bench/f/errors.txt")" = 2 ] &&
  grep -q -x "FAIL f: compile: 1 error new" "$work/records.log" && grep -q "the constructor of FileWriter is private" "$work/records.log"'
# A crash of teq's and an error counted without its diagnostic are no outcome: neither a baseline nor a migration
# records one, and a judged run fails on it whatever the record holds.
mkdir -p "$rec/bench/k" && cp "$rec/bench/q/pin.json" "$rec/bench/q/generated.json" "$rec/bench/k/"
printf '%s\n' "teq: core/compile: the build's thread panicked" "web/compile: checked in 2 ms" "# exit 1" > "$work/t-crash"
printf '%s\n' "core/compile: 1 error" "web/compile: checked in 2 ms" "# exit 1" > "$work/t-uncounted"
printf '%s\n' "core/compile: ran" "thread 'main' panicked at src/typer/mod.rs:1:1:" "core/compile: checked in 2 ms" "web/compile: checked in 2 ms" "# exit 1" > "$work/t-panicked"
held "$work/t-crash" k --baseline; c1=$?
held "$work/t-uncounted" k --baseline; c2=$?
held "$work/t-panicked" k --baseline; c3=$?
none=$([ ! -e "$rec/bench/k/errors.txt" ] && echo none)
transcript_of "$work/t-k" 0
held "$work/t-k" k --baseline && echo '{"x": "moved"}' > "$rec/bench/k/generated.json" && held "$work/t-crash" k --migrate "a crash moved in"; c4=$?
grep -q -x "kind baseline" "$rec/bench/k/errors.txt" && migrated=no
echo '{}' > "$rec/bench/k/generated.json"
held "$work/t-uncounted" k; c5=$?
check "records: a crash, a panic and an error without its diagnostic are recorded by no baseline or migration and fail a judged run" "$work/records.log" eval '[ $c1 = 1 ] && [ $c2 = 1 ] && [ $c3 = 1 ] && [ $c4 = 1 ] && [ $c5 = 1 ] &&
  [ "$none" = none ] && [ "$migrated" = no ] && grep -q "^FAIL k: compile: core/compile: 1 errors reported without a diagnostic" "$work/records.log"'
# Duplicate coverage is refused before a baseline is published: a configuration summarised twice records nothing.
mkdir -p "$rec/bench/d" && cp "$rec/bench/q/pin.json" "$rec/bench/q/generated.json" "$rec/bench/d/"
{ grep -v '^# exit' "$work/t-none"; echo "web/compile: checked in 2 ms"; echo "# exit 0"; } > "$work/t-twice-clean"
held "$work/t-twice-clean" d --baseline
code=$?
check "records: a baseline over a configuration covered twice records nothing" "$work/records.log" eval '[ $code = 1 ] && [ ! -e "$rec/bench/d/errors.txt" ] &&
  grep -q "web/compile: covered 2 times" "$work/records.log"'
# A floor goes with neither its record nor its project: the check enumerates master's records as well as the head's,
# so a project's directory removed whole (its pin and its records) fails it.
rm -rf "$rec/bench/k" "$rec/bench/d" "$rec/bench/f"
commit_records "master: records of f and q" && rm -rf "$rec/bench/q" && ratchet check HEAD
code=$?
git -C "$rec" checkout -q HEAD -- bench/q
check "records: a project's directory removed with its pin and records fails the check" "$work/records.log" eval '[ $code = 1 ] &&
  grep -q "^FAIL records: bench/q/errors.txt: the record is removed" "$work/records.log"'

# The accepted records are master's as it is: a head forked before master stepped a record down is refused against
# master until it contains that step, and passes once rebased onto it.
git -C "$rec" branch -q -M master && git -C "$rec" checkout -q -b candidate && git -C "$rec" checkout -q master
held "$work/t-none" p --record && commit_records "master: p's record stepped to none"
code=$?
git -C "$rec" checkout -q candidate
ratchet check master
code2=$?
git -C "$rec" rebase -q master && ratchet check master
code3=$?
git -C "$rec" checkout -q master
check "records: a head forked before master stepped a record down is refused against master, and passes rebased onto it" "$work/records.log" eval '[ $code = 0 ] && [ $code2 = 1 ] && [ $code3 = 0 ]'

fi
if piece_has setup; then
piece_ran setup
# The setup of the projects' checkouts (bench/gate-projects/setup.scala) over a stand-in project in a copy of the
# tree, its driver a stand-in whose checkout installs the npm fixture and whose export refuses a checkout without it:
# a run makes the machine ready; with the fixture deleted, a second run installs it again before calling the machine
# ready; a run whose checkout fails removes the ready mark and writes no environment.
st=$work/setup-tree
mkdir -p "$st/bench/gate-projects" "$st/bench/airstream" "$st/tools" "$work/setup-bin" "$work/setup-jdk/bin" &&
  cp -R tools/script "$st/tools/" && cp bench/gate-projects/setup.scala bench/gate-projects/services.json "$st/bench/gate-projects/" &&
  cp bench/airstream/pin.json "$st/bench/airstream/" || { echo "FAIL setup: no tree in $st"; fail=$((fail + 1)); }
cat > "$st/bench/airstream/airstream.scala" <<'SCALA'
//> using file ../../tools/script
// A stand-in of Airstream's script (tests/gate-scripts.sh): checkout installs the npm fixture, export needs it.
import java.nio.file.{Files, Paths}
@main def airstream(argv: String*): Unit = Script.run {
  val args = new Args(argv, "stand-in")
  args.teq("")
  val Vector(verb, checkout, _) = args.exactly(3)
  val co = Paths.get(checkout)
  verb match
    case "checkout" =>
      if Files.exists(Paths.get("bench/airstream/fail-checkout")) then Log.die("airstream: the checkout fails (a stand-in)")
      Files.createDirectories(co.resolve(".git"))
      Files.createDirectories(co.resolve("node_modules/jsdom"))
      println(s"airstream: $co at the pin, its npm fixture installed (a stand-in)")
    case "export" =>
      if !Files.isDirectory(co.resolve("node_modules/jsdom")) then Log.die(s"airstream: no npm fixture in $co: run the verb checkout")
      Files.createDirectories(co.resolve("target/teq"))
      Files.writeString(co.resolve("target/teq/teq.lock"), "projects:\n")
      println("airstream: exported (a stand-in)")
}
SCALA
for t in curl tar node npm sbt; do printf '#!/bin/sh\necho "%s stand-in"\n' "$t" > "$work/setup-bin/$t"; chmod +x "$work/setup-bin/$t"; done
java_major=$(python3 -c "import json; print(json.load(open('bench/airstream/pin.json'))['java'])")
printf '#!/bin/sh\necho %s >&2\n' "'openjdk version \"$java_major\" 2026-01-01'" > "$work/setup-jdk/bin/java"
chmod +x "$work/setup-jdk/bin/java"
setup_run() { (cd "$st" && PATH="$work/setup-bin:$PATH" JAVA_HOME="$work/setup-jdk" timeout 120 "$TEQ" interp bench/gate-projects/setup.scala -- "$work/sp" --projects airstream --teq "$TEQ") > "$1" 2>&1; }
setup_run "$work/setup-1.log"
code=$?
rm -rf "$work/sp/airstream/node_modules"
setup_run "$work/setup-2.log"
code2=$?
touch "$st/bench/airstream/fail-checkout"
setup_run "$work/setup-3.log"
code3=$?
check "setup: a machine ready, its npm fixture deleted and installed again before it is ready again, a failed checkout leaving it not ready" "$work/setup-2.log" eval '[ $code = 0 ] && [ $code2 = 0 ] && [ $code3 = 1 ] &&
  grep -q "setup: airstream-checkout: passed" "$work/setup-2.log" && grep -q "setup: airstream-export: passed" "$work/setup-2.log" &&
  [ -d "$work/sp/airstream/node_modules/jsdom" ] && grep -q "FAIL setup: not ready: airstream" "$work/setup-3.log" && [ ! -e "$work/sp/ready" ] &&
  grep -q -x "export GATE_AIRSTREAM_CHECKOUT=$work/sp/airstream" "$work/sp/gate-projects.env"'

fi
# The gate's driver over stand-in machines: need_driver builds them and the landing once a run.
driver_ready=
need_driver() {
  [ -z "$driver_ready" ] || return 0
  driver_ready=1
agent=$work/agent
mkdir -p "$agent/bin" "$agent/scala3/tests"
printf '%s\n' '#!/bin/bash' 'case $1 in' \
  '  -V) echo "cargo 1.0.0 (stand-in)" ;;' \
  '  build) dir=${CARGO_TARGET_DIR:-target}; profile=release; prev=; for a in "$@"; do [ "$prev" != --target-dir ] || dir=$a; [ "$prev" != --profile ] || profile=$a; prev=$a; done' \
  '    [ ! -e "$HOME/slow-build" ] || { echo started > "$HOME/slow-build-started"; for i in $(seq 1 "$(cat "$HOME/slow-build")"); do [ ! -e "$HOME/build-go" ] || break; sleep 1; done; echo ended > "$HOME/slow-build-ended"; }' \
  '    case $profile in *checks) [ ! -e checks-fail ] || { echo "error: a planted failure of the assertion-enabled build" >&2; exit 101; } ;; esac' \
  '    kind=; case $profile in *checks) kind=" assertions"; [ -e "$dir/$profile/teq" ] || echo "   Compiling a-dependency v0.0.0 (stand-in)"; echo "   Compiling teq v0.1.8 (stand-in)" ;; esac' \
  '    mkdir -p "$dir/$profile" && printf "#!/bin/bash\\n[ \"\$1\" != --version ] || { echo \"teq 0.1.8 %s%s\"; exit 0; }\\nexec \"%s\" \"\$@\"\\n" "$TEQ_REVISION" "$kind" "$GATE_AGENT_TEQ" > "$dir/$profile/teq" && chmod +x "$dir/$profile/teq"' \
  '    echo "    Finished \`$profile\` profile [optimized] target(s) in 0.01s (stand-in)" ;;' \
  '  *) echo "cargo stand-in: no $1" >&2; exit 1 ;;' 'esac' > "$agent/bin/cargo"
printf '%s\n' '#!/bin/bash' 'printf "rustc 1.0.0 (stand-in)\nbinary: rustc\ncommit-hash: 0\nhost: x86_64-unknown-linux-gnu\nrelease: 1.0.0\nLLVM version: 0\n"' > "$agent/bin/rustc"
chmod +x "$agent/bin/cargo" "$agent/bin/rustc"
landing=$work/landing
scripts=$PWD/tests/gate-agent
# The landing: this tree's files in a repository of their own (the tree may be a mirror without one), the
# comparison's stand-in, and bench/reference.txt naming the landing's first commit, so that every revision the gate
# resolves is the landing's. The list is NUL-separated, a name git would quote (tests/semanticdb's `unicode` group
# holds one) taken as it is; one is planted beside them, and the machines' copies of the head are to hold it.
quoted=tests/gate-agent/$(printf 'A\342\200\215B.txt')
mkdir -p "$landing" && git -C "$landing" init -q &&
  { git ls-files -z -co --exclude-standard 2> /dev/null || find . -type f ! -path './out/*' ! -path './target/*' ! -path './.git/*' -print0; } |
  tar --null -cf - -T - | tar -xf - -C "$landing" && cp tests/gate-agent/pairs.py "$landing/bench/pairs.py" &&
  echo "a name git quotes" > "$landing/$quoted" &&
  git -C "$landing" add -A && git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "the tree" &&
  echo "reference $(git -C "$landing" rev-parse --short HEAD) 2026-10-14 ceiling 1.20 the landing's own" >> "$landing/bench/reference.txt" &&
  git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "the reference" ||
  { echo "FAIL driver: no landing in $landing"; fail=$((fail + 1)); }
  times_before=$(cat "$landing/tests/gate-times.txt")
}
if piece_has pieces-mutants; then
piece_ran pieces-mutants
need_stand
need_driver
# A program's body run twice behind its one guard, another's guard kept and its body dropped, a section's body
# dropped behind its guard, a retype session called twice and another's call deleted: each fails the piece, on a
# copy of tests/jvm-watch.sh in the landing.
python3 - "$landing/tests/jvm-watch.sh" <<'PY'
import re, sys
path = sys.argv[1]
s = open(path).read()
twice = 'piece_has "passing/$name" && program_case "$name" "passing/$name"'
dropped = 'piece_has "watch-only/$name" && program_case "$name" "watch-only/$name"'
assert twice in s and dropped in s
s = s.replace(twice, 'piece_has "passing/$name" && { program_case "$name" "passing/$name"; program_case "$name" "passing/$name"; }')
s = s.replace(dropped, 'piece_has "watch-only/$name" && :')
retype = 'piece_has "retype/$name" && "retype_$name" $PIN'
assert retype in s
s = s.replace(retype, 'piece_has "retype/$name" && { [ "$name" = reads ] || "retype_$name" $PIN; [ "$name" != entry ] || "retype_$name" $PIN; }')
s, n = re.subn(r"(?ms)^if piece_has owned-mirrors; then\n.*?^fi\n", "if piece_has owned-mirrors; then\n  :\nfi\n", s)
assert n == 1
open(path, "w").write(s)
PY
(cd "$landing" && env PATH="$stand:$PATH" TEQ="$stand/teq" REAL_NODE="$real_node" PIECES_STAMP_ONLY=1 timeout 300 tests/jvm-watch.sh --piece 1/1) > "$work/mutants.log" 2>&1
code=$?
git -C "$landing" checkout -q tests/jvm-watch.sh
check "pieces: a body run twice behind its guard, or dropped behind it, a retype session called twice or not at all, fails the piece" "$work/mutants.log" eval '[ $code = 1 ] &&
  grep -q -x "FAIL pieces: the unit retype/entry ran 2 times, 1 due" "$work/mutants.log" &&
  grep -q -x "FAIL pieces: the unit retype/reads never ran" "$work/mutants.log" &&
  [ "$(grep -c -E "^FAIL pieces: the unit passing/[^ ]+ ran 2 times, 1 due$" "$work/mutants.log")" = "$(python3 tests/support/pending.py passing jvm | wc -w)" ] &&
  [ "$(grep -c -E "^FAIL pieces: the unit watch-only/[^ ]+ never ran$" "$work/mutants.log")" = 6 ] &&
  grep -q -x "FAIL pieces: the unit owned-mirrors never ran" "$work/mutants.log"'
fi
# gate <log> <pool lines> <gate's arguments...>: the landing's gate over a fresh pool of stand-in machines.
gate() {
  local log=$1 pool=$2
  shift 2
  rm -rf "$agent/machines" "$agent/claims" "$agent/marks"
  # the head's kept builds (tests/gate.sh's GATE_KEPT_DIR) are each gate's own, but where a cell keeps them (keep_kept)
  [ -n "${keep_kept:-}" ] || rm -rf "$agent/kept"
  printf '%s\n' "$pool" > "$agent/pool"
  # a stand-in is a machine of eight CPUs, whatever this one's (its look's `cpus`, which the deal and --record read),
  # but where a cell plants another (GATE_ENV_<machine>)
  for m in $(awk '{print $1}' "$agent/pool"); do mkdir -p "$agent/machines/$m"; printf 'export SCALA3=%s\nexport GATE_CPUS=8\n' "$agent/scala3" > "$agent/machines/$m/env"; done
  # a machine's own login assignments (a project's checkout), GATE_ENV_<machine>
  for m in $(awk '{print $1}' "$agent/pool"); do v=GATE_ENV_$m; [ -z "${!v}" ] || echo "${!v}" >> "$agent/machines/$m/env"; done
  # a machine where master's and the reference's builds are kept (kept=<machine>: their directories under its
  # ~/teq-bin by their sources, as tests/gate-compare.sh keeps them), and one whose builds wait slow=<seconds> for a
  # build-go file in its home that no cell writes (the stand-in cargo marks slow-build-started and slow-build-ended there)
  for m in ${kept:-}; do
    for r in HEAD "$(awk '$1 == "reference" || $1 == "advance" {r = $2} END {print r}' "$landing/bench/reference.txt")"; do
      k=$(cd "$landing" && python3 tests/support/compiler_inputs.py key "$r")
      mkdir -p "$agent/machines/$m/teq-bin/$k-planted" && : > "$agent/machines/$m/teq-bin/$k-planted/teq"
    done
  done
  for m in ${kept:-}; do [ -z "${slow:-}" ] || echo "$slow" > "$agent/machines/$m/slow-build"; done
  # the gate's own settings and the machine contract's variables of this machine's shell are not the stand-ins'; their
  # temporary directory is the cell's own, so that what a stand-in leaves there (tests/support/jars.sh's directory of
  # its checkout, a mirror's that no later run reuses) goes with the cell's work
  mkdir -p "$agent/tmp"
  (cd "$landing" && for v in $(compgen -e | grep -E '^(GATE_|LILA_|APP_|CHAIN_KNOWN$|SCALAC_KNOWN$|NODE$)' | grep -v '^GATE_AGENT_'); do unset "$v"; done &&
    env -u JOBS PATH="$agent/bin:$PATH" TMPDIR="$agent/tmp" REMOTE_AGENT="${remote_agent:-$scripts}" GATE_AGENT_ROOT="$agent" GATE_AGENT_TEQ="$TEQ" \
    CARGO_HOME="$agent/cargo-home" GATE_KEPT_DIR="$agent/kept" GATE_POLL_SECONDS=2 \
    GATE_CLAIM_WAIT=6 GATE_CLAIM_SECONDS=6 GATE_HEAD_WAIT=120 ${suite_seconds:+GATE_SUITE_SECONDS=$suite_seconds} \
    ${compare_stall:+GATE_COMPARE_STALL=$compare_stall} ${compare_target:+GATE_COMPARE_TARGET=$compare_target} \
    ${compare_machines:+GATE_COMPARE_MACHINES=$compare_machines} ${expected_refusals:+APP_EXPECTED_REFUSALS=$expected_refusals} \
    ${compare_seconds:+GATE_COMPARE_SECONDS=$compare_seconds} ${app_cypress:+APP_CYPRESS=$app_cypress} \
    timeout 300 "${driver:-.}/tests/gate.sh" "$landing" "$@") > "$log" 2>&1 &
  local run=$! watch= code
  # stop_at=<file>: the gate stopped as a kill of its run stops it (TERM) the moment the file appears, at most 200 s on
  if [ -n "${stop_at:-}" ]; then
    { for i in $(seq 1 200); do [ ! -e "$stop_at" ] || { pkill -TERM -P "$run"; break; }; sleep 1; done; } &
    watch=$!
  fi
  wait "$run"
  code=$?
  [ -z "$watch" ] || kill "$watch" 2> /dev/null
  return $code
}
row() { grep -E "^$1 +$2 " "$3"; }
if piece_has driver-ship; then
piece_ran driver-ship
need_driver
GATE_AGENT_CORRUPT=m3 gate "$work/driver-1.log" "$(printf 'm1 free\nm2 free\nm3 free\nh1 free holds=lila,airstream\nb1 busy')" --only parser,fold,planted,lila-export --record
code=$?
log=$work/driver-1.log
check "driver: the builder's head shipped, a spoilt copy refused, lila's line on its machine, nothing recorded" "$log" eval '[ $code = 1 ] &&
  row build m1 "$log" | grep -q "ok .*Finished" && row build m2 "$log" | grep -q "ok .*the head.s binary from m1 after .*s, its digest" &&
  row build m3 "$log" | grep -q "ok .*built here, the head.s binary from m1 refused: its digest is not the builder.s" && row build h1 "$log" | grep -q "ok .*the head.s binary from m1" &&
  row ship m1 "$log" | grep -q "ok .*from m1 to 2 shards" && row lila-export h1 "$log" | grep -q "FAIL .*needs GATE_LILA_CHECKOUT" &&
  row parser "m[123]" "$log" | grep -q " ok " && row fold "m[123]" "$log" | grep -q " ok " && row planted "m[123]" "$log" | grep -q " ok " &&
  ! grep -q "^claim  *h1 " "$log" && grep -q "^gate: no times recorded" "$log" && [ "$times_before" = "$(cat "$landing/tests/gate-times.txt")" ] &&
  grep -q "^gate: [0-9]*m[0-9]*s from its first command to its last, within thirty minutes" "$log"'
check "driver: a file whose name git quotes reaches the machines with the head's tree" "$log" eval \
  '! grep -q "rsync" "$log" && [ -f "$agent/machines/m1/rw/teq/$quoted" ] && [ -f "$agent/machines/m2/rw/teq/$quoted" ]'
# what a stand-in leaves in its temporary directory is the cell's: the directory tests/support/jars.sh names for m1's
# mirror (its look sources jars.sh there) is under the cell's work, none in this machine's temporary directory
mirror_scratch=teq-$(printf %s "$agent/machines/m1/rw/teq" | cksum | cut -d' ' -f1)
check "driver: a stand-in's temporary directory is the cell's own, nothing of its mirror's left beside this machine's" "$log" eval \
  '[ -d "$agent/tmp/$mirror_scratch" ] && [ ! -e "${TMPDIR:-/tmp}/$mirror_scratch" ]'
# The build manifest's source is the key of the compiler's inputs the tree built, from their bytes
# (tests/support/build-manifest.sh `manifest`, tests/support/compiler_inputs.py key-tree), never a hash handed in: on a
# planted repository of a crate (its src and Cargo.toml, the two scripts, a stand-in rustc and cargo, a teq naming the
# commit), the commit's own build is received as the build of its revision and the commit's key, and is of its
# sources (`of_sources`, the builder's and the comparison machine's own test of what they built); the same revision
# built from the tree with a source file edited is refused by both, by the manifest's source.
mt=$work/manifest-tree
mkdir -p "$mt/tests/support" "$mt/src" "$mt/target/release" "$mt/bin"
cp tests/support/build-manifest.sh tests/support/compiler_inputs.py "$mt/tests/support/"
printf 'fn main() {}\n' > "$mt/src/main.rs"
printf '[package]\nname = "teq"\n' > "$mt/Cargo.toml"
printf '#!/bin/sh\nprintf "rustc 1.0.0\\nrelease: 1.0.0\\ncommit-hash: 0\\nhost: x86_64-unknown-linux-gnu\\nLLVM version: 0\\n"\n' > "$mt/bin/rustc"
printf '#!/bin/sh\necho "cargo 1.0.0 (stand-in)"\n' > "$mt/bin/cargo"
chmod +x "$mt/bin/rustc" "$mt/bin/cargo"
(cd "$mt" && git init -q && git add src Cargo.toml tests &&
  git -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "a crate") > "$work/manifest.log" 2>&1
mrev=$(git -C "$mt" rev-parse --short HEAD)
printf '#!/bin/sh\necho "teq 0.1.8 %s"\n' "$mrev" > "$mt/target/release/teq" && chmod +x "$mt/target/release/teq"
mkey=$(cd "$mt" && python3 tests/support/compiler_inputs.py key HEAD)
# manifest_cell <name>: the tree's build and its manifest side by side in a directory, as a machine receives them, and
# received's answer for the commit's revision and key
manifest_cell() {
  local d=$work/manifest-$1
  mkdir -p "$d" && cp "$mt/target/release/teq" "$d/teq"
  (cd "$mt" && PATH=$mt/bin:$PATH bash -c '. tests/support/build-manifest.sh && manifest . "$1"' _ "$mrev") > "$d/manifest" 2>> "$work/manifest.log"
  (cd "$mt" && bash -c '. tests/support/build-manifest.sh && received "$@"' _ "$d" "$mrev" "$mkey" "$(sha256sum "$d/teq" | cut -d' ' -f1)") > "$d/why" 2>&1
  echo $? > "$d/code"
}
manifest_cell clean
[ "$(cat "$work/manifest-clean/code")" = 0 ] && grep -q -x "source $mkey" "$work/manifest-clean/manifest" ||
  echo "the commit's own build: received $(cat "$work/manifest-clean/code"), $(cat "$work/manifest-clean/why"); its manifest's source $(sed -n 's/^source //p' "$work/manifest-clean/manifest"), the commit's $mkey" >> "$work/manifest.log"
printf 'fn main() { println!("edited"); }\n' > "$mt/src/main.rs"
manifest_cell edited
[ "$(cat "$work/manifest-edited/code")" = 1 ] && grep -q "^its manifest is not the build of $mrev ($mkey)" "$work/manifest-edited/why" ||
  echo "the commit's revision built from its tree with src/main.rs edited: received $(cat "$work/manifest-edited/code"), $(cat "$work/manifest-edited/why"); its manifest's source $(sed -n 's/^source //p' "$work/manifest-edited/manifest")" >> "$work/manifest.log"
of_sources_of() { (cd "$mt" && bash -c '. tests/support/build-manifest.sh && of_sources "$1" "$2"' _ "$work/manifest-$1/manifest" "$mkey"); }
of_sources_of clean > /dev/null || echo "the commit's own build: of_sources refuses it as the commit's sources" >> "$work/manifest.log"
why=$(of_sources_of edited) && echo "the edited tree's build: of_sources takes it as the commit's sources" >> "$work/manifest.log"
[[ $why == "the tree built is not of the sources $mkey: its compiler inputs' key is "* ]] || echo "of_sources' reason for the edited tree's build: $why" >> "$work/manifest.log"
# an empty key (the inputs unread: a python3 that does not start) holds no build, even one whose manifest's source is
# as empty: both refuse it, and a manifest is not written without its source
mkdir -p "$work/manifest-empty" && cp "$work/manifest-clean/teq" "$work/manifest-empty/teq" &&
  sed 's/^source .*/source /' "$work/manifest-clean/manifest" > "$work/manifest-empty/manifest"
(cd "$mt" && bash -c '. tests/support/build-manifest.sh && of_sources "$1" ""' _ "$work/manifest-empty/manifest") > /dev/null &&
  echo "of_sources takes a build for an empty key" >> "$work/manifest.log"
(cd "$mt" && bash -c '. tests/support/build-manifest.sh && received "$1" "$2" "" "$3"' _ "$work/manifest-empty" "$mrev" "$(sha256sum "$work/manifest-empty/teq" | cut -d' ' -f1)") > /dev/null &&
  echo "received takes a binary for an empty key" >> "$work/manifest.log"
(cd "$mt" && PATH=$mt/bin:$PATH bash -c '. tests/support/build-manifest.sh && python3() { return 127; } && manifest . "$1"' _ "$mrev") > "$work/manifest-unread" 2> /dev/null &&
  echo "a manifest written with its inputs unread: $(grep "^source" "$work/manifest-unread")" >> "$work/manifest.log"
check "build manifests: the source is the tree's as built, so the head's revision built with a source file edited is refused" "$work/manifest.log" \
  eval '[ ! -s "$work/manifest.log" ]'
fi
if piece_has driver-unheld; then
piece_ran driver-unheld
need_driver
gate "$work/driver-2.log" "$(printf 'm1 free\nm2 free')" --only fold,lila-run
code=$?
log=$work/driver-2.log
check "driver: a project line without a machine holding its checkout fails as not run" "$log" eval '[ $code = 1 ] &&
  row lila-run - "$log" | grep -q "FAIL .*not run: no free machine holds lila" && row fold "m[12]" "$log" | grep -q " ok "'
fi
if piece_has driver-record; then
piece_ran driver-record
need_driver
gate "$work/driver-3.log" "$(printf 'm1 free\nm2 free')" --only parser,fold --record
code=$?
log=$work/driver-3.log
check "driver: a passing run records its suites' times" "$log" eval '[ $code = 0 ] && grep -q "^gate: the times recorded" "$log" &&
  grep -q -x "parser $(row parser "m[12]" "$log" | awk "{print \$3}")" "$landing/tests/gate-times.txt" &&
  grep -q -x "fold $(row fold "m[12]" "$log" | awk "{print \$3}")" "$landing/tests/gate-times.txt" &&
  [ "$(echo "$times_before" | grep -v -E "^(parser|fold) ")" = "$(grep -v -E "^(parser|fold) " "$landing/tests/gate-times.txt")" ]'
git -C "$landing" checkout -q tests/gate-times.txt
# The same from a driver run out of a copy of the tree (a branch's driver, whose own tree is not the landing's and is
# removed after the run): the times go into the landing worktree's file, which the gate names, and the driver's own
# file is as it was.
rm -rf "${work:?}/driver-copy"
cp -r "$landing" "$work/driver-copy"
driver=$work/driver-copy gate "$work/driver-3c.log" "$(printf 'm1 free\nm2 free')" --only parser,fold --record
code=$?
log=$work/driver-3c.log
check "driver: --record by a driver out of the landing's tree writes the landing worktree's times and names the file" "$log" eval '[ $code = 0 ] &&
  grep -q -x "gate: the times recorded in $landing/tests/gate-times.txt" "$log" &&
  grep -q -x "parser $(row parser "m[12]" "$log" | awk "{print \$3}")" "$landing/tests/gate-times.txt" &&
  cmp -s "$work/driver-copy/tests/gate-times.txt" <(git -C "$landing" show HEAD:tests/gate-times.txt)'
git -C "$landing" checkout -q tests/gate-times.txt
fi
if piece_has driver-wait; then
piece_ran driver-wait
need_driver
# The deal: the suites longest first, each to the shard with the least so far, the shards past the builder's starting
# from tests/gate-times.txt's head-wait. With parser 100, fold 60 and planted 50 over two machines and a head-wait of
# 60, the builder (m1) takes parser and then planted (100 against fold's 60 and the wait), m2 fold; from 0 for both,
# planted would go to m2.
base=$(git -C "$landing" rev-parse HEAD)
printf '%s\n' "parser 100" "fold 60" "planted 50" "head-wait 60" >> "$landing/tests/gate-times.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "a head-wait"
gate "$work/driver-wait.log" "$(printf 'm1 free\nm2 free')" --only parser,fold,planted
code=$?
log=$work/driver-wait.log
git -C "$landing" reset -q --hard "$base"
check "driver: the shards past the builder's start the deal from head-wait, the builder taking the longest and the next" "$log" eval '[ $code = 0 ] &&
  row parser m1 "$log" | grep -q " ok " && row planted m1 "$log" | grep -q " ok " && row fold m2 "$log" | grep -q " ok "'
fi
if piece_has driver-cpus; then
piece_ran driver-cpus
need_driver
# A line's seconds by its shard's kind of machine (its look's `cpus`, GATE_CPUS on a stand-in): parser 100 on eight
# CPUs and 20 on sixteen, fold and planted 60 and 50 on either, no head-wait, m1 of sixteen and m2 of eight. m1 takes
# parser (20 against m2's 100) and then planted (70 against 110), m2 fold; by the eights alone, planted would go to
# m2. --record writes m1's parser as the row of sixteen, m2's fold as the row of eight.
base=$(git -C "$landing" rev-parse HEAD)
printf '%s\n' "parser 100" "parser@16 20" "fold 60" "fold@16 60" "planted 50" "planted@16 50" "head-wait 0" >> "$landing/tests/gate-times.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "rows of two kinds"
GATE_ENV_m1="export GATE_CPUS=16" GATE_ENV_m2="export GATE_CPUS=8" gate "$work/driver-kinds.log" "$(printf 'm1 free\nm2 free')" --only parser,fold,planted --record
code=$?
log=$work/driver-kinds.log
check "driver: a line dealt by its seconds on its shard's kind of machine, and recorded as that kind's row" "$log" eval '[ $code = 0 ] &&
  row parser m1 "$log" | grep -q " ok " && row planted m1 "$log" | grep -q " ok " && row fold m2 "$log" | grep -q " ok " &&
  grep -q -x "parser@16 $(row parser m1 "$log" | awk "{print \$3}")" "$landing/tests/gate-times.txt" &&
  grep -q -x "fold $(row fold m2 "$log" | awk "{print \$3}")" "$landing/tests/gate-times.txt" && grep -q -x "parser 100" "$landing/tests/gate-times.txt"'
check "driver: the gate's last lines say the machines' sync, from their first claim to the synced line, beside its length" "$log" eval '
  tail -2 "$log" | head -1 | grep -q -x "gate: [0-9]*s from the machines. first claim to \"synced to 2 of 2 machines\"" &&
  tail -1 "$log" | grep -q "^gate: [0-9]*m[0-9]*s from its first command to its last"'
git -C "$landing" reset -q --hard "$base"
fi
if piece_has driver-steps; then
piece_ran driver-steps
need_driver
# A shard's own steps are lines the gate declares (tests/gate.sh's shard_steps). Every step tests/gate-shard.sh
# writes by name is one of them, and a shard script with another fails that reading. Through the driver: over
# stand-ins of bench/zig.sh and of idna's script, the shard that takes idna writes its zig step, whose row passes; a
# step the shard writes that the gate does not declare fails the gate on each machine.
shard_steps() { python3 - "$1" "$2" <<'PY'
import re, sys
declared = re.search(r'^shard_steps="([^"]*)"$', open(sys.argv[1]).read(), re.M).group(1).split()
written = sorted(set(re.findall(r"^\s*step ([a-z][a-z0-9-]*) ", open(sys.argv[2]).read(), re.M)))
unknown = [s for s in written if s not in declared]
print(f"shard steps: {' '.join(written)}; declared: {' '.join(declared)}" + (f"; not declared: {' '.join(unknown)}" if unknown else ""))
sys.exit(1 if unknown or not written else 0)
PY
}
shard_steps "$landing/tests/gate.sh" "$landing/tests/gate-shard.sh" > "$work/shard-steps.log" 2>&1
code=$?
base=$(git -C "$landing" rev-parse HEAD)
python3 - "$landing/tests/gate-shard.sh" <<'PY'
import sys
path = sys.argv[1]
s = open(path).read()
built = "step build $code $started $gate/build.log\n"
assert s.count(built) == 1
open(path, "w").write(s.replace(built, built + "step warmup 0 $started $gate/build.log\n"))
PY
shard_steps "$landing/tests/gate.sh" "$landing/tests/gate-shard.sh" >> "$work/shard-steps.log" 2>&1
code2=$?
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "a step the gate does not declare"
gate "$work/driver-step.log" "$(printf 'm1 free\nm2 free')" --only parser,fold
code3=$?
git -C "$landing" reset -q --hard "$base"
printf '%s\n' 'zig_fetch() {' '  zig=$PWD/target/cross/zig' '  mkdir -p target/cross && printf "#!/bin/sh\\necho 0.0.0-stand-in\\n" > "$zig" && chmod +x "$zig"' '}' > "$landing/bench/zig.sh"
printf '%s\n' '@main def idna(): Unit = println("idna: 1 passed, 0 failed (a stand-in)")' > "$landing/tests/idna.scala"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "stand-ins of zig's fetch and idna"
gate "$work/driver-zig.log" "$(printf 'm1 free\nm2 free')" --only parser,idna
code4=$?
git -C "$landing" reset -q --hard "$base"
log=$work/driver-zig.log
check "driver: a shard's zig step is a line the gate declares, a step it does not declare fails the gate" "$log" eval '[ $code = 0 ] && [ $code2 = 1 ] &&
  grep -q -x "shard steps: build zig; declared: build zig" "$work/shard-steps.log" && grep -q "; not declared: warmup$" "$work/shard-steps.log" &&
  [ $code3 = 1 ] && [ "$(grep -c -E "^warmup +m[12] .* FAIL +not a line of the gate.s" "$work/driver-step.log")" = 2 ] &&
  [ $code4 = 0 ] && [ "$(row zig "m[12]" "$log" | grep -c " ok .*zig 0.0.0-stand-in at ")" = 1 ] && row idna "m[12]" "$log" | grep -q " ok .*idna: 1 passed" &&
  ! grep -q "not a line of the gate.s" "$log"'
fi
if piece_has driver-checks; then
piece_ran driver-checks
need_driver
# The assertion-enabled build a shard starts beside its other suites when its list holds jvm-assertions
# (tests/gate-shard.sh, by the script's own --build): over a stand-in of the suite's row that says what it was handed,
# the row passes with TEQ_CHECKS the shard's target/gate-checks/<the script's CHECKS_PROFILE>/teq, an assertions
# binary, with the build's cargo log and seconds: cold (the stand-in cargo compiles a dependency where the directory
# holds no binary of a profile named *checks) on a fresh mirror, warm (teq alone) on one whose tree holds the binary;
# a build that fails fails the row with its own line, the suite not run. And the directory is kept between gates as
# target/gate-test is: a machine's mirror takes the tree's files by tests/gate-agent/sync.sh, which names git's files
# alone (target/ is ignored) and deletes nothing. The row dealt by planted times to the shard that is not the
# builder's passes the same; a shard whose environment sets the row's selector, JVM_ASSERTIONS_CASES, fails the row.
# Each gate holds the row and at most fold (a second of work), so that the five stay well within gate()'s bound on a
# loaded host.
checks_profile=$(sed -n 's/^CHECKS_PROFILE=//p' tests/jvm-assertions.sh)
base=$(git -C "$landing" rev-parse HEAD)
git -C "$landing" mv tests/jvm-assertions.sh tests/jvm-assertions-real.sh
printf '%s\n' '#!/bin/bash' '[ "$1" != --build ] || exec bash "$(dirname "$0")/jvm-assertions-real.sh" "$@"' \
  'echo "handed ${TEQ_CHECKS#$PWD/} ($("$TEQ_CHECKS" --version)), $(grep -c "^ *Compiling " "$TEQ_CHECKS_BUILD_LOG") crates, built $(grep -o "in [0-9]* s$" "$TEQ_CHECKS_BUILD_LOG") (a stand-in)"' > "$landing/tests/jvm-assertions.sh"
chmod +x "$landing/tests/jvm-assertions.sh"
git -C "$landing" add tests/jvm-assertions.sh
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "a stand-in of jvm-assertions"
gate "$work/driver-checks.log" "m1 free" --only jvm-assertions
code=$?
mkdir -p "$landing/target/gate-checks/$checks_profile"
echo kept > "$landing/target/gate-checks/$checks_profile/teq"
git -C "$landing" add -f target/gate-checks/$checks_profile/teq
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "a kept assertion-enabled binary"
gate "$work/driver-checks-warm.log" "m1 free" --only jvm-assertions
code3=$?
# the row dealt to a shard that is not the builder's (planted times: fold the longer, the builder's), and a shard
# whose environment sets the row's selector
printf '%s\n' "fold 1000" "jvm-assertions 10" "head-wait 40" > "$landing/tests/gate-times.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "the row's deal planted"
gate "$work/driver-checks-dealt.log" "$(printf 'm1 free\nm2 free')" --only fold,jvm-assertions
code4=$?
GATE_ENV_m1="export JVM_ASSERTIONS_CASES=one" gate "$work/driver-checks-selected.log" "m1 free" --only jvm-assertions
code5=$?
: > "$landing/checks-fail"
git -C "$landing" add checks-fail
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "a failing assertion-enabled build"
gate "$work/driver-checks-fail.log" "m1 free" --only jvm-assertions
code2=$?
git -C "$landing" reset -q --hard "$base"
check "driver: a shard whose list holds jvm-assertions builds the assertion-enabled binary beside its suites and hands it to the suite, a failed build failing the row unrun" "$work/driver-checks.log" eval '[ $code = 0 ] &&
  row jvm-assertions "m[12]" "$work/driver-checks.log" | grep -q " ok .*handed target/gate-checks/$checks_profile/teq (teq 0.1.8 [0-9a-f]* assertions), 2 crates, built in [0-9][0-9]* s (a stand-in)" &&
  [ $code3 = 0 ] && row jvm-assertions "m[12]" "$work/driver-checks-warm.log" | grep -q " ok .*handed target/gate-checks/$checks_profile/teq (teq 0.1.8 [0-9a-f]* assertions), 1 crates, built in [0-9][0-9]* s (a stand-in)" &&
  [ $code4 = 0 ] && row jvm-assertions m2 "$work/driver-checks-dealt.log" | grep -q " ok .*handed target/gate-checks/$checks_profile/teq (teq 0.1.8 [0-9a-f]* assertions), 1 crates, built in [0-9][0-9]* s (a stand-in)" &&
  row fold m1 "$work/driver-checks-dealt.log" | grep -q " ok " && row build m2 "$work/driver-checks-dealt.log" | grep -q " ok .*the head.s binary from m1" &&
  [ $code5 = 1 ] && row jvm-assertions m1 "$work/driver-checks-selected.log" | grep -q " FAIL .*FAIL jvm-assertions: JVM_ASSERTIONS_CASES is set in the shard.s environment" &&
  [ $code2 = 1 ] && row jvm-assertions "m[12]" "$work/driver-checks-fail.log" | grep -q " FAIL .*FAIL jvm-assertions: the assertion-enabled build failed" &&
  ! grep -q "handed target/gate-checks" "$work/driver-checks-fail.log" &&
  (cd "$landing" && git check-ignore -q target/gate-checks/$checks_profile/teq) && ! grep -q -- "--delete" tests/gate-agent/sync.sh'
fi
if piece_has driver-kind; then
piece_ran driver-kind
need_driver
# A named kind (a machine whose look names it, GATE_KIND in its own login environment: another host's): m1 of the
# kind guest, m2 of eight CPUs, in one run that two cells read. m1 is never the builder while m2 took the tree, so m2
# builds from 0 and m1 starts at head-wait@guest, both 0 over the tree's own. parser 100 on eight and its row of 20 on
# guest; fold 60 and planted 50 with no guest row, the kind's speed 200 (so 30 and 25 there): m1 takes parser (20
# against 100), then fold (50 against 60); m2 takes planted (50 against 75). Each defect turns the deal by itself:
# parser charged the speed's 50 instead of its row sends fold to m2 (80 against 60), and so does fold charged 120 or
# its row of eight (140 or 80 against 60); a guest builder deals alike and is the head's line; --record writes m1's
# parser as the kind's row: m1's start read a CPU pressure over 40 (planted, GATE_PRESSURE, the file it names said on
# its start line), so the larger of the run and nine tenths of the row it replaces, 18, the gate saying so. Again from
# the same rows: a start under 40 records the run itself, and an unread one keeps the floor and says so.
base=$(git -C "$landing" rev-parse HEAD)
# the cell's rows alone for its lines: the tree's own rows of them, of either kind, go first
sed -i -E '/^(parser|fold|planted|head-wait|speed)(@guest)? /d' "$landing/tests/gate-times.txt"
printf '%s\n' "parser 100" "parser@guest 20" "fold 60" "planted 50" "head-wait 0" "head-wait@guest 0" "speed@guest 200" >> "$landing/tests/gate-times.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "rows of a named kind"
rows=$(git -C "$landing" rev-parse HEAD)
over="/sys/fs/cgroup/cpu.pressure some avg10=50.00 avg60=55.00 avg300=50.00 total=1"
GATE_ENV_m1="export GATE_KIND=guest GATE_PRESSURE='$over'" gate "$work/driver-named.log" "$(printf 'm1 free\nm2 free')" --only parser,fold,planted --record
code=$?
log=$work/driver-named.log
check "driver: a machine naming a kind is dealt by that kind's rows and never builds the head while another can, its line recorded as the kind's row" "$log" eval '[ $code = 0 ] &&
  row parser m1 "$log" | grep -q " ok " && row fold m1 "$log" | grep -q " ok " &&
  grep -q "m2: the head" "$log" && ! grep -q "m1: the head" "$log" && r=$(row parser m1 "$log" | awk "{print \$3}") &&
  grep -q -x "parser@guest $((r > 18 ? r : 18))" "$landing/tests/gate-times.txt" && grep -q -x "parser 100" "$landing/tests/gate-times.txt" &&
  grep -q "m1 (guest, 8 CPUs): cpu pressure some avg10=50.00 avg60=55.00 avg300=50.00 total=1 (/sys/fs/cgroup/cpu.pressure); " "$log" &&
  grep -q -x "gate: parser@guest kept at $((r > 18 ? r : 18)), its floor of nine tenths of 20 against its run of $r: m1.s start pressure 55, over 40" "$log"'
check "driver: a named kind without a line's row is charged its row of eight over the kind's speed, never 120" "$log" eval '[ $code = 0 ] &&
  row fold m1 "$log" | grep -q " ok " && row planted m2 "$log" | grep -q " ok "'
git -C "$landing" reset -q --hard "$rows"
GATE_ENV_m1="export GATE_KIND=guest GATE_PRESSURE='/sys/fs/cgroup/cpu.pressure some avg10=8.00 avg60=10.00 avg300=9.00 total=1'" gate "$work/driver-under.log" "$(printf 'm1 free\nm2 free')" --only parser --record
code=$?
log=$work/driver-under.log
check "driver: a named kind's machine whose start read a CPU pressure under 40 records its run, no floor kept" "$log" eval '[ $code = 0 ] &&
  r=$(row parser m1 "$log" | awk "{print \$3}") && [ -n "$r" ] && grep -q -x "parser@guest $r" "$landing/tests/gate-times.txt" && ! grep -q "kept at" "$log"'
git -C "$landing" reset -q --hard "$rows"
GATE_ENV_m1="export GATE_KIND=guest GATE_PRESSURE=" gate "$work/driver-unread.log" "$(printf 'm1 free\nm2 free')" --only parser --record
code=$?
log=$work/driver-unread.log
check "driver: a named kind's machine whose start pressure cannot be read keeps the floor, its start line and the record saying so" "$log" eval '[ $code = 0 ] &&
  r=$(row parser m1 "$log" | awk "{print \$3}") && grep -q -x "parser@guest $((r > 18 ? r : 18))" "$landing/tests/gate-times.txt" &&
  grep -q "m1 (guest, 8 CPUs): cpu pressure unread (no pressure file gave a line); " "$log" &&
  grep -q -x "gate: parser@guest kept at $((r > 18 ? r : 18)), its floor of nine tenths of 20 against its run of $r: m1.s start pressure unread" "$log"'
git -C "$landing" reset -q --hard "$base"
# A run over named programs alone (tests/support/cases.sh's TEQ_CASES, TEQ_ERRORS) is never a gate's line: a dealt
# line on a machine whose environment sets one reads red with the filter named, and so does a local line under a
# gate whose own environment sets one.
GATE_ENV_m1="export TEQ_CASES=x" gate "$work/driver-filter.log" "$(printf 'm1 free')" --only fold
code=$?
log=$work/driver-filter.log
check "driver: a dealt line on a machine whose environment sets TEQ_CASES reads red, the filter named" "$log" eval '[ $code != 0 ] &&
  row fold m1 "$log" | grep -q " FAIL .*a filter of the programs is set in this machine.s environment (TEQ_CASES=x )"'
TEQ_ERRORS=y gate "$work/driver-filter-local.log" "$(printf 'm1 free')" --only tree-paths
code=$?
log=$work/driver-filter-local.log
check "driver: a local line under a gate whose environment sets TEQ_ERRORS reads red, the filter named, nothing built for it" "$log" eval '[ $code != 0 ] &&
  row tree-paths local "$log" | grep -q "a filter of the programs is set in the gate.s environment (TEQ_ERRORS=y)" && ! row build local "$log"'
# The application's lines when the head's frontend build is refused exactly as APP_EXPECTED_REFUSALS lists: app-export
# REFUSED, app-export-accept and app-cypress NOT-RUN (the end-to-end script never started), the gate not red, its last
# lines saying not all passed; the stand-in teq of tests/gate-agent/app as master's binary and as the head's, in the
# landing's target/release, naming the landing's head, so that the reference machine's half builds nothing (its
# `build` row absent; the stand-in cargo first on the PATH all the same). Its control, the head refused with one
# refusal more: app-export FAIL, the gate red, and app-cypress run.
ga=$work/gate-app
mkdir -p "$ga" "$landing/target/release" && cp -R tests/gate-agent/app "$ga/app" && cp tests/gate-agent/app/teq "$ga/master-teq" &&
  cp tests/gate-agent/app/teq "$landing/target/release/teq"
landing_rev=$(git -C "$landing" rev-parse --short HEAD)
python3 bench/app/refusals.py write tests/gate-agent/app/refused.jsonl "ends with the plant's typed bodies" > "$ga/list.txt"
python3 - tests/gate-agent/app/refused.jsonl "$ga/more.jsonl" <<'PY'
import json, sys
recs = [json.loads(l) for l in open(sys.argv[1])]
errors = [r for r in recs if r["severity"] == "error"]
errors.append({"severity": "error", "file": "lib-d_sjs1_3-1.0.jar!d/D.scala", "line": 1, "col": 1,
               "message": "too many type arguments (in the body of d.D.loop)", "shown": ""})
out = [json.dumps(r) for r in errors] + [json.dumps(dict(recs[-1], errors=len(errors)))]
open(sys.argv[2], "w").write("\n".join(out) + "\n")
PY
printf '#!/bin/sh\ntouch "%s/cypress-ran"\n' "$ga" > "$ga/cypress.sh" && chmod +x "$ga/cypress.sh"
PATH=$agent/bin:$PATH STAND_REVISION=$landing_rev STAND_REFUSAL=$PWD/tests/gate-agent/app/refused.jsonl expected_refusals=$ga/list.txt app_cypress=$ga/cypress.sh \
  gate "$work/driver-app.log" "m1 free" --only app-export,app-export-accept,app-cypress --app "$ga/app/build.json" --master "$ga/master-teq"
code=$?
log=$work/driver-app.log
check "driver: a frontend build refused exactly as listed is app-export REFUSED, the two lines needing its build NOT-RUN, the gate not red, not all passed said" "$log" eval '[ $code = 0 ] && ! row build local "$log" &&
  row app-export local "$log" | grep -q " REFUSED .*REFUSED AS LISTED: 3 members, 4 errors" &&
  row app-export-accept local "$log" | grep -q " NOT-RUN no export build: the frontend.s build is refused, as app-export says" &&
  row app-cypress local "$log" | grep -q " NOT-RUN no export build" && [ ! -e "$ga/cypress-ran" ] &&
  grep -q "^gate: NOT ALL PASSED: REFUSED AS LISTED: app-export; NOT RUN: app-export-accept app-cypress; the gate is not red for them, and none of them passed$" "$log"'
PATH=$agent/bin:$PATH STAND_REVISION=$landing_rev STAND_REFUSAL=$ga/more.jsonl expected_refusals=$ga/list.txt app_cypress=$ga/cypress.sh \
  gate "$work/driver-app-more.log" "m1 free" --only app-export,app-export-accept,app-cypress --app "$ga/app/build.json" --master "$ga/master-teq"
code=$?
log=$work/driver-app-more.log
# the table cuts a result to 150 characters: the refusal named is read whole from the line's own log
gate_logs=$landing/$(sed -n 's/^gate: .*; logs in \(out\/gate\/[^ ;]*\)$/\1/p' "$log" | head -1)
check "driver: a frontend build refused with one refusal more than listed is app-export FAIL, the gate red, app-cypress run" "$log" eval '[ $code = 1 ] && ! row build local "$log" &&
  row app-export local "$log" | grep -q " FAIL  export-identity: the build failed, not as " &&
  tail -1 "$gate_logs/app-export.log" | grep -q "not listed: lib-d_sjs1_3-1.0.jar!d/D.scala:1:1: too many type arguments (in the body of d.D.loop)$" &&
  [ -e "$ga/cypress-ran" ] && ! grep -q "^gate: NOT ALL PASSED" "$log"'
# A line that exits 4 without export-identity.sh's own words reads FAIL, never REFUSED: a driver copy whose
# export-identity.sh exits 4 saying something else.
rm -rf "${work:?}/driver-four"
cp -r "$landing" "$work/driver-four" && printf '#!/usr/bin/env bash\necho "export-identity: four without the words"\nexit 4\n' > "$work/driver-four/bench/app/export-identity.sh"
rm -f "$ga/cypress-ran"
driver=$work/driver-four PATH=$agent/bin:$PATH STAND_REVISION=$landing_rev expected_refusals=$ga/list.txt app_cypress=$ga/cypress.sh \
  gate "$work/driver-app-four.log" "m1 free" --only app-export,app-export-accept,app-cypress --app "$ga/app/build.json" --master "$ga/master-teq"
code=$?
log=$work/driver-app-four.log
check "driver: a line exiting 4 without the words of a listed refusal is FAIL, the gate red, nothing NOT-RUN" "$log" eval '[ $code = 1 ] &&
  row app-export local "$log" | grep -q " FAIL  export-identity: four without the words" && ! grep -q " NOT-RUN " "$log" && ! grep -q "^gate: NOT ALL PASSED" "$log"'
rm -f "$landing/target/release/teq"
fi
if piece_has driver-off; then
piece_ran driver-off
need_driver
base=$(git -C "$landing" rev-parse HEAD)
# A line kept off a machine: fold marked -1 for the kind guest (its row there to be measured first) runs on m2 though
# m1 would end it first, the gate saying, a line a machine, what it kept off and why. Then two machines of the kind
# guest: fold, marked -1 there, can run on neither and fails the gate as not run, saying why; planted runs.
printf '%s\n' "parser 100" "fold 60" "planted 50" "head-wait 0" "head-wait@guest 0" "speed@guest 400" "fold@guest -1" >> "$landing/tests/gate-times.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "a line kept off a kind"
GATE_ENV_m1="export GATE_KIND=guest" gate "$work/driver-off.log" "$(printf 'm1 free\nm2 free')" --only parser,fold,planted
code=$?
log=$work/driver-off.log
check "driver: a line kept off a machine for its kind's mark runs on another, the gate saying which and why" "$log" eval '[ $code = 0 ] &&
  row fold m2 "$log" | grep -q " ok " && ! grep -q -E "^fold +m1 " "$log" &&
  grep -q "^gate: m1 (guest): kept off fold: marked -1 for the kind guest, its row there to be measured first$" "$log"'
GATE_ENV_m1="export GATE_KIND=guest" GATE_ENV_m2="export GATE_KIND=guest" gate "$work/driver-none.log" "$(printf 'm1 free\nm2 free')" --only fold,planted
code=$?
log=$work/driver-none.log
check "driver: a line no machine of the pool can run fails the gate as not run, saying why, and the others run" "$log" eval '[ $code != 0 ] &&
  grep -q "^fold .*not run: no machine of the pool can run it; m[12] (guest): marked -1 for the kind guest, its row there to be measured first; m[12] (guest): marked -1" "$log" &&
  grep -E "^planted +m[12] " "$log" | grep -q " ok "'
git -C "$landing" reset -q --hard "$base"
fi
if piece_has driver-guest-compare; then
piece_ran driver-guest-compare
need_driver
# The comparison never measures on a machine of a named kind: m1, the first free, is of the kind guest; the comparison
# claims it, finds its kind, releases it and measures elsewhere, the gate saying so.
GATE_ENV_m1="export GATE_KIND=guest" gate "$work/driver-guest-compare.log" "$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nm5 free')" --only parser,fold,budget,runtime,sentinel --master-rev HEAD
code=$?
log=$work/driver-guest-compare.log
check "driver: a machine of a named kind is no comparison machine: claimed, found, released, the timing lines measured elsewhere" "$log" eval '[ $code = 0 ] &&
  [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok ")" = 3 ] && ! grep -q -E "^(budget|runtime|sentinel) +m1 " "$log" &&
  grep -q -E "^compare +m1 .*not a comparison machine: its kind is named" "$log"'
# A named kind's machines are another host's: the comparison measures once the pool's shards have ended, theirs going
# on, and the deal charges them from the comparison's seconds before the pool's (its lines' rows over the machines it
# holds: 150 for budget, runtime and sentinel planted at 150, 60 and 90 on three). m1, a guest whose planted rows put
# parser there (its head-wait 160 less 150, then parser 1, against the pool's 30), still runs it when the pool's
# shard, fold's, has ended and the comparison measures. Every row the deal reads here is planted.
base=$(git -C "$landing" rev-parse HEAD)
plant_row() { grep -q "^$1 " "$landing/tests/gate-times.txt" && sed -i "s|^$1 .*|$1 $2|" "$landing/tests/gate-times.txt" || echo "$1 $2" >> "$landing/tests/gate-times.txt"; }
for r in "budget 150" "runtime 60" "sentinel 90" "head-wait 40" "head-wait@guest 160" "parser 30" "parser@guest 1" "fold 1" "fold@guest 2"; do plant_row $r; done
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "the deal's rows planted"
GATE_ENV_m1="export GATE_KIND=guest" gate "$work/driver-pool-measure.log" "$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nm5 free')" --only parser,fold,budget,runtime,sentinel --master-rev HEAD
code=$?
log=$work/driver-pool-measure.log
check "driver: the comparison measures once the pool's shards have ended, a guest's going on, charged from the comparison's seconds" "$log" eval '[ $code = 0 ] &&
  grep -q -x "gate: the named kinds. shards charged from 150s before the pool.s: the comparison.s lines by their rows, measured once the pool.s shards have ended" "$log" &&
  row parser m1 "$log" | grep -q " ok " && row fold "m[2-5]" "$log" | grep -q " ok " &&
  [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok ")" = 3 ] &&
  p=$(grep -n "the pool.s shards done after [0-9]*s: the comparison measures, the named kinds. shards going on" "$log" | head -1 | cut -d: -f1) &&
  c=$(grep -n "comparison: measure: " "$log" | head -1 | cut -d: -f1) && d=$(grep -n "m1: shard done after" "$log" | head -1 | cut -d: -f1) &&
  [ -n "$p" ] && [ -n "$c" ] && [ -n "$d" ] && [ "$p" -lt "$c" ] && [ "$c" -lt "$d" ]'
git -C "$landing" reset -q --hard "$base"
fi
if piece_has driver-holders; then
piece_ran driver-holders
need_driver
# The projects' chains dealt over the machines holding them: two holding complementary projects each run their own,
# neither taken by the shards; a project whose holder is busy and one no machine holds each fail as not run, saying
# which; a holder busy at the first ask and free at a later one is left to its project; the eighteen project lines run
# in every gate unnamed; --without leaves a line out, and a name it does not know is refused.
gate "$work/driver-p1.log" "$(printf 'm1 free\nm2 free\nh1 free holds=lila,airstream,laminar\nh2 free holds=tyrian,indigo')" --only fold,lila-export,tyrian-export
code=$?
log=$work/driver-p1.log
check "driver: complementary holders each run their projects' chains, the shards on the others" "$log" eval '[ $code = 1 ] &&
  row lila-export h1 "$log" | grep -q "FAIL .*needs GATE_LILA_CHECKOUT" && row tyrian-export h2 "$log" | grep -q "FAIL .*needs GATE_TYRIAN_CHECKOUT" &&
  row fold "m[12]" "$log" | grep -q " ok " && ! grep -q -E "^claim +h[12] " "$log" && grep -q "projects: h1 lila; h2 tyrian: by the recorded times" "$log"'
gate "$work/driver-p2.log" "$(printf 'm1 free\nh1 busy holds=lila\nh2 free holds=tyrian')" --only fold,lila-export,tyrian-export,indigo-export
code=$?
log=$work/driver-p2.log
check "driver: a project whose holder is busy, and one no machine holds, fail as not run, each saying which" "$log" eval '[ $code = 1 ] &&
  row lila-export - "$log" | grep -q "FAIL .*not run: no free machine holds lila: the machines holding it were busy (h1(busy))" &&
  row indigo-export - "$log" | grep -q "FAIL .*not run: no free machine holds indigo: no machine of the pool holds it" &&
  row tyrian-export h2 "$log" | grep -q "FAIL .*needs GATE_TYRIAN_CHECKOUT" && row fold m1 "$log" | grep -q " ok "'
fi
if piece_has driver-held-later; then
piece_ran driver-held-later
need_driver
# A holder busy at the projects' first ask and free at a later one stays theirs: the shards, which find no free machine
# at their first ask and ask again once both are free, take the other. The pool turns free 3 s after gate() has
# written it busy, never before: gate() first removes the earlier cells' mirrors, here planted slow (4 s), which a
# flip timed from the cell's start would lose to.
rm -f "$agent/pool"
( for i in $(seq 1 300); do grep -q -x "h1 busy holds=lila" "$agent/pool" 2> /dev/null && break; sleep 0.2; done
  sleep 3; printf '%s\n' "m1 free" "h1 free holds=lila" > "$agent/pool" ) &
flip=$!
rm() { sleep 4; command rm "$@"; }
gate "$work/driver-p8.log" "$(printf 'm1 busy\nh1 busy holds=lila')" --only parser,fold,lila-export
code=$?
unset -f rm
wait $flip
log=$work/driver-p8.log
check "driver: a holder busy at the first ask and free at a later one is left to its project, the shards taking the other" "$log" eval '[ $code = 1 ] &&
  row lila-export h1 "$log" | grep -q "FAIL .*needs GATE_LILA_CHECKOUT" && row parser m1 "$log" | grep -q " ok " && row fold m1 "$log" | grep -q " ok " &&
  ! grep -q -E "^claim +h1 " "$log"'
fi
if piece_has driver-unnamed; then
piece_ran driver-unnamed
need_driver
# The project lines run in every gate unnamed: every other line left out (--without, the names read from the gate's
# own lists), the eighteen run on the machine holding the five projects; --without one of them leaves it out.
others=$(python3 - "$landing/tests/gate.sh" <<'PY'
import re, sys
g = open(sys.argv[1]).read()
names = re.findall(r'^\s*"(\S+) ', re.search(r"^machine=\(\n(.*?)^\)", g, re.M | re.S).group(1), re.M)
for var in ("compare", "local_lines"):
    names += re.search(rf'^{var}="([^"]*)"', g, re.M).group(1).split()
print(",".join(names))
PY
)
gate "$work/driver-p9.log" "h1 free holds=lila,airstream,laminar,tyrian,indigo" --without "$others"
code=$?
gate "$work/driver-p10.log" "h1 free holds=lila,airstream,laminar,tyrian,indigo" --without "$others,lila-run"
code2=$?
log=$work/driver-p9.log
declared=$(sed -n 's/^project_lines="\(.*\)"$/\1/p' "$landing/tests/gate.sh" | tr ' ' '\n' | sort | tr '\n' ' ')
check "driver: the eighteen project lines run in every gate unnamed, --without leaving one out" "$log" eval '[ $code = 1 ] && [ $code2 = 1 ] &&
  [ "$(grep -E "^[0-9:]+ h1: " "$log" | sed "s/^[0-9:]* h1: //" | tr " " "\n" | sort | tr "\n" " ")" = "$declared" ] && [ "$(echo $declared | wc -w)" = 18 ] &&
  [ "$(grep -c -E "^(lila|airstream|laminar|tyrian|indigo)-(export|compile|test|run) +h1 .* FAIL .*needs GATE_[A-Z]*_CHECKOUT" "$log")" = 18 ] &&
  ! grep -q -E "^(airstream|laminar)-run " "$log" && ! grep -q "not a line of the gate.s" "$log" &&
  [ "$(grep -c -E "^(lila|airstream|laminar|tyrian|indigo)-(export|compile|test|run) +h1 " "$work/driver-p10.log")" = 17 ] && ! grep -q "^lila-run " "$work/driver-p10.log"'
fi
if piece_has driver-without; then
piece_ran driver-without
need_driver
gate "$work/driver-p3.log" "$(printf 'm1 free\nm2 free')" --only parser,fold --without fold
code=$?
log=$work/driver-p3.log
gate "$work/driver-p3b.log" "$(printf 'm1 free')" --only fold --without nosuch
code2=$?
check "driver: --without leaves a line out after --only, and refuses a name it does not know" "$log" eval '[ $code = 0 ] && [ $code2 = 2 ] &&
  row parser "m[12]" "$log" | grep -q " ok " && ! grep -q "^fold " "$log" && grep -q "^gate: no line named nosuch" "$work/driver-p3b.log"'
fi
if piece_has driver-two-holders; then
piece_ran driver-two-holders
need_driver
# One holder or two, by the recorded times: chains that end after the shards on one machine are dealt over two,
# chains that end within them stay on one, the other left to the shards.
base=$(git -C "$landing" rev-parse HEAD)
printf '%s\n' "lila-export 900" "tyrian-export 900" >> "$landing/tests/gate-times.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "chains past the shards on one machine"
gate "$work/driver-p4.log" "$(printf 'm1 free\nh1 free holds=lila,tyrian\nh2 free holds=lila,tyrian')" --only fold,lila-export,tyrian-export
code=$?
log=$work/driver-p4.log
git -C "$landing" reset -q --hard "$base"
printf '%s\n' "lila-export 1" "tyrian-export 1" "fold 600" >> "$landing/tests/gate-times.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "chains within the shards on one machine"
gate "$work/driver-p5.log" "$(printf 'm1 free\nh1 free holds=lila,tyrian\nh2 free holds=lila,tyrian')" --only fold,lila-export,tyrian-export
code2=$?
git -C "$landing" reset -q --hard "$base"
check "driver: the projects over two holders when one would end them after the shards, over one when it would not" "$log" eval '[ $code = 1 ] && [ $code2 = 1 ] &&
  [ "$(grep -E "^(lila|tyrian)-export " "$log" | awk "{print \$2}" | sort -u | tr "\n" " ")" = "h1 h2 " ] &&
  [ "$(grep -E "^(lila|tyrian)-export " "$work/driver-p5.log" | awk "{print \$2}" | sort -u | tr "\n" " ")" = "h1 " ]'
fi
if piece_has driver-record-step; then
piece_ran driver-record-step
need_driver
need_records
# --record: on a holder whose login environment names a TEQ_PLUGIN_VERSION, the lines run without it (their exports take
# the head's sbt-teq); a chain whose compile passes within its record steps it, and the gate installs the step in the worktree
# once every line passed (bench/reference/ratchet.scala install); a run whose compile shows an error the record lacks
# fails and records nothing. lila's script is a stand-in in the landing whose compile holds a transcript of the
# landing's to the record through bench/reference/records.scala, as the verbs do.
base=$(git -C "$landing" rev-parse HEAD)
cat > "$landing/bench/lila/lila.scala" <<'SCALA'
//> using file ../../tools/script
//> using file ../reference/records.scala
// A stand-in of lila's script (tests/gate-scripts.sh): its compile holds bench/lila/stand-in.txt, its diagnostics'
// records stand-in.txt.diagnostics, to errors.txt.
import java.nio.file.{Files, Paths}
@main def lila(argv: String*): Unit = Script.run {
  val args = new Args(argv, "stand-in")
  val mode = Mode.of(args)
  args.teq("")
  val Vector(verb, checkout, out) = args.exactly(3)
  if verb == "compile" then
    val here = Paths.get("bench/lila")
    val text = Files.readString(here.resolve("stand-in.txt"))
    val roots = Roots.of(Paths.get(checkout), Paths.get(checkout), Paths.get(out))
    val records = Transcript.recorded(here.resolve("stand-in.txt.diagnostics"))
    Script.exit(if Lines.hold("lila", "compile", here, Shape.Compile, Vector("compile" -> Transcript.compile(text, records, roots)), roots(text), mode, "teq stand-in") then 0 else 1)
  println(s"lila: $verb, a stand-in, TEQ_PLUGIN_VERSION ${Option(System.getenv("TEQ_PLUGIN_VERSION")).getOrElse("unset")}")
}
SCALA
{ diag b; diag c; echo "lila/test: 2 errors"; echo "# exit 1"; } | sed "s|$rec/co/||" > "$landing/bench/lila/stand-in.txt"
python3 tests/support/teq_channels.py --records "$landing/bench/lila/stand-in.txt.diagnostics" < "$landing/bench/lila/stand-in.txt" > /dev/null 2>&1
(cd "$landing" && rm -f bench/lila/errors.txt bench/lila/errors.evidence.gz && timeout 120 "$TEQ" interp bench/lila/lila.scala -- compile "$work" "$work/lila-out" --baseline) > "$work/stand-in-baseline.log" 2>&1
{ diag b; echo "lila/test: 1 error"; echo "# exit 1"; } > "$landing/bench/lila/stand-in.txt"
python3 tests/support/teq_channels.py --records "$landing/bench/lila/stand-in.txt.diagnostics" < "$landing/bench/lila/stand-in.txt" > /dev/null 2>&1
git -C "$landing" add -A && git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "a stand-in of lila's script, its baseline of two errors and a run of one"
GATE_ENV_h1="export GATE_LILA_CHECKOUT=$work TEQ_PLUGIN_VERSION=1.0.0-gate-SNAPSHOT" gate "$work/driver-p6.log" "$(printf 'm1 free\nh1 free holds=lila')" --only fold,lila-export,lila-compile --record
code=$?
log=$work/driver-p6.log
recorded_errors=$(grep -c "^error " "$landing/bench/lila/errors.txt")
recorded_kind=$(sed -n "s/^kind //p" "$landing/bench/lila/errors.txt")
git -C "$landing" checkout -q bench/lila tests/gate-times.txt
{ diag b; diag a3; echo "lila/test: 2 errors"; echo "# exit 1"; } | sed "s|$rec/co/||" > "$landing/bench/lila/stand-in.txt"
python3 tests/support/teq_channels.py --records "$landing/bench/lila/stand-in.txt.diagnostics" < "$landing/bench/lila/stand-in.txt" > /dev/null 2>&1
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "a run of a new error"
GATE_ENV_h1="export GATE_LILA_CHECKOUT=$work" gate "$work/driver-p7.log" "$(printf 'm1 free\nh1 free holds=lila')" --only fold,lila-export,lila-compile --record
code2=$?
errors_after=$(git -C "$landing" status --porcelain bench/lila)
git -C "$landing" reset -q --hard "$base"
check "driver: --record installs a passing chain's record step in the worktree, a failing run's records nothing" "$log" eval '[ $code = 0 ] && [ $code2 = 1 ] &&
  row lila-compile h1 "$log" | grep -q " ok .*lila: compile: the record stepped to 1 error in bench/lila/errors.txt" &&
  row lila-export h1 "$log" | grep -q " ok .*lila: export, a stand-in, TEQ_PLUGIN_VERSION unset" &&
  grep -q "^gate: recorded bench/lila/errors.txt: records: bench/lila/errors.txt: 1 error installed (record)" "$log" &&
  [ "$recorded_errors" = 1 ] && [ "$recorded_kind" = record ] &&
  row lila-compile h1 "$work/driver-p7.log" | grep -q " FAIL " && grep -q "^gate: no times recorded, and no records" "$work/driver-p7.log" && [ -z "$errors_after" ]'
fi
if piece_has driver-compare; then
piece_ran driver-compare
need_driver
# The comparison: three machines prepared beside the suites; with the recorded times the lines measure on one of
# them, after the shards' suites; with times that one machine would end past thirty minutes, on as many as fit.
# Its stall bound at 3 s: the jobs wait for the shards' suites, still and alive, far past it, and none is failed. Each
# machine's start (its CPUs' pressure and its free memory) is a line of the log.
compare_stall=3 gate "$work/driver-4.log" "$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nm5 free')" --only parser,fold,budget,runtime,sentinel --master-rev HEAD
code=$?
log=$work/driver-4.log
check "driver: the comparison prepared on three machines, measuring on one after the shards' suites, over the builder's binary" "$log" eval '[ $code = 0 ] &&
  [ "$(grep -c -E "^[0-9:]+ m[0-9] \((comparison|8 CPUs)\): cpu pressure (some avg10=|unread)" "$log")" -ge 5 ] &&
  [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok .*the stand-in of bench/pairs.py")" = 3 ] &&
  [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | awk "{print \$2}" | sort -u | wc -l)" = 1 ] &&
  [ "$(grep -c -E "^compare .* ok +head: copied from " "$log")" = 3 ] && grep -q -E "^compare .* ok +measure: the lines on 1 of 3 machines ready" "$log" &&
  [ "$(grep -c -E "^compare .* ok +quiet: measured after the suites on the other machines.*here: *$" "$log")" = 2 ] &&
  [ "$(grep -n "shard done after" "$log" | tail -1 | cut -d: -f1)" -lt "$(grep -n -E "^[0-9:]+ m[0-9] +quiet " "$log" | head -1 | cut -d: -f1)" ]'
# The same run's machines' half reads each running shard's status every GATE_POLL_SECONDS (2) however long it has
# run, the parser suite's half-minute among it: the widest spacing of one machine's reads, as the stand-in's run.sh
# stamps them, is 4 s at most. poll_spacing <log> <machines' directory>: every machine the run's table names a shard's
# has its stamps, each a number, in order, two at least; it prints "<the widest spacing> <the reads in all>", else the
# machine and what fails, and returns 1.
poll_spacing() {
  local m out widest=0 reads=0 machines
  machines=$(awk '$1 == "shard" && $2 ~ /^m[0-9]+$/ {print $2}' "$1" | sort -u)
  [ -n "$machines" ] || { echo "no shard in the run's table"; return 1; }
  for m in $machines; do
    [ -f "$2/$m/polls" ] || { echo "$m: no stamps"; return 1; }
    out=$(awk 'NF != 1 || $1 !~ /^[0-9]+$/ {print "line " NR " is no stamp"; bad = 1; exit 1}
      NR > 1 && $1 < p {print "line " NR " is before the one above it"; bad = 1; exit 1}
      NR > 1 && $1 - p > w {w = $1 - p} {p = $1}
      END {if (bad) exit 1; if (NR < 2) {print NR " reads, two at least"; exit 1}; print w + 0, NR}' "$2/$m/polls") ||
      { echo "$m: $out"; return 1; }
    [ "${out% *}" -le $widest ] || widest=${out% *}
    reads=$((reads + ${out#* }))
  done
  echo "$widest $reads"
}
spacing=$(poll_spacing "$log" "$agent/machines")
spacing_code=$?
echo "gate-scripts: the machines' half's status reads: ${spacing:-none} (one machine's widest spacing in seconds, the reads in all)"
check "driver: the machines' half reads each shard's status every GATE_POLL_SECONDS, one machine's reads 4 s apart at most" "$log" eval '[ $spacing_code = 0 ] && [ "${spacing#* }" -ge 10 ] && [ "${spacing% *}" -le 4 ]'
# The check's own refusals, beside a run of two shards (m1, m2): stamps of text, a machine of one read beside one of
# twelve, an empty file and stamps out of order are each refused; twelve stamps two seconds apart on each pass.
plants=$work/poll-plants
mkdir -p "$plants" && printf 'shard              m1        5  ok\nshard              m2        5  ok\n' > "$plants/table"
for p in text one empty order good; do mkdir -p "$plants/$p/m1" "$plants/$p/m2"; done
for m in m1 m2; do printf 'a stamp\n%.0s' $(seq 8) > "$plants/text/$m/polls"; seq 100 2 122 > "$plants/good/$m/polls"; done
seq 100 2 122 > "$plants/one/m1/polls" && echo 100 > "$plants/one/m2/polls"
seq 100 2 122 > "$plants/empty/m1/polls" && : > "$plants/empty/m2/polls"
printf '%s\n' 100 102 101 103 > "$plants/order/m1/polls" && seq 100 2 122 > "$plants/order/m2/polls"
for p in text one empty order; do
  check "driver: the status reads' check refuses stamps that prove nothing ($p)" "$plants/table" eval "! poll_spacing \"\$plants/table\" \"\$plants/$p\" > /dev/null"
done
check "driver: the status reads' check passes twelve stamps two seconds apart on each shard's machine" "$plants/table" eval '[ "$(poll_spacing "$plants/table" "$plants/good")" = "2 24" ]'
# A comparison job killed before its line answers (bench/pairs-stand-in.txt's `die:budget`: the stand-in kills the
# job, as a kill for memory would): its status stills and its process is gone, and its line fails within the stall
# bound, not GATE_COMPARE_SECONDS' hour, naming its machine, its process gone and its last status line.
echo die:budget > "$landing/bench/pairs-stand-in.txt"
git -C "$landing" add -A && git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "a comparison job killed"
started=$(date +%s)
compare_stall=3 gate "$work/driver-dead.log" "$(printf 'm1 free\nm2 free\nm3 free')" --only parser,budget --master-rev HEAD
code=$?
took=$(($(date +%s) - started))
log=$work/driver-dead.log
git -C "$landing" reset -q --hard HEAD~1
check "driver: a comparison job killed fails its line within the stall bound, naming its machine, its process gone and its last status" "$log" eval '[ $code = 1 ] && [ $took -lt 240 ] &&
  grep -q -E "^compare +m[0-9] .* FAIL +the job on m[0-9] ended without its done line: its process is gone \(pid [0-9]+\); its last status line, unchanged for [0-9]+ s: " "$log"'
# A finished comparison whose last status poll still lacks done: its pid file is gone when the gate asks whether
# it lives. The stand-in records the ask after seeing done and the next fresh poll completes the comparison.
GATE_AGENT_STALE_DONE=6 compare_stall=3 gate "$work/driver-done.log" "$(printf 'm1 free\nm2 free\nm3 free')" --only parser,budget --master-rev HEAD
code=$?
log=$work/driver-done.log
check "driver: a finished comparison with a stale status poll passes its line after the liveness check" "$log" eval '[ $code = 0 ] &&
  ! grep -q "^compare .*ended without its done line" "$log" && row budget "m[0-9]" "$log" | grep -q " ok " &&
  grep -qF "kill -0 " "$agent"/machines/*/rw/teq/out/compare/after-done'
sed -i -E 's/^(budget|runtime|sentinel) [0-9]+$/\1 1500/' "$landing/tests/gate-times.txt"
echo budget > "$landing/bench/pairs-stand-in.txt"
git -C "$landing" add -A && git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "times past thirty minutes on one machine; budget inconclusive"
gate "$work/driver-5.log" "$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nm5 free')" --only parser,fold,budget,runtime,sentinel --master-rev HEAD --record
code=$?
log=$work/driver-5.log
recorded=$(grep -E "^(parser|fold|runtime|sentinel|budget) " "$landing/tests/gate-times.txt" | sort | tr '\n' ' ')
git -C "$landing" reset -q --hard HEAD~1
check "driver: the lines on three machines when one would end the gate past thirty minutes; an inconclusive timing line records the times" "$log" eval '[ $code = 1 ] &&
  [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | awk "{print \$2}" | sort -u | wc -l)" = 3 ] && grep -q -E "^compare .* ok +measure: the lines on 3 of 3 machines ready" "$log" &&
  grep -q -E "^budget .* INCONCLUSIVE " "$log" && grep -q "^gate: the times recorded" "$log" &&
  [ "$recorded" = "$({ echo "budget $(row budget "m[0-9]" "$log" | awk "{print \$3}")"; echo "fold $(row fold "m[0-9]" "$log" | awk "{print \$3}")"; echo "parser $(row parser "m[0-9]" "$log" | awk "{print \$3}")"; echo "runtime $(row runtime "m[0-9]" "$log" | awk "{print \$3}")"; echo "sentinel $(row sentinel "m[0-9]" "$log" | awk "{print \$3}")"; } | sort | tr "\n" " ")" ]'
# The comparison's cap and target: GATE_COMPARE_MACHINES 2 prepares two machines and leaves the third free one to the
# three suites' shards; times whose one machine would end past GATE_COMPARE_TARGET (1200 s, where the default thirty
# minutes would take one) measure on both.
sed -i -E 's/^budget [0-9]+$/budget 600/; s/^(runtime|sentinel) [0-9]+$/\1 300/' "$landing/tests/gate-times.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "times past the target on one machine"
compare_target=1200 compare_machines=2 gate "$work/driver-target.log" "$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nm5 free')" --only parser,fold,planted,budget,runtime,sentinel --master-rev HEAD
code=$?
log=$work/driver-target.log
git -C "$landing" reset -q --hard HEAD~1
check "driver: GATE_COMPARE_MACHINES 2 prepares two machines, the third free one a shard's" "$log" eval '[ $code = 0 ] &&
  grep -q -E "^[0-9:]+ comparison: m[1-5] m[1-5] prepared for budget runtime sentinel$" "$log" &&
  [ "$(grep -c -E "^compare +m[1-5] .* ok +claim: waited " "$log")" = 2 ] && grep -q -E "^[0-9:]+ machines: m[1-5] m[1-5] m[1-5]( |$)" "$log"'
check "driver: times ending one machine past GATE_COMPARE_TARGET, within thirty minutes, measure on two" "$log" eval '[ $code = 0 ] &&
  s=$(sed -n -E "s/^compare .* ok +measure: the lines on 2 of 2 machines ready, ([0-9]+) s into the gate.*/\1/p" "$log") &&
  [ -n "$s" ] && [ $((s + 1200 + 120)) -le 1800 ] && [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | awk "{print \$2}" | sort -u | wc -l)" = 2 ]'
# The two settings past their bounds stop the gate before a claim, exit 2: a target of seven digits, and a cap of four
# digits or of twenty (past the shell's integer range, where a test of it would wrap).
compare_target=1000000 gate "$work/driver-target-bound.log" "$(printf 'm1 free\nm2 free')" --only parser,budget
code=$?
check "driver: a GATE_COMPARE_TARGET of seven digits stops the gate before a claim, exit 2" "$work/driver-target-bound.log" eval '[ $code = 2 ] &&
  grep -q "^gate: GATE_COMPARE_TARGET is seconds (six digits at most)" "$work/driver-target-bound.log" && ! grep -q -E "^(compare|claim) " "$work/driver-target-bound.log"'
compare_machines=1000 gate "$work/driver-cap-bound.log" "$(printf 'm1 free\nm2 free')" --only parser,budget
code=$?
compare_machines=99999999999999999999 gate "$work/driver-cap-wrap.log" "$(printf 'm1 free\nm2 free')" --only parser,budget
code2=$?
check "driver: a GATE_COMPARE_MACHINES of four digits, or of twenty past the shell's integers, stops the gate before a claim, exit 2" "$work/driver-cap-wrap.log" eval '[ $code = 2 ] && [ $code2 = 2 ] &&
  grep -q "GATE_COMPARE_MACHINES a count of 1 to 999" "$work/driver-cap-bound.log" && grep -q "GATE_COMPARE_MACHINES a count of 1 to 999" "$work/driver-cap-wrap.log" &&
  ! grep -q -E "^(compare|claim) " "$work/driver-cap-bound.log" "$work/driver-cap-wrap.log"'
# Digits are ASCII digits: under en_US.UTF-8, where a range's class takes the superscript two, a target of it and a
# cap of one and it each stop the gate the same way. C.UTF-8 and POSIX refuse the digit with any class, so without
# that locale the cell would pass having tested nothing: its absence fails, named.
utf8=$(locale -a 2> /dev/null | grep -i -x -E 'en_US\.utf-?8' | head -1)
check "driver: the locale en_US.UTF-8 is on this machine (locale -a), which the next cell needs to test the classes" "$work/driver-cap-wrap.log" eval '[ -n "$utf8" ]'
two=$(printf '\302\262')
LC_ALL=en_US.UTF-8 compare_target=$two gate "$work/driver-target-digit.log" "$(printf 'm1 free\nm2 free')" --only parser,budget
code=$?
LC_ALL=en_US.UTF-8 compare_machines=1$two gate "$work/driver-cap-digit.log" "$(printf 'm1 free\nm2 free')" --only parser,budget
code2=$?
check "driver: a setting holding a digit other than ASCII's, under en_US.UTF-8, stops the gate before a claim, exit 2" "$work/driver-cap-digit.log" eval '[ $code = 2 ] && [ $code2 = 2 ] &&
  grep -q "^gate: GATE_COMPARE_TARGET is seconds (six digits at most)" "$work/driver-target-digit.log" &&
  grep -q "^gate: GATE_COMPARE_TARGET is seconds (six digits at most)" "$work/driver-cap-digit.log" &&
  ! grep -q -E "^(compare|claim) " "$work/driver-target-digit.log" "$work/driver-cap-digit.log"'

fi
# The extra machine's units' own: their pool, the one failed line they expect, a parser line the cells end, and a
# job's processes left on a stand-in machine.
extra_pool=$(printf 'm1 free\nm2 free\nh1 free holds=lila')
only_lila_failed() { [ "$(grep -E "^[a-z0-9./@-]+ +[^ ]+ +[0-9]+ +FAIL " "$1" | awk '{print $1}' | sort -u | tr '\n' ' ')" = "lila-export " ]; }
# extra_parser: the landing's parser a stand-in that ends once $agent/parser-waits says so: a line `<file> <text>` waits
# for the file to hold the text, `gone <file>` for it to be gone, each in turn, at most 150 s in all (then it fails,
# naming what never came); `absent <file> <seconds>` fails the line if the file appears within those seconds;
# committed in the landing, whose state the unit puts back at its end
extra_parser() {
  extra_base=$(git -C "$landing" rev-parse HEAD)
  cat > "$landing/tests/parser.sh" << EOF
#!/bin/bash
# the gate-scripts driver's parser line: it ends once each condition of $agent/parser-waits holds, in turn
end=\$((\$(date +%s) + 150))
while read -r a b; do
  if [ "\$a" = absent ]; then
    # looked at before the window and after each second of it, so that nothing appears unseen at its end
    [ ! -e "\${b% *}" ] || { echo "FAIL parser stand-in: \${b% *} appeared while the line ran"; exit 1; }
    for i in \$(seq 1 "\${b##* }"); do sleep 1; [ ! -e "\${b% *}" ] || { echo "FAIL parser stand-in: \${b% *} appeared while the line ran"; exit 1; }; done
    continue
  fi
  until if [ "\$a" = gone ]; then [ ! -e "\$b" ]; else grep -q -- "\$b" "\$a" 2> /dev/null; fi; do
    [ \$(date +%s) -lt \$end ] || { echo "FAIL parser stand-in: never: \$a \$b"; exit 1; }
    sleep 1
  done
done < "$agent/parser-waits"
echo "parser recovery tests passed"
EOF
  git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "a parser line the cells end"
}
# job_left <machine>: the comparison's job there, or a process under it, still alive after the gate (its pid file kept
# where the job was ended, not finished); each such process then ended, so that no cell leaves one
job_left() {
  local p all= new q
  p=$(cat "$agent/machines/$1/rw/teq/out/compare/pid" 2> /dev/null)
  [ -n "$p" ] && kill -0 "$p" 2> /dev/null || return 1
  new=$p; all=$p
  while [ -n "$new" ]; do new=$(for q in $new; do pgrep -P "$q"; done | tr '\n' ' '); all="$all $new"; done
  kill -KILL $all 2> /dev/null
  return 0
}
if piece_has driver-extra; then
piece_ran driver-extra
need_driver
# One more comparison machine once the projects have ended (tests/gate.sh's extra_machine): a cap of one comparison
# machine (GATE_COMPARE_MACHINES 1) and two timing lines, the projects' machine h1 free once its project ends (lila's,
# failing at once without a checkout: the gate's one failed line, exit 1). The shards' line is a stand-in parser whose
# end the cell decides (extra_parser), so that the lines are dealt after the extra machine's state the cell is about,
# on any host's load. Where h1 keeps master's and the reference's builds and is waiting to measure, it is taken and,
# with a target no deal fits (every machine ready measures), measures one of the two lines; where it keeps none, it is
# released at once and the one machine measures both; where its build has started and not ended, the lines are dealt
# without it and the gate ends without waiting for it, its job's processes ended there (the build never ends).
extra_parser
echo "$agent/machines/h1/rw/teq/out/compare/status measure-wanted" > "$agent/parser-waits"
kept=h1 compare_target=1 compare_machines=1 gate "$work/driver-extra-kept.log" "$extra_pool" --only parser,budget,runtime,lila-export --master-rev HEAD
code=$?
log=$work/driver-extra-kept.log
check "driver: the projects' machine, its builds kept, taken once the projects end and dealt a line beside the comparison's one" "$log" eval '[ $code = 1 ] && only_lila_failed "$log" &&
  grep -q -E "^[0-9:]+ comparison: h1 taken once the projects ended, its builds kept, prepared for budget runtime$" "$log" &&
  grep -q -E "^compare .* ok +measure: the lines on 2 of 2 machines ready" "$log" && row "(budget|runtime)" h1 "$log" | grep -q " ok "'
printf '%s\n' "$agent/marks/h1-kept-asked asked" "gone $agent/claims/h1" > "$agent/parser-waits"
compare_machines=1 gate "$work/driver-extra-none.log" "$extra_pool" --only parser,budget,runtime,lila-export --master-rev HEAD
code=$?
log=$work/driver-extra-none.log
check "driver: the projects' machine without kept builds released at once, the comparison's one machine measuring both" "$log" eval '[ $code = 1 ] && only_lila_failed "$log" &&
  grep -q -E "^compare +h1 .* ok +not a fourth comparison machine: master.s and the reference.s builds are not kept there" "$log" &&
  grep -q -E "^compare .* ok +measure: the lines on 1 of 1 machines ready" "$log" && ! row "(budget|runtime)" h1 "$log" | grep -q .'
echo "$agent/machines/h1/slow-build-started started" > "$agent/parser-waits"
kept=h1 slow=240 compare_machines=1 gate "$work/driver-extra-slow.log" "$extra_pool" --only parser,budget,runtime,lila-export --master-rev HEAD
code=$?
log=$work/driver-extra-slow.log
left=$(job_left h1 && echo yes)
echo "a process of the job left on h1 after the gate: ${left:-no}" >> "$log"
check "driver: the projects' machine still building when the lines are dealt is dealt none, its job's processes ended there, the gate not waiting for its build" "$log" eval '[ $code = 1 ] && only_lila_failed "$log" &&
  grep -q -E "^compare +h1 .* ok +not dealt, not ready at the deal: its job ended \(pid [0-9]+\); released" "$log" &&
  grep -q -E "^compare .* ok +measure: the lines on 1 of 1 machines ready" "$log" && [ ! -e "$agent/machines/h1/slow-build-ended" ] && [ -z "$left" ] &&
  [ ! -e "$agent/claims/h1" ]'
git -C "$landing" reset -q --hard "$extra_base"
fi
if piece_has driver-extra-faults; then
piece_ran driver-extra-faults
need_driver
# The extra machine and the comparison's jobs under faults planted in the stand-in agent (tests/gate-agent/run.sh's
# GATE_AGENT_HOLD_KIND, _STOP_FAILS, _LOSE_MEASURE), the review's four reproducers of (b)'s part, each against its own
# expectation and each red on the gate before its round:
# - late: h1's answer to the kind question (its second look: the projects' machine's own look is its first) held until m1
#   is dealt its lines (the deal made while h1 is being claimed):
#   h1 is ended at the deal, never built, released, and the gate does not wait for it;
# - stopped: the gate stopped (TERM) while h1's kind question is unanswered: every claim released, h1's among them;
# - cannot stop: h1 still building at the deal and the stop of its job cannot start there: said, a failure, the job
#   named as left running;
# - lost lines: m1's lines never reach it, its job waits out GATE_COMPARE_SECONDS: the job ended before the release.
extra_parser
echo "$agent/marks/h1-kind held" > "$agent/parser-waits"
GATE_AGENT_HOLD_KIND="h1:$agent/machines/m1/rw/teq/out/compare/measure:2" kept=h1 slow=240 compare_machines=1 \
  gate "$work/driver-extra-late.log" "$extra_pool" --only parser,budget,runtime,lila-export --master-rev HEAD
code=$?
log=$work/driver-extra-late.log
left=$(job_left h1 && echo yes)
echo "a process of the job left on h1 after the gate: ${left:-no}" >> "$log"
check "driver: the extra machine whose claim is answered after the deal is ended at the deal, never built, released, not waited for" "$log" eval '[ $code = 1 ] && only_lila_failed "$log" &&
  grep -q -E "^compare +h1 .* ok +not dealt, not ready at the deal: no job of it running; released" "$log" &&
  grep -q -E "^compare .* ok +measure: the lines on 1 of 1 machines ready" "$log" && [ ! -e "$agent/machines/h1/slow-build-started" ] &&
  [ -z "$left" ] && [ ! -e "$agent/claims/h1" ]'
echo "$agent/never held" > "$agent/parser-waits"
GATE_AGENT_HOLD_KIND="h1:$agent/never:2" kept=h1 compare_machines=1 stop_at=$agent/marks/h1-kind \
  gate "$work/driver-extra-stopped.log" "$extra_pool" --only parser,budget,runtime,lila-export --master-rev HEAD
code=$?
log=$work/driver-extra-stopped.log
check "driver: a gate stopped while the extra machine's kind question is unanswered releases every claim, the extra one's among them" "$log" eval '[ $code != 0 ] && [ -e "$agent/marks/h1-kind" ] &&
  [ -z "$(ls "$agent/claims" 2> /dev/null)" ]'
echo "$agent/machines/h1/slow-build-started started" > "$agent/parser-waits"
GATE_AGENT_STOP_FAILS=h1 kept=h1 slow=240 compare_machines=1 \
  gate "$work/driver-extra-nostop.log" "$extra_pool" --only parser,budget,runtime,lila-export --master-rev HEAD
code=$?
log=$work/driver-extra-nostop.log
left=$(job_left h1 && echo yes)
echo "a process of the job left on h1 after the gate: ${left:-no}" >> "$log"
check "driver: an extra machine's job whose stop cannot start is said left running, a failure, not ended" "$log" eval '[ $code = 1 ] &&
  row compare h1 "$log" | grep -q -E " FAIL +not dealt, not ready at the deal: its job left running: the stop did not run, twice \(stand-in: the stop cannot start \(planted\)\); released" &&
  [ "$left" = yes ]'
: > "$agent/parser-waits"
GATE_AGENT_LOSE_MEASURE=m1 compare_seconds=40 compare_machines=1 \
  gate "$work/driver-extra-lost.log" "$(printf 'm1 free\nm2 free')" --only parser,budget,runtime --master-rev HEAD
code=$?
log=$work/driver-extra-lost.log
left=$(job_left m1 && echo yes)
echo "a process of the job left on m1 after the gate: ${left:-no}" >> "$log"
check "driver: a comparison job out of time is ended before its machine is released" "$log" eval '[ $code = 1 ] &&
  row compare m1 "$log" | grep -q -E " FAIL +the job did not end within GATE_COMPARE_SECONDS; its job ended \(pid [0-9]+\)" &&
  [ -z "$left" ] && [ ! -e "$agent/claims/m1" ]'
git -C "$landing" reset -q --hard "$extra_base"
fi
if piece_has driver-keys; then
piece_ran driver-keys
need_driver
# A sources key not read holds no build (tests/support/build-manifest.sh's source_key_ok), at each of its readers, with
# python3 unable to run tests/support/compiler_inputs.py (a stand-in on the PATH that fails for that script alone):
# - the gate stops before any claim, saying which revision's key was not read;
# - gate-compare.sh's `artifact` looks at no kept build for an empty key, beside the planted directory an empty key would
#   name (~/teq-bin/-<toolchain key>, the review's `-planted`), and takes a warm kept build for a key read (the control);
# - `received` and `of_sources` refuse an empty key and a malformed one (the manifest cell of driver-ship holds the rest).
nokey=$work/nokey
mkdir -p "$nokey"
printf '#!/bin/bash\nfor a in "$@"; do case $a in *compiler_inputs.py) echo "planted: python3 cannot run it" >&2; exit 1 ;; esac; done\nexec %s "$@"\n' "$(command -v python3)" > "$nokey/python3"
chmod +x "$nokey/python3"
PATH=$nokey:$PATH gate "$work/keys-gate.log" "$(printf 'm1 free\nm2 free')" --only fold
keys_code=$?
log=$work/keys-gate.log
check "keys: a gate whose sources key cannot be read stops before any claim, naming the revision" "$log" eval '[ $keys_code = 2 ] &&
  grep -q "^gate: the compiler inputs. key of [0-9a-f]* was not read: " "$log" && [ -z "$(ls "$agent/claims" 2> /dev/null)" ] &&
  ! grep -q "^claim " "$log"'
ak=$work/artifact-key
mkdir -p "$ak/user/teq-bin/-tk" "$ak/user/teq-bin/0123456789ab-tk" "$ak/logs"
printf '#!/bin/sh\necho "teq 0.1.8 abc1234"\n' > "$ak/user/teq-bin/-tk/teq"
cp "$ak/user/teq-bin/-tk/teq" "$ak/user/teq-bin/0123456789ab-tk/teq"
chmod +x "$ak/user/teq-bin/-tk/teq" "$ak/user/teq-bin/0123456789ab-tk/teq"
printf 'source \nrevision abc1234\n' > "$ak/user/teq-bin/-tk/manifest"
printf 'source 0123456789ab\nrevision abc1234\n' > "$ak/user/teq-bin/0123456789ab-tk/manifest"
(
  . tests/support/build-manifest.sh
  eval "$(sed -n '/^artifact() {/,/^}/p' tests/gate-compare.sh)"
  now() { date +%s; }
  step() { echo "step $1 $2 $4"; }
  build_teq() { echo "built"; return 1; }
  tail_key=tk logs=$ak/logs HOME=$ak/user
  echo "empty: $(artifact master abc1234 "" "$ak" | tr '\n' ' ')"
  echo "read: $(artifact master abc1234 0123456789ab "$ak" | tr '\n' ' ')"
) > "$ak/out" 2>&1
check "keys: artifact looks at no kept build for an empty key, and takes the warm one for a key read" "$ak/out" eval '
  grep -q -x "empty: step master 1 no kept build looked at: no sources key to hold a build to: .. (the compiler inputs. key was not read) " "$ak/out" &&
  grep -q -x "read: step master 0 warm: $ak/user/teq-bin/0123456789ab-tk, built from abc1234 () $ak/user/teq-bin/0123456789ab-tk " "$ak/out"'
: > "$work/keys-refuse.log"
for k in "" xyz 0123456789abc; do
  (. tests/support/build-manifest.sh && of_sources "$ak/user/teq-bin/0123456789ab-tk/manifest" "$k") > /dev/null &&
    echo "of_sources takes the key '$k'" >> "$work/keys-refuse.log"
  (. tests/support/build-manifest.sh && received "$ak/user/teq-bin/0123456789ab-tk" abc1234 "$k" "$(sha256sum "$ak/user/teq-bin/0123456789ab-tk/teq" | cut -d' ' -f1)") > /dev/null &&
    echo "received takes the key '$k'" >> "$work/keys-refuse.log"
done
(. tests/support/build-manifest.sh && of_sources "$ak/user/teq-bin/0123456789ab-tk/manifest" 0123456789ab) > /dev/null ||
  echo "of_sources refuses its manifest's own key" >> "$work/keys-refuse.log"
check "keys: of_sources and received refuse an empty or malformed key, of_sources taking the manifest's own" "$work/keys-refuse.log" eval '[ ! -s "$work/keys-refuse.log" ]'
fi
if piece_has driver-kept; then
piece_ran driver-kept
need_driver
# The head's kept build (tests/gate.sh, tests/support/build-manifest.sh's kept_proof). A gate builds the head and keeps
# the build under GATE_KEPT_DIR by the head's sources and the machine's toolchain; the next gate of the same head takes
# it, no machine building it and the shards dealt no wait for it; after a commit that changes no compiler input the
# head's sources are the same, and the kept build is taken as that revision's, the shards told so. Then kept_proof
# over planted kept builds: the build of the head's sources taken, its revision said; a build of other sources, a
# manifest whose source line names the head's over another revision's binary, a revision the landing does not know, a
# pgo build, a digest that is not the manifest's and a binary that does not run, each refused by name. The comparison
# takes the kept build too, measuring with it: as the same commit under a ten-character stamp (the pre-check's form) and
# as an earlier revision of the same sources. And a wrong build kept under the head's key is refused at the gate's own
# lookup (a planted build of other sources whose manifest names the head's), the builder building the head.
kept_base=$(git -C "$landing" rev-parse HEAD)
kept_first=$(git -C "$landing" rev-parse --short HEAD)
kept_src=$(cd "$landing" && python3 tests/support/compiler_inputs.py key HEAD)
kept_pool=$(printf 'm1 free\nm2 free')
gate "$work/kept-1.log" "$kept_pool" --only fold,planted
kept_code1=$?
keep_kept=1 gate "$work/kept-2.log" "$kept_pool" --only fold,planted
kept_code2=$?
# the kept build restamped with the commit's first ten hex digits (the pre-check's stamp), its manifest so written
kept_dir=$(ls -d "$agent/kept/$kept_src-"*/ | head -1)
kept_ten=$(git -C "$landing" rev-parse --short=10 HEAD)
cp -r "$kept_dir" "$work/kept-saved"
sed -i "s/teq 0.1.8 $kept_first/teq 0.1.8 $kept_ten/" "$kept_dir/teq"
sed -i -e "s/^revision .*/revision $kept_ten/" -e "s/^sha256 .*/sha256 $(sha256sum "$kept_dir/teq" | cut -d' ' -f1)/" "$kept_dir/manifest"
kept_cmp_pool=$(printf 'm1 free\nm2 free\nm3 free')
keep_kept=1 compare_machines=1 gate "$work/kept-ten.log" "$kept_cmp_pool" --only fold,planted,budget,runtime --master-rev HEAD
kept_code_ten=$?
rm -rf "$kept_dir" && cp -r "$work/kept-saved" "${kept_dir%/}"
echo "a note of the tests alone" > "$landing/tests/kept-note.txt"
git -C "$landing" add tests/kept-note.txt && git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "a note"
keep_kept=1 compare_machines=1 gate "$work/kept-3.log" "$kept_cmp_pool" --only fold,planted,budget,runtime --master-rev HEAD
kept_code3=$?
log=$work/kept-1.log
check "kept: a gate with none kept builds the head and keeps its build by the head's sources" "$log" eval '[ $kept_code1 = 0 ] &&
  grep -q "^gate: no kept build of the head.s sources (none kept as $kept_src-" "$log" && grep -q "^gate: the head.s build kept as $kept_src-" "$log" &&
  row build "m[12]" "$log" | grep -q " ok .*Finished" && [ -x "$(ls -d "$agent/kept/$kept_src-"*/ | head -1)teq" ]'
log=$work/kept-2.log
check "kept: the next gate of the same head takes the kept build, no machine building it, every shard having it at its start" "$log" eval '[ $kept_code2 = 0 ] &&
  grep -q "^gate: the head.s binary: kept, built from $kept_first ($kept_src-" "$log" && ! grep -q "Finished" "$log" &&
  [ "$(row build "m[12]" "$log" | grep -c " ok .*the head.s binary from kept after ")" = 2 ] && row ship kept "$log" | grep -q " ok .*to 2 machines at their sync$"'
log=$work/kept-ten.log
check "kept: the kept build under a ten-character stamp, the same commit, taken by the shards and measured with by the comparison" "$log" eval '[ $kept_code_ten = 0 ] &&
  grep -q "^gate: the head.s binary: kept, built from $kept_ten ($kept_src-" "$log" &&
  [ "$(row build "m[23]" "$log" | grep -c " ok .*the head.s binary from kept after [0-9]*s, its digest")" = 2 ] &&
  row compare m1 "$log" | grep -q " ok .*head: copied from kept" && [ "$(grep -E "^(budget|runtime) +m1 " "$log" | grep -c " ok ")" = 2 ]'
log=$work/kept-3.log
check "kept: after a commit of the tests alone, the kept build taken as the revision of the same sources it was built from, the comparison measuring with it" "$log" eval '[ $kept_code3 = 0 ] &&
  grep -q "^gate: the head.s binary: kept, built from $kept_first of the same sources ($kept_src-" "$log" &&
  row compare m1 "$log" | grep -q " ok .*head: copied from kept" && [ "$(grep -E "^(budget|runtime) +m1 " "$log" | grep -c " ok ")" = 2 ] &&
  [ "$(row build "m[23]" "$log" | grep -c " ok .*, built from $kept_first of the same sources, its digest")" = 2 ]'
# kept_proof over planted kept builds, against the landing's repository: the head's sources' build, and each refusal
kp=$work/kept-proof
mkdir -p "$kp"
printf 'other\n' > "$landing/src/kept_other.rs"
git -C "$landing" add src/kept_other.rs && git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "other sources"
kept_other=$(git -C "$landing" rev-parse --short HEAD)
kept_other_src=$(cd "$landing" && python3 tests/support/compiler_inputs.py key HEAD)
git -C "$landing" reset -q --hard "$kept_base"
# plant <name> <what the binary prints> <the manifest's revision> <its source> [<digest>]: a kept build
plant_kept() {
  mkdir -p "$kp/$1"
  printf '#!/bin/sh\n[ -n "%s" ] || exit 1\necho "%s"\n' "$2" "$2" > "$kp/$1/teq" && chmod +x "$kp/$1/teq"
  printf 'revision %s\nsource %s\nkind plain\nsha256 %s\n' "$3" "$4" "${5:-$(sha256sum "$kp/$1/teq" | cut -d' ' -f1)}" > "$kp/$1/manifest"
}
plant_kept good "teq 0.1.8 $kept_first" "$kept_first" "$kept_src"
plant_kept other "teq 0.1.8 $kept_other" "$kept_other" "$kept_other_src"
plant_kept lying "teq 0.1.8 $kept_other" "$kept_other" "$kept_src"
plant_kept unknown "teq 0.1.8 0123abcd45" "0123abcd45" "$kept_src"
plant_kept pgo "teq 0.1.8 $kept_first pgo" "$kept_first" "$kept_src"
plant_kept digest "teq 0.1.8 $kept_first" "$kept_first" "$kept_src" 0000000000000000000000000000000000000000000000000000000000000000
plant_kept silent "" "$kept_first" "$kept_src"
: > "$work/kept-proof.log"
for k in good other lying unknown pgo digest silent; do
  echo "$k: $(cd "$landing" && bash -c '. tests/support/build-manifest.sh && kept_proof "$@"; echo "exit $?"' _ "$kp/$k" "$kept_src" "$landing" | tr '\n' ' ')" >> "$work/kept-proof.log"
done
check "kept: kept_proof takes the head's sources' build and refuses other sources, a lying source line, an unknown revision, a pgo build, a digest and a binary that does not run, by name" "$work/kept-proof.log" eval '
  grep -q -x "good: $kept_first exit 0 " "$work/kept-proof.log" &&
  grep -q -x "other: the tree built is not of the sources $kept_src: its compiler inputs. key is $kept_other_src (tests/support/compiler_inputs.py) exit 1 " "$work/kept-proof.log" &&
  grep -q -x "lying: its revision $kept_other.s compiler inputs are not the sources $kept_src exit 1 " "$work/kept-proof.log" &&
  grep -q -x "unknown: its revision 0123abcd45 is not known to the landing.s repository exit 1 " "$work/kept-proof.log" &&
  grep -q -x "pgo: it does not run here as a plain build: teq 0.1.8 $kept_first pgo exit 1 " "$work/kept-proof.log" &&
  grep -q -x "digest: its digest is not its manifest.s exit 1 " "$work/kept-proof.log" &&
  grep -q -x "silent: it does not run here as a plain build: no output exit 1 " "$work/kept-proof.log"'
# the gate's own lookup proves what it takes: a build of other sources whose manifest names the head's sources (the
# planted `lying` one), kept under the head's key, is refused there, and the builder builds the head
rm -rf "$kept_dir" && mkdir -p "${kept_dir%/}" && cp "$kp/lying/teq" "$kp/lying/manifest" "$kept_dir"
keep_kept=1 gate "$work/kept-wrong.log" "$kept_pool" --only fold,planted
kept_code_wrong=$?
log=$work/kept-wrong.log
check "kept: a wrong build kept under the head's key is refused at the gate's lookup, and the builder builds the head" "$log" eval '[ $kept_code_wrong = 0 ] &&
  grep -q "^gate: the kept build $kept_src-[^ ]* refused: its revision $kept_other.s compiler inputs are not the sources $kept_src; the builder builds the head$" "$log" &&
  ! grep -q "^gate: the head.s binary: kept" "$log" && row build "m[12]" "$log" | grep -q " ok .*Finished"'
git -C "$landing" reset -q --hard "$kept_base"
fi
if piece_has driver-host; then
piece_ran driver-host
need_driver
# The comparison off the shards' host (tests/gate.sh's hosts_quiet, off_host): a machine's look names its host
# (GATE_HOST). Five machines: m1 a guest (claimed for the comparison, released: its kind is named), m2, m3 and m4 the
# comparison's three, m5 the pool's one shard. The deal's rows planted as driver-guest-compare's.
# - The comparison machines on the host `third`, m5 on the gate host: the lines are dealt while m5's shard runs (its
#   parser line ends only once m2 has been dealt its lines, which it never would if the measure waited for the pool),
#   no shard is charged an allowance for the comparison, and the claims name the host.
# - Every machine on `third`, m5's shard among them: the deal waits for m5's shard (its parser line fails if m2 is
#   dealt its lines within six seconds of m2 waiting to measure).
# - The control, no machine naming a host: the comparison measures once the pool's shards have ended, the guest
#   charged from the comparison's seconds, as before (driver-guest-compare's cell).
host_base=$(git -C "$landing" rev-parse HEAD)
plant_row() { grep -q "^$1 " "$landing/tests/gate-times.txt" && sed -i "s|^$1 .*|$1 $2|" "$landing/tests/gate-times.txt" || echo "$1 $2" >> "$landing/tests/gate-times.txt"; }
for r in "budget 150" "runtime 60" "sentinel 90" "head-wait 40" "head-wait@guest 160" "parser 30" "parser@guest 1" "fold 1" "fold@guest 2"; do plant_row $r; done
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "the deal's rows planted"
extra_parser
host_pool=$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nm5 free')
echo "$agent/machines/m2/rw/teq/out/compare/measure ." > "$agent/parser-waits"
GATE_ENV_m1="export GATE_KIND=guest" GATE_ENV_m2="export GATE_HOST=third" GATE_ENV_m3="export GATE_HOST=third" GATE_ENV_m4="export GATE_HOST=third" \
  gate "$work/driver-host-off.log" "$host_pool" --only parser,fold,budget,runtime,sentinel --master-rev HEAD
code=$?
log=$work/driver-host-off.log
check "host: a comparison on a host of its own measures while the pool's shard runs, and no shard is charged for it" "$log" eval '[ $code = 0 ] &&
  row parser m5 "$log" | grep -q " ok " && [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok ")" = 3 ] &&
  ! grep -q "^gate: the named kinds. shards charged from" "$log" &&
  [ "$(grep -c -E "^compare +m[234] .* ok +claim: waited [0-9]+s for a comparison machine, .*, on the host third$" "$log")" = 3 ] &&
  c=$(grep -n "comparison: measure: " "$log" | head -1 | cut -d: -f1) && d=$(grep -n "m5: shard done after" "$log" | head -1 | cut -d: -f1) &&
  [ -n "$c" ] && [ -n "$d" ] && [ "$c" -lt "$d" ]'
printf '%s\n' "$agent/machines/m2/rw/teq/out/compare/status measure-wanted" "absent $agent/machines/m2/rw/teq/out/compare/measure 6" > "$agent/parser-waits"
GATE_ENV_m1="export GATE_KIND=guest" GATE_ENV_m2="export GATE_HOST=third" GATE_ENV_m3="export GATE_HOST=third" GATE_ENV_m4="export GATE_HOST=third" \
  GATE_ENV_m5="export GATE_HOST=third" gate "$work/driver-host-shared.log" "$host_pool" --only parser,fold,budget,runtime,sentinel --master-rev HEAD
code=$?
log=$work/driver-host-shared.log
check "host: a shard on the comparison's host holds its measure until it ends" "$log" eval '[ $code = 0 ] &&
  row parser m5 "$log" | grep -q " ok " && [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok ")" = 3 ] &&
  c=$(grep -n "comparison: measure: " "$log" | head -1 | cut -d: -f1) && d=$(grep -n "m5: shard done after" "$log" | head -1 | cut -d: -f1) &&
  [ -n "$c" ] && [ -n "$d" ] && [ "$d" -lt "$c" ]'
# The round of its review. (1) A machine's host is known only from a whole look, published at once: the review's
# interleavings over tests/gate.sh's own where_of, off_host, hosts_quiet and project_on, a projects' machine h1 busy, the
# comparison on `third`: its host's parse paused after the file would have been opened, a look that runs and says
# nothing, a look that cannot run, a parse that fails: in each the measure waits (it measured in each before).
race=$work/host-race
host_race() {  # host_race <mode>: WAIT or MEASURE, and OVERLAP where the project's work met the measure
  local mode=$1 tmp=$race/$1/tmp out=$race/$1/out ra=$race/$1/agent projects=lila fn job mark i
  mkdir -p "$tmp" "$out" "$ra"
  for fn in where_of off_host hosts_quiet project_on; do eval "$(sed -n "/^$fn() {$/,/^}/p" tests/gate.sh)"; done
  printf '#!/bin/bash\nprintf "kind \\nhost third\\n"\n' > "$ra/run.sh"
  case $1 in
    empty) printf '#!/bin/bash\nexit 0\n' > "$ra/run.sh" ;;
    failed) printf '#!/bin/bash\nexit 127\n' > "$ra/run.sh" ;;
  esac
  chmod +x "$ra/run.sh"
  printf 'm/claim 0\n' > "$tmp/cclaim.m"
  printf 'third\n' > "$tmp/cwhere.m"
  touch "$tmp/shards.launched" "$tmp/projects.settled" "$tmp/busy.h1"
  sed() {
    if [ "${@: -1}" = "$tmp/look.h1" ]; then
      [ "$mode" != parser-failed ] || return 127
      if [ "$mode" = publication ]; then
        touch "$tmp/parser-paused"
        for i in $(seq 1 500); do [ ! -e "$tmp/resume" ] || break; sleep .01; done
      fi
    fi
    command sed "$@"
  }
  project_machine() {
    touch "$tmp/job-started"
    for i in $(seq 1 500); do [ ! -e "$tmp/resume" ] || break; sleep .01; done
    [ ! -e "$tmp/measuring" ] || echo OVERLAP
  }
  project_on h1 h1/claim lila & job=$!
  mark=job-started; [ "$1" != publication ] || mark=parser-paused
  for i in $(seq 1 500); do [ ! -e "$tmp/$mark" ] || break; sleep .01; done
  [ -e "$tmp/$mark" ] || { echo "no setup"; return; }
  if hosts_quiet; then echo MEASURE; touch "$tmp/measuring"; else echo WAIT; fi
  touch "$tmp/resume"
  wait "$job"
  unset -f sed project_machine
}
: > "$work/host-race.log"
for mode in publication empty failed parser-failed; do
  got=$( (ra=$race/$mode/agent; host_race $mode) 2>&1 | tr '\n' ' ')
  [ "$got" = "WAIT " ] || echo "$mode: $got" >> "$work/host-race.log"
done
check "host: a projects' machine's host is unknown until a whole look is published, so the measure waits through the review's four interleavings" "$work/host-race.log" eval '[ ! -s "$work/host-race.log" ]'
# (2) A shard is quiet only once collected: every machine on `third`, m5's collection (the fetch of its out/gate) held
# for eight seconds, watching m2's measure file: the lines are not dealt until it ends (it measured during it before).
printf '%s\n' "$agent/machines/m2/rw/teq/out/compare/status measure-wanted" > "$agent/parser-waits"
GATE_AGENT_WATCH_GET="m5:$agent/machines/m2/rw/teq/out/compare/measure:8" GATE_ENV_m1="export GATE_KIND=guest" \
  GATE_ENV_m2="export GATE_HOST=third" GATE_ENV_m3="export GATE_HOST=third" GATE_ENV_m4="export GATE_HOST=third" \
  GATE_ENV_m5="export GATE_HOST=third" gate "$work/driver-host-collect.log" "$host_pool" --only parser,fold,budget,runtime,sentinel --master-rev HEAD
code=$?
log=$work/driver-host-collect.log
check "host: a shard on the comparison's host holds its measure until its collection ends" "$log" eval '[ $code = 0 ] &&
  [ ! -e "$agent/marks/m5-dealt-in-collect" ] && [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok ")" = 3 ]'
# (1) through the whole gate: the projects' machine h1 (lila) answers its look with nothing once m1 has the head, and
# its collection is held eight seconds watching m1's measure file; m1, m2 and m3 the comparison's, on `third`: with
# h1's host unknown the lines are not dealt while its projects run (they were dealt before, h1 read as the gate host).
: > "$agent/parser-waits"
GATE_AGENT_EMPTY_LOOK="h1:$agent/machines/m1/rw/teq/out/compare/head-ready" \
  GATE_AGENT_WATCH_GET="h1:$agent/machines/m1/rw/teq/out/compare/measure:8" GATE_ENV_m1="export GATE_HOST=third" \
  GATE_ENV_m2="export GATE_HOST=third" GATE_ENV_m3="export GATE_HOST=third" compare_machines=3 \
  gate "$work/driver-host-empty-look.log" "$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nh1 free holds=lila')" \
  --only parser,budget,runtime,sentinel,lila-export --master-rev HEAD
code=$?
log=$work/driver-host-empty-look.log
check "host: a projects' machine whose look answers nothing holds the comparison on its host until its projects end" "$log" eval '[ $code = 1 ] &&
  only_lila_failed "$log" && [ ! -e "$agent/marks/h1-dealt-in-collect" ] && [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok ")" = 3 ]'
# (1)'s publication through the whole gate: h1 (lila) and the comparison's m1, m2 and m3 on `third`; the gate's own
# parse of h1's look held by a `sed` first on its PATH (until the comparison's head is on m1, then 15 seconds
# watching m1's measure file): with h1's host not published while its look is parsed, the lines are not dealt then
# (they were before: the host file stood empty, read as the gate host's). The hold marks that h1 was busy as it began.
slow=$work/slow-sed
mkdir -p "$slow"
cat > "$slow/sed" << EOF
#!/bin/bash
case \${@: -1} in
  */look.h1)
    if mkdir "$slow/held" 2> /dev/null; then
      [ ! -e "\$(dirname "\${@: -1}")/busy.h1" ] || touch "$slow/held/busy"
      for i in \$(seq 1 60); do [ ! -e "$agent/machines/m1/rw/teq/out/compare/head-ready" ] || break; sleep 1; done
      for i in \$(seq 0 15); do
        [ ! -e "$agent/machines/m1/rw/teq/out/compare/measure" ] || { touch "$slow/dealt-in-parse"; break; }
        sleep 1
      done
    fi ;;
esac
exec $(command -v sed) "\$@"
EOF
chmod +x "$slow/sed"
: > "$agent/parser-waits"
PATH="$slow:$PATH" GATE_ENV_h1="export GATE_HOST=third" GATE_ENV_m1="export GATE_HOST=third" \
  GATE_ENV_m2="export GATE_HOST=third" GATE_ENV_m3="export GATE_HOST=third" compare_machines=3 \
  gate "$work/driver-host-publication.log" "$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nh1 free holds=lila')" \
  --only parser,budget,runtime,sentinel,lila-export --master-rev HEAD
code=$?
log=$work/driver-host-publication.log
held="did not begin with h1 busy"
[ ! -e "$slow/held/busy" ] || held="began with h1 busy"
dealt=no
[ ! -e "$slow/dealt-in-parse" ] || dealt=yes
echo "the hold of h1's look's parse: $held; the lines dealt during it: $dealt" >> "$log"
check "host: a projects' machine's host is not published while the gate parses its look, so the lines wait through the parse" "$log" eval '[ $code = 1 ] &&
  only_lila_failed "$log" && [ -e "$slow/held/busy" ] && [ ! -e "$slow/dealt-in-parse" ] &&
  [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok ")" = 3 ]'
# (3) The parser stand-in's absence window is looked at after its last second too: a file appearing 0.3 s into a
# one-second window fails the line (it passed before); with no file the line passes.
absent_file=$work/absent-mark
printf 'absent %s 1\n' "$absent_file" > "$agent/parser-waits"
rm -f "$absent_file"
( sleep 0.3; touch "$absent_file" ) &
(cd "$landing" && timeout 30 tests/parser.sh) > "$work/absent-seen.log" 2>&1
absent_seen=$?
wait
rm -f "$absent_file"
(cd "$landing" && timeout 30 tests/parser.sh) > "$work/absent-none.log" 2>&1
absent_none=$?
check "host: the parser stand-in's absence window fails a file appearing within its last second, and passes without one" "$work/absent-seen.log" eval '
  [ $absent_seen = 1 ] && grep -q "appeared while the line ran" "$work/absent-seen.log" && [ $absent_none = 0 ]'
git -C "$landing" reset -q --hard "$host_base"
fi
if piece_has driver-pieces; then
piece_ran driver-pieces
need_driver
# A suite run as pieces: tests/lsp.sh a stand-in over tests/support/pieces.sh with six units, each passing unless
# tests/lsp/plant names it. The pieces are dealt as lines of their own, their rows under the suite's merged row, their
# times recorded and the suite's left as it was; the comparison's planner and the dealer read them again, and a
# planted failure, a killed piece, one past the suite's bound and a skip for want of a jar each fail the suite and
# record nothing.
base=$(git -C "$landing" rev-parse HEAD)
cat > "$landing/tests/lsp.sh" <<'EOF'
#!/bin/bash
cd "$(dirname "$0")/.."
. tests/support/pieces.sh
suite_units() { printf '%s\n' u1 u2 u3 u4 u5 u6; }
! pieces_option lsp "$1" "$2" || shift 2
pass=0
fail=0
for u in $(suite_units); do
  piece_has $u || continue
  piece_ran $u
  case $(awk -v u=$u '$2 == u { print $1 }' tests/lsp/plant 2> /dev/null) in
    fail) echo "FAIL $u: planted"; fail=$((fail + 1)) ;;
    kill) kill -9 $$ ;;
    sleep) sleep 60 ;;
    # a skip for want beside the unit's counted checks, as a real suite's: the gate's want-of rule fails it (a piece that
    # counted nothing fails earlier, by tests/support/pieces.sh's rule)
    skip) echo "skip $u: not in the coursier cache: planted"; pass=$((pass + 1)) ;;
    *) pass=$((pass + 1)) ;;
  esac
done
echo "$pass passed, $fail failed"
pieces_end $((fail > 0)) passed=$pass failed=$fail
EOF
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "a stand-in of the suite"
times_before=$(cat "$landing/tests/gate-times.txt")
gate "$work/driver-6.log" "$(printf 'm1 free\nm2 free\nm3 free')" --only lsp,fold --record
code=$?
log=$work/driver-6.log
recorded_pieces=$(for k in 1 2 3 4; do echo "lsp.$k/4 $(row "lsp\\.$k/4" "m[123]" "$log" | awk '{print $3}')"; done | sort)
check "driver: a suite's four pieces dealt as lines, under its merged row, their times recorded and not the suite's" "$log" eval '[ $code = 0 ] &&
  row lsp "4 pieces" "$log" | grep -q " ok .*lsp: 4 pieces, 6 passed, 0 failed; total piece time [0-9]*s, not wall time" &&
  [ "$(grep -c -E "^lsp\.[1-4]/4 +m[123] .* ok +pieces: lsp [1-4]/4 summary: exit=0 units=[12] passed=[12] failed=0$" "$log")" = 4 ] &&
  [ "$(grep -E "^lsp(\.[1-4]/4)? " "$log" | cut -d" " -f1 | tr "\n" " ")" = "lsp lsp.1/4 lsp.2/4 lsp.3/4 lsp.4/4 " ] &&
  grep -q "^gate: the times recorded" "$log" &&
  [ "$(grep -E "^lsp\.[0-9]+/[0-9]+ " "$landing/tests/gate-times.txt" | sort)" = "$recorded_pieces" ] &&
  [ "$(echo "$times_before" | grep -v -E "^(fold|lsp\.[1-4]/4) ")" = "$(grep -v -E "^(fold|lsp\.[1-4]/4) " "$landing/tests/gate-times.txt")" ]'
printf '%s\n' "fail u1" "kill u2" "sleep u3" "skip u4" > "$landing/tests/lsp/plant"
# Pieces whose end falls with every machine they get: the comparison still takes one machine a line.
sed -i -E 's/^(lsp\.[1-4]\/4) [0-9]+$/\1 600/' "$landing/tests/gate-times.txt"
git -C "$landing" add -A && git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m "the pieces' times; units that fail"
times_before=$(cat "$landing/tests/gate-times.txt")
suite_seconds=8 gate "$work/driver-7.log" "$(printf 'm1 free\nm2 free\nm3 free\nm4 free\nm5 free')" --only lsp,budget,runtime,sentinel --master-rev HEAD --record
code=$?
log=$work/driver-7.log
times_after=$(cat "$landing/tests/gate-times.txt")
git -C "$landing" reset -q --hard "$base"
check "driver: a failed, a killed, a timed-out and a skipping piece fail the suite and record nothing; three comparison lines claim three machines" "$log" eval '[ $code = 1 ] &&
  [ "$(grep -E "^[0-9:]+ comparison: m[1-5] m[1-5] m[1-5] prepared for budget runtime sentinel$" "$log" | wc -l)" = 1 ] &&
  [ "$(grep -c -E "^compare +m[1-5] .* ok +claim: waited " "$log")" = 3 ] &&
  row lsp "4 pieces" "$log" | grep -q " FAIL .*lsp: 4 pieces, 2 passed, 1 failed; piece 2/4: no summary; piece 3/4: no summary; pieces 1/4, 2/4, 3/4, 4/4 failed;" &&
  row "lsp\.1/4" "m[1-5]" "$log" | grep -q " FAIL .*summary: exit=1 " && row "lsp\.2/4" "m[1-5]" "$log" | grep -q " FAIL " &&
  row "lsp\.3/4" "m[1-5]" "$log" | grep -q " FAIL " &&
  row "lsp\.4/4" "m[1-5]" "$log" | grep -q " FAIL .*gate: a skip for want of what the machine should hold: skip u4" &&
  [ "$(grep -E "^(budget|runtime|sentinel) " "$log" | grep -c " ok ")" = 3 ] &&
  grep -q "^gate: no times recorded" "$log" && [ "$times_before" = "$times_after" ]'

fi
if piece_has driver-contract; then
piece_ran driver-contract
need_driver
base=$(git -C "$landing" rev-parse HEAD)
# The agent's contract: a comparison of the gate once sent the real run.sh an EMPTY command (a function started in the
# background reading its caller's local `ready`; tests/gate-coverage.sh holds that class), which the real script
# refused and the stand-in ran as nothing. The stand-ins hold the real agent's argument contract
# (tests/gate-agent/contract.txt): each refuses what the real script refuses, the usage lines the real ones, exit 2,
# on a claim of a pool of their own.
pool_dir=$work/contract-pool
rm -rf "${pool_dir:?}" && mkdir -p "$pool_dir" && echo "m1 free" > "$pool_dir/pool"
h=$(GATE_AGENT_ROOT=$pool_dir "$scripts/claim.sh" contract m1 2> /dev/null)
: > "$work/contract.log"
[ -n "$h" ] || echo "claim.sh: no handle" >> "$work/contract.log"
contract_says() {  # contract_says <exit> <text on stderr, or ""> <script> <arguments...>
  local want=$1 text=$2 script=$3 out code
  shift 3
  out=$(GATE_AGENT_ROOT=$pool_dir GATE_AGENT_TEQ=$TEQ "$scripts/$script" "$@" 2>&1 > /dev/null)
  code=$?
  [ $code = "$want" ] && { [ -z "$text" ] || [[ $out == *"$text"* ]]; } || echo "$script $*: exit $code, $out" >> "$work/contract.log"
}
contract_says 2 "usage: run.sh <agent>/<claim> <project> [-t seconds] '<command>'" run.sh "$h" teq -t 30 ""
contract_says 2 "run (stand-in): -t wants whole seconds, 1 to 340, here '0'" run.sh "$h" teq -t 0 true
contract_says 0 "" run.sh "$h" teq true
contract_says 2 "usage: sync.sh <agent>/<claim> <local dir>" sync.sh "$h" "$work/no-such-directory"
contract_says 2 "get (stand-in): a remote path with an empty, . or .. part" get.sh "$h" teq ../x "$work/x"
contract_says 2 "claim (stand-in): a task name may hold letters, digits and . _ - alone" claim.sh "bad name" m1
contract_says 2 "usage: release.sh <agent>/<claim> | <agent> --force [--stop]" release.sh ""
GATE_AGENT_ROOT=$pool_dir "$scripts/release.sh" "$h" > /dev/null 2>&1
check "contract: the stand-in agent refuses what the real one refuses (an empty command, -t 0, a directory not there, a path of .., a task name of a space, no handle), the usage lines contract.txt's and the rest in words of its own, and takes run.sh's -t as optional" "$work/contract.log" eval '[ ! -s "$work/contract.log" ]'
# The stop's scan (tests/support/stop_scan.sh, the text tests/gate.sh sends) on a claimed machine of the stand-in pool,
# its marker planted: this claim's own, a process under it alive (ended); another LIVE claim's (untouched, said so);
# a DEAD claim's, no process under it (nothing ended, no failure, at once); none (said so).
scan_text=$(grep -v '^#' tests/support/stop_scan.sh)
rm -rf "${pool_dir:?}" && mkdir -p "$pool_dir" && echo "m1 free" > "$pool_dir/pool"
h=$(GATE_AGENT_ROOT=$pool_dir "$scripts/claim.sh" contract m1 2> /dev/null)
marker_dir=$pool_dir/machines/m1/rw/teq/out/gate
: > "$work/stop-scan.log"
# the processes whose environment holds a marker, by /proc (never by $!, which a setsid that forks would make another's)
marked_by() { grep -l -s -z -x -F -e "REMOTE_RUN=$1" /proc/[0-9]*/environ 2> /dev/null | sed -n 's|^/proc/\([0-9]*\)/environ$|\1|p'; }
stop_case() {  # stop_case <name> <marker or -> <a process under it: live or none> <its fate: ended or alive or -> <text>
  local name=$1 marker=$2 proc=$3 fate=$4 text=$5 out code alive q
  mkdir -p "$marker_dir"
  if [ "$marker" = - ]; then rm -f "$marker_dir/remote-run"; else echo "$marker" > "$marker_dir/remote-run"; fi
  if [ "$proc" = live ]; then
    REMOTE_RUN=$marker setsid sleep 60 < /dev/null > /dev/null 2>&1 &
    for q in 1 2 3 4 5 6 7 8 9 10; do [ -n "$(marked_by "$marker")" ] && break; sleep 0.5; done
  fi
  out=$(GATE_AGENT_ROOT=$pool_dir GATE_AGENT_TEQ=$TEQ timeout 60 "$scripts/run.sh" "$h" teq -t 60 "$scan_text" 2>&1)
  code=$?
  alive=-
  if [ "$proc" = live ]; then
    if [ -n "$(marked_by "$marker")" ]; then alive=alive; else alive=ended; fi
    for q in $(marked_by "$marker"); do kill "$q" 2> /dev/null; done
  fi
  [ $code = 0 ] && [ "$alive" = "$fate" ] && [[ $out == *"$text"* ]] || echo "$name: exit $code, its process $alive, $fate wanted: $out" >> "$work/stop-scan.log"
}
stop_case "this claim's marker" "$h-77" live ended "scanned"
stop_case "another live claim's marker" "m1/another-claim-5" live alive "not of this claim: m1/another-claim-5"
stop_case "a dead claim's marker" "m1/an-earlier-claim-4" none - "not of this claim: m1/an-earlier-claim-4"
stop_case "a marker of this claim's name and more" "$h-77x" live alive "not of this claim: $h-77x"
stop_case "no marker" - none - "no marker"
GATE_AGENT_ROOT=$pool_dir "$scripts/release.sh" "$h" > /dev/null 2>&1
check "contract: a stopped gate ends its own claim's shard and nothing of another claim's, live or dead, nor a marker of none" "$work/stop-scan.log" eval '[ ! -s "$work/stop-scan.log" ]'
# The gate's start against a planted "real" agent (the stand-ins without their STAND-IN file): run.sh stating another
# form stops the gate before anything, exit 2, naming it; the same agent with its forms as contract.txt's is compared
# and the gate runs.
rm -rf "${work:?}/real-agent" && cp -R "$scripts" "$work/real-agent" && rm -f "$work/real-agent/STAND-IN"
sed -i 's/\[-t seconds\]/[-t secs]/' "$work/real-agent/run.sh"
remote_agent=$work/real-agent gate "$work/agent-form.log" "$(printf 'm%s free\n' 1 2)" --only fold --master-rev HEAD
code=$?
form_said="gate: $work/real-agent/run.sh's argument form is not tests/gate-agent/contract.txt's: 'usage: run.sh <agent>/<claim> <project> [-t secs] '<command>'' against 'usage: run.sh <agent>/<claim> <project> [-t seconds] '<command>''"
check "contract: a real agent whose run.sh states another argument form stops the gate at its start, exit 2, naming both lines" "$work/agent-form.log" eval '[ $code = 2 ] && [ "$(cat "$work/agent-form.log")" = "$form_said" ]'
cp "$scripts/run.sh" "$work/real-agent/run.sh"
# A contract that states no usage line compares nothing, which stops the gate as a difference does, never a pass.
grep -e '^#' -e '^$' "$landing/tests/gate-agent/contract.txt" > "$work/contract-empty" && cp "$work/contract-empty" "$landing/tests/gate-agent/contract.txt"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "a contract of no line"
remote_agent=$work/real-agent gate "$work/agent-none.log" "$(printf 'm%s free\n' 1 2)" --only fold --master-rev HEAD
code=$?
git -C "$landing" reset -q --hard "$base"
check "contract: a contract that states no usage line stops the gate at its start, exit 2, never a pass" "$work/agent-none.log" eval '[ $code = 2 ] &&
  [ "$(cat "$work/agent-none.log")" = "gate: tests/gate-agent/contract.txt states no usage line: the agent'"'"'s argument forms not compared" ]'
remote_agent=$work/real-agent gate "$work/agent-same.log" "$(printf 'm%s free\n' 1 2)" --only fold --master-rev HEAD
code=$?
check "contract: a real agent whose forms are contract.txt's is compared and the gate runs" "$work/agent-same.log" eval '[ $code = 0 ] &&
  ! grep -q -E "argument form|REMOTE_AGENT is the stand-in" "$work/agent-same.log" && row fold "m[12]" "$work/agent-same.log" | grep -q " ok "'
# The same agent, its claim.sh saying its usage in single quotes: what it SAYS is compared, and the gate runs.
sed -i "s#echo \"usage: claim.sh <task name> \[agent|auto\]\" >&2#echo 'usage: claim.sh <task name> [agent|auto]' >\&2#" "$work/real-agent/claim.sh"
grep -q "echo 'usage: claim.sh <task name> \[agent|auto\]' >&2" "$work/real-agent/claim.sh" || echo "the planted claim.sh holds no single-quoted usage" > "$work/agent-quoted.log"
remote_agent=$work/real-agent gate "$work/agent-quoted.log" "$(printf 'm%s free\n' 1 2)" --only fold --master-rev HEAD
code=$?
check "contract: a real agent saying its usage in other quotes is compared on what it says and the gate runs" "$work/agent-quoted.log" eval '[ $code = 0 ] &&
  ! grep -q -E "argument form|REMOTE_AGENT is the stand-in|holds no single-quoted" "$work/agent-quoted.log" && row fold "m[12]" "$work/agent-quoted.log" | grep -q " ok "'
timeout 60 python3 tests/support/agent_usage.py --self-test > "$work/agent-usage-self.log" 2>&1
usage_code=$?
check "contract: the usage reader's self-test exits 0, every quoting and every wrong contract counted" "$work/agent-usage-self.log" eval \
  '[ "$usage_code" = 0 ] && [[ $(tail -1 "$work/agent-usage-self.log") =~ ^agent_usage\ self-test:\ ([0-9]+)\ passed,\ 0\ failed$ ]] && [ "${BASH_REMATCH[1]}" -gt 0 ]'
# A gate stopped by TERM while a shard runs: before its claims go, each machine's shard is ended by its runner's
# marker, and the log says so; no process holds the marker after the driver has exited. Under the stand-in agent the
# start compares no argument form and says so by name.
printf '#!/bin/bash\nsleep 120\necho "fold: a stand-in of 120 s, 1 passed, 0 failed"\n' > "$landing/tests/fold.sh"
git -C "$landing" -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -a -m "a fold of 120 s"
gate "$work/stopped.log" "$(printf 'm%s free\n' 1 2)" --only fold --master-rev HEAD &
bg=$!
marked=
for i in $(seq 1 150); do
  for m in m1 m2; do
    mk=$(cat "$agent/machines/$m/rw/teq/out/gate/remote-run" 2> /dev/null)
    [ -n "$mk" ] && grep -l -s -z -x -F -e "REMOTE_RUN=$mk" /proc/[0-9]*/environ 2> /dev/null | grep -q . &&
      { marked=$mk; machine=$m; break 2; }
  done
  sleep 1
done
gate_pid=$(pgrep -f "tests/gat[e]\.sh $landing" | head -1)
[ -z "$gate_pid" ] || kill -TERM "$gate_pid"
wait "$bg"
code=$?
left=$([ -n "$marked" ] && grep -l -s -z -x -F -e "REMOTE_RUN=$marked" /proc/[0-9]*/environ 2> /dev/null | wc -l)
for q in $([ -n "$marked" ] && grep -l -s -z -x -F -e "REMOTE_RUN=$marked" /proc/[0-9]*/environ 2> /dev/null | sed -n 's|^/proc/\([0-9]*\)/environ$|\1|p'); do kill "$q" 2> /dev/null; done
git -C "$landing" reset -q --hard "$base"
check "contract: a gate stopped by TERM while a shard runs ends that shard by its marker before releasing, and says so" "$work/stopped.log" eval '[ -n "$marked" ] && [ -n "$gate_pid" ] &&
  [ "$left" = 0 ] && grep -q -E "^gate: stopped: ${machine}_[^:]*: [1-9][0-9]* process\(es\) of its shard ended, 0 left$" "$work/stopped.log"'
check "contract: under the stand-in agent the gate's start compares no argument form, and says so by name" "$work/stopped.log" \
  grep -q -x "gate: the agent's argument forms not compared with tests/gate-agent/contract.txt: REMOTE_AGENT is the stand-in" "$work/stopped.log"
fi
if piece_has board; then
piece_ran board
# The conformance board's judge (tests/board/dotty.py): what it says of a neg or warn test is one function of the
# test's sources, teq's records and the row's oracle (neg_or_warn), held here over made-up ones. No compiler runs but
# teq once, on a deprecated call, for the summary it prints of the warnings a flag leaves out.
mkdir -p "$work/board-teq"
printf 'object A:\n  @deprecated("no", "1.0") def f = 1\n  val x = f\n' > "$work/board-teq/a.scala"
TEQ_CACHE_DIR="$work/board-teq/cache" timeout 120 "$TEQ" compiler check "$work/board-teq/a.scala" --diagnostics "$work/board-teq/records" > "$work/board-teq/printed" 2>&1
python3 -B - "$work/board" "$work/board-teq/printed" "$work/board-teq/records" > "$work/board.log" 2>&1 <<'PY'
import json, os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "tests/board")
import dotty as D
import rows as ROWS
root, teq_line, teq_records = sys.argv[1:]
os.makedirs(os.path.join(root, "tests", "neg"))
os.makedirs(os.path.join(root, "tests", "warn"))
ctx = D.Ctx()
ctx.root, ctx.group_args = root, {}
E = "Found:    (\"\" : String)\nRequired: Int"


def several(kind, name, files, flags=()):
    """A made-up test of a made-up row: sources of the corpus `root`, with the marks their texts carry."""
    paths = [os.path.join(root, "tests", kind, f) for f, _ in files]
    for path, (_, text) in zip(paths, files):
        with open(path, "w") as fh:
            fh.write(text)
    return D.Test(ROWS.Row(kind, kind, kind, "made up", list(flags), []), name, [paths], [paths[0][:-len(".scala")]])


def test(kind, name, text, flags=()):
    return several(kind, name, [(name, text)], flags)


def scalac(severity, line, column, message, file="a.scala", **more):
    return dict({"severity": severity, "file": file, "line": line, "column": column, "id": None, "message": message.split("\n")}, **more)


def teq(severity, line, col, message, file="a.scala", kind="neg", **more):
    return dict({"severity": severity, "file": os.path.join(root, "tests", kind, file), "line": line, "col": col, "message": message}, **more)


def loose(severity, message, **more):
    return dict({"severity": severity, "message": message}, **more)


def oracle(t, diagnostics, **entry):
    """The row's oracle as a file of the tool's form, read back by the judge's own loader: one entry, of `t`."""
    e = dict({"row": t.row.name, "test": t.name, "digest": D.digest(root, t.files), "valid": True, "stable": True, "diagnostics": diagnostics}, **entry)
    path = os.path.join(root, "oracle.jsonl")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps({"head": True, "scalac": D.SCALAC, "corpus": D.TAG_COMMIT}) + "\n" + json.dumps({k: v for k, v in e.items() if v is not None}) + "\n")
    return D.load_oracle(path, t.row.name)


def said(name, got, verdict, line):
    ok = got[0] == verdict and (got[1] == line if not line.endswith("...") else got[1].startswith(line[:-3]))
    print(("ok\t" + name) if ok else f"FAIL\t{name}: wanted {(verdict, line)}, the judge said {got}")


def judged(name, t, entry, records, verdict, line="", outcome="errors", built="", then=None, **more):
    """One scenario: the test, scalac's diagnostics as its entry (None: no entry), teq's records, and what the
    judge must say. `built`: the first line of teq's failed build; `then`: done once the entry is made."""
    ctx.oracle = oracle(t, entry, **more) if entry is not None else {}
    if then:
        then()
    said(name, D.neg_or_warn(ctx, t, outcome, built, records), verdict, line)


neg = test("neg", "a.scala", "object A:\n  val x: Int = \"\"  // error\n  val y: Int = \"\"  // error\n")
s2, s3 = scalac("error", 2, 16, E), scalac("error", 3, 16, E)
t2, t3 = teq("error", 2, 16, E), teq("error", 3, 16, E)
HOLD = "the marks hold; scalac's diagnostics are not compared: "
SHOWN = "error a.scala:2:16 Found:    (\"\" : String)"
judged("teq's diagnostics equal to scalac's pass", neg, [s2, s3], [t2, t3], "pass")
judged("one word of a message fails", neg, [s2, s3], [teq("error", 2, 16, E.replace("String", "Text")), t3], "fail",
       f"check: diagnostic 1 of 2: scalac's is {SHOWN}; teq's is {SHOWN.replace('String', 'Text')}")
judged("a later line of a message fails, the line named", neg, [s2, s3], [t2, teq("error", 3, 16, E.replace("Int", "Long"))], "fail",
       "check: diagnostic 2 of 2: error a.scala:3:16, line 2 of the message: scalac's is Required: Int; teq's is Required: Long")
judged("a message that ends early fails at scalac's next line that is not blank", neg, [scalac("error", 2, 16, E + "\n\nlonger"), s3], [t2, t3], "fail",
       "check: diagnostic 1 of 2: error a.scala:2:16, line 4 of the message: scalac's is longer; teq's is nothing")
judged("a column fails", neg, [s2, s3], [t2, teq("error", 3, 17, E)], "fail",
       f"check: diagnostic 2 of 2: scalac's is {SHOWN.replace(':2:', ':3:')}; teq's is {SHOWN.replace(':2:16', ':3:17')}")
judged("a diagnostic more fails", neg, [s2, s3], [t2, t3, teq("warning", 1, 8, "unused")], "fail",
       "check: diagnostic 3 of 2: scalac's is nothing; teq's is warning a.scala:1:8 unused")
judged("a diagnostic fewer fails", neg, [s2, s3, scalac("warning", 1, 8, "unused")], [t2, t3], "fail",
       "check: diagnostic 3 of 3: scalac's is warning a.scala:1:8 unused; teq's is nothing")
judged("another order fails", neg, [s2, s3], [t3, t2], "fail",
       f"check: diagnostic 1 of 2: scalac's is {SHOWN}; teq's is {SHOWN.replace(':2:', ':3:')}")
judged("a severity fails", neg, [s2, s3, scalac("migration warning", 1, 8, "old")], [t2, t3, teq("warning", 1, 8, "old")], "fail",
       "check: diagnostic 3 of 3: scalac's is migration warning a.scala:1:8 old; teq's is warning a.scala:1:8 old")
# no answer: `marks` where the marks hold, a failure where they do not, never a pass
for name, entry, more, why in [
        ("no entry", None, {}, "the oracle has no entry for the test"),
        ("an entry of another digest", [s2, s3], {"digest": "0" * 64}, "the oracle's entry was made from other sources than the test's"),
        ("an entry without a digest", [s2, s3], {"digest": None}, "the oracle's entry was made from other sources than the test's"),
        ("an entry that is not valid", [s2, s3], {"valid": False, "why": "the run threw"}, "scalac's capture of the test did not complete (the run threw)"),
        ("an entry that is not stable", [s2, s3], {"stable": False}, "scalac's answer differs from run to run"),
        ("an entry that does not say it is stable", [s2, s3], {"stable": None}, "scalac's answer was not held to a second capture"),
        ("an entry that does not say it is valid", [s2, s3], {"valid": None}, "scalac's capture of the test did not complete")]:
    judged(name + " is marks where the marks hold", neg, entry, [t2, t3], "marks", HOLD + why, **more)
    judged(name + " is a failure where the marks fail", neg, entry, [t2], "fail", "marks: 1 errors where 2 are marked", **more)
judged("equal diagnostics fail where the marks fail", neg, [s2], [t2], "fail", "marks: 1 errors where 2 are marked")
# rule 3: the diagnostics without a place
werr = test("neg", "w.scala", "object W:\n  def f = 1  // warn\n// nopos-error\n")
sw, tw = scalac("warning", 2, 7, "pure", "w.scala"), teq("warning", 2, 7, "pure", "w.scala")
s_werror, t_werror = scalac("error", None, None, D.WERROR, None), loose("error", D.WERROR, werror=True)
SUM = "there %s; re-run with %s for details"
s_sum, t_sum = scalac("warning", None, None, SUM % ("was 1 deprecation warning", "-deprecation"), None), loose("warning", SUM % ("was 1 deprecation warning", "--deprecation"))
judged("the -Werror line on both sides passes", werr, [sw, s_werror], [tw, t_werror], "pass")
judged("the -Werror line on scalac's side alone stands for no diagnostic of teq's", werr, [sw, s_werror], [tw, loose("error", "another")], "fail",
       "check: diagnostic 2 of 1: scalac's is nothing; teq's is error without a place: another")
judged("the -Werror line on teq's side alone stands for no diagnostic of scalac's", werr, [sw, scalac("error", None, None, "Cyclic macro dependencies", None)], [tw, t_werror], "fail",
       "check: diagnostic 2 of 2: scalac's is error without a place: Cyclic macro dependencies; teq's is nothing")
judged("a summary on both sides passes, each compiler's flag in it", neg, [s2, s3, s_sum], [t2, t3, t_sum], "pass")
judged("a summary of another count fails", neg, [s2, s3, s_sum], [t2, t3, loose("warning", SUM % ("were 2 deprecation warnings", "--deprecation"))], "fail",
       "check: diagnostic 3 of 3: scalac's is warning without a place: there was 1 deprecation warning; re-run with -deprecation for details; "
       "teq's is warning without a place: there were 2 deprecation warnings; re-run with --deprecation for details")
judged("a summary of another kind fails", neg, [s2, s3, s_sum], [t2, t3, loose("warning", SUM % ("was 1 feature warning", "--feature"))], "fail", "check: diagnostic 3 of 3: scalac's is warning without a place: there was 1 deprecation...")
judged("a summary on scalac's side alone fails", neg, [s2, s3, s_sum], [t2, t3], "fail",
       "check: diagnostic 3 of 3: scalac's is warning without a place: there was 1 deprecation warning; re-run with -deprecation for details; teq's is nothing")
judged("a summary on teq's side alone fails", neg, [s2, s3], [t2, t3, t_sum], "fail",
       "check: diagnostic 3 of 2: scalac's is nothing; teq's is warning without a place: there was 1 deprecation warning; re-run with --deprecation for details")
judged("a summary before the diagnostics it follows on the other side fails", neg, [s2, s_sum, s3], [t2, t3, t_sum], "fail", "check: diagnostic 2 of 3: scalac's is warning without a place: there was 1...")
judged("another diagnostic without a place is compared whole: equal passes", werr, [sw, scalac("error", None, None, "Cyclic macro dependencies in tests/neg/w.scala.\n\nTo fix this", None)],
       [tw, loose("error", f"Cyclic macro dependencies in {root}/tests/neg/w.scala.\n\nTo fix this")], "pass")
judged("another diagnostic without a place is compared whole: a line of it fails", werr, [sw, scalac("error", None, None, "Cyclic macro dependencies\n\nTo fix this", None)],
       [tw, loose("error", "Cyclic macro dependencies\n\nTo mend this")], "fail",
       "check: diagnostic 2 of 2: error without a place, line 3 of the message: scalac's is To fix this; teq's is To mend this")
judged("an info on either side changes nothing", neg, [scalac("info", None, None, "[log genBCode] a", None), s2, scalac("info", 2, 3, "noted"), s3],
       [t2, t3, teq("info", 3, 3, "a macro says"), loose("info", "and more")], "pass")
judged("the record of a build's outcome is no diagnostic", neg, [s2, s3], [t2, t3, {"severity": "outcome", "ok": False, "errors": 2}], "pass")
judged("a record of a severity the judge does not know is compared", neg, [s2, s3], [t2, t3, loose("failure", "crash")], "fail",
       "check: diagnostic 3 of 2: scalac's is nothing; teq's is failure without a place: crash")
# a box the reader did not read
blind = scalac("error", 2, 0, "", reader="blind", at=[2, 16])
blind["message"] = []
judged("a box the reader did not read is marks where all it read is equal: the reader cannot decide", neg, [blind, s3], [t2, t3], "marks", D.UNDECIDED % 1)
judged("a box the reader did not read is no excuse: a read one that differs fails", neg, [blind, s3], [t2, teq("error", 3, 17, E)], "fail",
       f"check: diagnostic 2 of 2: scalac's is {SHOWN.replace(':2:', ':3:')}; teq's is {SHOWN.replace(':2:16', ':3:17')}")
judged("a box the reader did not read is held to its line", neg, [blind, s3], [t3, t2], "fail",
       f"check: diagnostic 1 of 2: scalac's is error a.scala:2, a box the reader does not read; teq's is {SHOWN.replace(':2:', ':3:')}")
judged("a box the reader did not read is a failure where the marks fail", neg, [blind, s3], [t2], "fail", "marks: 1 errors where 2 are marked")
judged("a box read as two is one the reader did not read", neg, [dict(s2, message=[], reader="read 2 boxes in this rendering"), s3], [t2, t3], "marks", D.UNDECIDED % 1)
judged("the unread box named is the first of them", neg, [s2, dict(blind, line=3, at=[3, 16])], [t2, t3], "marks",
       "the marks hold; the reader cannot decide: teq's diagnostics equal all it reads of scalac's, and scalac's diagnostic 2 is a box it does not read")
# what is no part of a message
judged("an identity hash is masked on both sides", neg, [scalac("error", 2, 16, "MatchError: ExprImpl@<hash> (of class ExprImpl)"), scalac("error", 3, 16, "E$$anon$1@44bf653d")],
       [teq("error", 2, 16, "MatchError: ExprImpl@1562d7e8 (of class ExprImpl)"), teq("error", 3, 16, "E$$anon$1@1f66")], "pass")
judged("the mask takes no word that is no hash", neg, [scalac("error", 2, 16, "case x@abc"), s3], [teq("error", 2, 16, "case x@abz"), t3], "fail",
       "check: diagnostic 1 of 2: scalac's is error a.scala:2:16 case x@<hash>; teq's is error a.scala:2:16 case x@abz")
judged("a colour sequence is no part of a message", neg, [scalac("error", 2, 16, "expression expected but \x1b[31meof\x1b[0m found"), s3], [teq("error", 2, 16, "expression expected but eof found"), t3], "pass")
judged("a colour sequence is no part of teq's message either", neg, [scalac("error", 2, 16, "expression expected but eof found"), s3], [teq("error", 2, 16, "expression expected but \x1b[31meof\x1b[0m found"), t3], "pass")
judged("the corpus' path in teq's message is scalac's path from the corpus", neg, [scalac("error", 2, 16, "x is already defined as method x in tests/neg/a.scala"), s3],
       [teq("error", 2, 16, f"x is already defined as method x in {root}/tests/neg/a.scala"), t3], "pass")
judged("another path in teq's message stays", neg, [scalac("error", 2, 16, "x is already defined as method x in tests/neg/a.scala"), s3],
       [teq("error", 2, 16, "x is already defined as method x in /elsewhere/tests/neg/a.scala"), t3], "fail", "check: diagnostic 1 of 2: scalac's is error a.scala:2:16 x is already defined as method x in tests/neg/a.scala; teq's is ...")
# each rule once more by a test that only its breaking passes
one = test("neg", "c.scala", "object C:\n  val x: Int = \"\"  // error\n")
sc, tc = scalac("error", 2, 16, E, "c.scala"), teq("error", 2, 16, E, "c.scala")
C = SHOWN.replace("a.scala", "c.scala")
two = several("neg", "two", [("p.scala", "object P:\n  val x: Int = \"\"  // error\n"), ("q.scala", "object Q:\n  val x: Int = \"\"  // error\n")])
sp, sq = scalac("error", 2, 16, E, "p.scala"), scalac("error", 2, 16, E, "q.scala")
tp, tq = teq("error", 2, 16, E, "p.scala"), teq("error", 2, 16, E, "q.scala")
judged("the same diagnostic in another file of the test fails", two, [sp, sq], [tq, tp], "fail",
       f"check: diagnostic 1 of 2: scalac's is {SHOWN.replace('a.scala', 'p.scala')}; teq's is {SHOWN.replace('a.scala', 'q.scala')}")
judged("a line of teq's past the end of scalac's message fails", one, [sc], [teq("error", 2, 16, E + "\n  inlined from c.scala:1", "c.scala")], "fail",
       "check: diagnostic 1 of 1: error c.scala:2:16, line 3 of the message: scalac's is nothing; teq's is inlined from c.scala:1")
judged("white space inside a line of a message is compared", one, [sc], [teq("error", 2, 16, E.replace("Found:    ", "Found: "), "c.scala")], "fail",
       f"check: diagnostic 1 of 1: scalac's is {C}; teq's is {C.replace('Found:    ', 'Found: ')}")
judged("a full stop at a line's end is compared", one, [scalac("error", 2, 16, "No given instance of type Foo[String] was found", "c.scala")],
       [teq("error", 2, 16, "No given instance of type Foo[String] was found.", "c.scala")], "fail",
       "check: diagnostic 1 of 1: scalac's is error c.scala:2:16 No given instance of type Foo[String] was found; teq's is error c.scala:2:16 No given instance of type Foo[String] was found.")
judged("a letter's case is compared", one, [scalac("error", 2, 16, "Not found: infer", "c.scala")], [teq("error", 2, 16, "not found: infer", "c.scala")], "fail",
       "check: diagnostic 1 of 1: scalac's is error c.scala:2:16 Not found: infer; teq's is error c.scala:2:16 not found: infer")
judged("a column of 0 that the reader read is a column", one, [scalac("error", 2, 0, E, "c.scala")], [tc], "fail", f"check: diagnostic 1 of 1: scalac's is {C.replace(':2:16', ':2:0')}; teq's is {C}")
judged("a message of no line that the reader read is a message", one, [dict(sc, message=[])], [tc], "fail", f"check: diagnostic 1 of 1: scalac's is error c.scala:2:16 ; teq's is {C}")
judged("`@` and hex digits after no word character are no hash", one, [scalac("error", 2, 16, "annotation @abc is unknown", "c.scala")], [teq("error", 2, 16, "annotation @abd is unknown", "c.scala")], "fail",
       "check: diagnostic 1 of 1: scalac's is error c.scala:2:16 annotation @abc is unknown; teq's is error c.scala:2:16 annotation @abd is unknown")
judged("nine hex digits after `@` are no hash", one, [scalac("error", 2, 16, "x@123456789", "c.scala")], [teq("error", 2, 16, "x@223456789", "c.scala")], "fail",
       "check: diagnostic 1 of 1: scalac's is error c.scala:2:16 x@123456789; teq's is error c.scala:2:16 x@223456789")
judged("scalac's diagnostic of a severity the judge does not know is compared", one, [sc, scalac("failure", None, None, "crash", None)], [tc], "fail",
       "check: diagnostic 2 of 2: scalac's is failure without a place: crash; teq's is nothing")
judged("a path beside the corpus in teq's message stays", one, [scalac("error", 2, 16, "x is already defined as method x in other/tests/neg/c.scala", "c.scala")],
       [teq("error", 2, 16, f"x is already defined as method x in {os.path.dirname(root)}/other/tests/neg/c.scala", "c.scala")], "fail",
       "check: diagnostic 1 of 1: scalac's is error c.scala:2:16 x is already defined as method x in other/tests/neg/c.scala; teq's is ...")
judged("an error with a place whose words are the -Werror line's is compared", one, [scalac("error", 2, 7, D.WERROR, "c.scala"), scalac("error", 2, 16, "x", "c.scala")], [teq("error", 2, 16, "x", "c.scala")], "fail",
       "check: diagnostic 1 of 2: scalac's is error c.scala:2:7 No warnings can be incurred under -Werror; teq's is error c.scala:2:16 x")
judged("an error that only begins as the -Werror line is compared", werr, [sw, scalac("error", None, None, D.WERROR + "\nand more", None)], [tw, t_werror], "fail",
       "check: diagnostic 2 of 2: scalac's is error without a place: No warnings can be incurred under -Werror; teq's is nothing")
judged("a summary's words as an error are compared whole", werr, [sw, scalac("error", None, None, SUM % ("was 1 deprecation warning", "-deprecation"), None)],
       [tw, loose("error", SUM % ("was 1 deprecation warning", "--deprecation"))], "fail",
       "check: diagnostic 2 of 2: scalac's is error without a place: there was 1 deprecation warning; re-run with -deprecation for details; "
       "teq's is error without a place: there was 1 deprecation warning; re-run with --deprecation for details")
noline = test("neg", "l.scala", "object L:\n  val x = 1\n// nopos-error\n")
judged("a line is compared where one side has none", noline, [scalac("error", 2, 7, "M", "l.scala")], [{"severity": "error", "file": noline.files[0], "col": 7, "message": "M"}], "fail",
       "check: diagnostic 1 of 1: scalac's is error l.scala:2:7 M; teq's is error l.scala:0:7 M")
judged("a box the reader did not read is held to its file", two, [dict(sp, column=0, message=[], reader="blind", at=[2, 16]), dict(sq, column=0, message=[], reader="blind", at=[2, 16])], [tq, tp], "fail",
       f"check: diagnostic 1 of 2: scalac's is error p.scala:2, a box the reader does not read; teq's is {SHOWN.replace('a.scala', 'q.scala')}")
fewer = test("neg", "f.scala", "object F:\n  val x: Int = \"\"  // error\n  def f = 1\n")
judged("a box the reader did not read against no diagnostic of teq's fails", fewer,
       [scalac("error", 2, 16, E, "f.scala"), dict(scalac("warning", 3, 0, "", "f.scala"), message=[], reader="blind", at=[3, 7])], [teq("error", 2, 16, E, "f.scala")], "fail",
       "check: diagnostic 2 of 2: scalac's is warning f.scala:3, a box the reader does not read; teq's is nothing")
# the entry's digest is of every file's bytes


def rewritten(path, text):
    def write():
        with open(path, "w") as fh:
            fh.write(text)
    return write


judged("an entry of the test before a byte of it changed is no answer", one, [sc], [tc], "marks", HOLD + "the oracle's entry was made from other sources than the test's",
       then=rewritten(one.files[0], "object D:\n  val x: Int = \"\"  // error\n"))
judged("an entry of the test before its second file changed is no answer", two, [sp, sq], [tp, tq], "marks", HOLD + "the oracle's entry was made from other sources than the test's",
       then=rewritten(two.files[1], "object R:\n  val x: Int = \"\"  // error\n"))
# a warn test, and the option whose warnings teq does not give
warn = test("warn", "b.scala", "object B:\n  def f = 1  // warn\n")
sb, tb = scalac("warning", 2, 7, "pure", "b.scala"), dict(tw, file=os.path.join(root, "tests", "warn", "b.scala"))
judged("a warn test's warnings equal to scalac's pass", warn, [sb], [tb], "pass", outcome="ok")
judged("a warn test's warning in other words fails", warn, [sb], [dict(tb, message="impure")], "fail",
       "check: diagnostic 1 of 1: scalac's is warning b.scala:2:7 pure; teq's is warning b.scala:2:7 impure", outcome="ok")
none = test("warn", "c.scala", "object C\n")
judged("a test without a mark passes on no diagnostic on either side", none, [], [], "pass", outcome="ok")
judged("a test without a mark and without an entry is marks", none, None, [], "marks", HOLD + "the oracle has no entry for the test", outcome="ok")
wb = test("warn", "g.scala", "object G:\n  def f = 1  // warn\n  def g = 2\n")
judged("a box the reader did not read is held to its severity", wb, [dict(scalac("warning", 2, 0, "", "g.scala"), message=[], reader="blind", at=[2, 3])],
       [teq("migration warning", 2, 3, "x", "g.scala", "warn")], "fail",
       "check: diagnostic 1 of 1: scalac's is warning g.scala:2, a box the reader does not read; teq's is migration warning g.scala:2:3 x", outcome="ok")
judged("a migration warning of teq's is no warning of scalac's", warn, [dict(sb, message=["old"])], [dict(tb, severity="migration warning", message="old")], "fail",
       "check: diagnostic 1 of 1: scalac's is warning b.scala:2:7 old; teq's is migration warning b.scala:2:7 old", outcome="ok")
judged("an entry without a diagnostic is held to teq's: a warning of teq's fails", warn, [], [tb], "fail",
       "check: diagnostic 1 of 0: scalac's is nothing; teq's is warning b.scala:2:7 pure", outcome="ok")
nopos = test("warn", "h.scala", "object H\n// nopos-warn\n")
judged("a warning without a place that is no summary is compared whole", nopos, [scalac("warning", None, None, "bad option '-Yno-experimental' was ignored", None)],
       [loose("warning", "Option -source was updated")], "fail",
       "check: diagnostic 1 of 1: scalac's is warning without a place: bad option '-Yno-experimental' was ignored; teq's is warning without a place: Option -source was updated", outcome="ok")
judged("a migration warning without a place is no warning of scalac's without one", nopos, [scalac("warning", None, None, "bad option '-Yno-experimental' was ignored", None)],
       [loose("migration warning", "bad option '-Yno-experimental' was ignored")], "fail",
       "check: diagnostic 1 of 1: scalac's is warning without a place: bad option '-Yno-experimental' was ignored; "
       "teq's is migration warning without a place: bad option '-Yno-experimental' was ignored", outcome="ok")
judged("a warning without a place whose first line alone is a summary is compared whole", nopos, [scalac("warning", None, None, SUM % ("was 1 feature warning", "-feature") + "\nand this", None)],
       [loose("warning", SUM % ("was 1 feature warning", "--feature") + "\nand that")], "fail",
       "check: diagnostic 1 of 1: scalac's is warning without a place: there was 1 feature warning; re-run with -feature for details; "
       "teq's is warning without a place: there was 1 feature warning; re-run with --feature for details", outcome="ok")
judged("a warn test whose build failed without an error record fails", none, [], [], "fail", "marks: an error where warnings are marked: teq: exit 3", outcome="errors", built="teq: exit 3")
unperformed = test("warn", "d.scala", "object D\n", ["-Wsafe-init"])
judged("a test without a mark under an option teq does not perform fails, both sides silent", unperformed, [], [], "fail",
       "option: -Wsafe-init (a check teq does not perform: no warning says nothing)", outcome="ok")
with open(os.path.join(root, "tests", "warn", "d.check"), "w") as fh:
    fh.write("")
judged("and fails so with a .check beside it", unperformed, [], [], "fail", "option: -Wsafe-init (a check teq does not perform: no warning says nothing)", outcome="ok")
marked = test("warn", "e.scala", "object E:\n  def f = 1  // warn\n", ["-Wsafe-init"])
judged("a marked test under such an option is held to scalac's", marked, [dict(sb, file="e.scala")], [dict(tb, file=os.path.join(root, "tests", "warn", "e.scala"))], "pass", outcome="ok")
judged("a test without a mark under such an option fails before the oracle is asked: without an entry too", unperformed, None, [], "fail",
       "option: -Wsafe-init (a check teq does not perform: no warning says nothing)", outcome="ok")
# an oracle that is not this board's ends the run
entry = json.dumps({"row": "neg", "test": "a.scala", "digest": "", "valid": True, "stable": True, "diagnostics": []})
for name, text in [
        ("of another corpus commit", json.dumps({"head": True, "scalac": D.SCALAC, "corpus": "0" * 40}) + "\n" + entry),
        ("of another scalac", json.dumps({"head": True, "scalac": "3.10.0", "corpus": D.TAG_COMMIT}) + "\n" + entry),
        ("without a head line", entry),
        ("that is empty", ""),
        ("holding a test twice", json.dumps({"head": True, "scalac": D.SCALAC, "corpus": D.TAG_COMMIT}) + "\n" + entry + "\n" + entry),
        ("holding another row's entry", json.dumps({"head": True, "scalac": D.SCALAC, "corpus": D.TAG_COMMIT}) + "\n" + entry.replace('"neg"', '"warn"')),
        ("holding a line that is no entry", json.dumps({"head": True, "scalac": D.SCALAC, "corpus": D.TAG_COMMIT}) + "\n{\"row\": \"neg\"")]:
    path = os.path.join(root, "bad.jsonl")
    with open(path, "w") as fh:
        fh.write(text + "\n" if text else "")
    try:
        D.load_oracle(path, "neg")
        ended = None
    except SystemExit as e:
        ended = e.code
    print(("ok\t" if ended == 2 else "FAIL\t") + f"an oracle {name} ends the run" + ("" if ended == 2 else f": it was read ({ended})"))
print(("ok\t" if D.load_oracle(os.path.join(root, "none.jsonl"), "neg") == {} else "FAIL\t") + "a row without an oracle has no entry")
# the summary teq itself prints, as the judge reads it
with open(teq_line) as fh:
    printed = [l.rstrip("\n") for l in fh if l.startswith("warning: there ")]
with open(teq_records) as fh:
    records = [json.loads(l) for l in fh if l.startswith("{")]
theirs = D.teq_sequence(root, records)
ours = D.scalac_sequence({"diagnostics": [scalac("warning", None, None, SUM % ("was 1 deprecation warning", "-deprecation"), None)]})
ok = (len(printed) == 1 and D.SUMMARY_COUNT.match(printed[0][len("warning: "):]) and len(theirs) == 1 and theirs[0][0][4] == ("a summary", 1, "deprecation")
      and theirs[0][0] == ours[0][0])
print(("ok\t" if ok else "FAIL\t") + "the summary teq prints is one by the judge's pattern, equal to scalac's of that count and kind" + ("" if ok else f": printed {printed}, read {theirs}"))
# the line a suite reads a program's output without (tests/support/jars.sh, SUMMARY) is that printed line whole; the
# judge's pattern is its sentence, as either compiler's message has it
ok = len(printed) == 1 and bool(D.BUILD_SUMMARY.match(printed[0])) and not D.BUILD_SUMMARY.match(SUM % ("was 1 deprecation warning", "-deprecation"))
print(("ok\t" if ok else "FAIL\t") + "the summary teq prints is the build's line of tests/support/jars.sh, which scalac's message is not" + ("" if ok else f": printed {printed}"))

# scalac's -Werror error, of which teq keeps no record: the runner's record of it, by teq run as a test's groups are
# (the lean std): once a compilation that warned under --werror, an error beside the warning or not. Beside an error
# the warning is one scalac's typer tells too (a pure expression as a statement, an implicit conversion's feature)
ctx.teq, ctx.teq_env, ctx.cache, ctx.other_platform = os.environ["TEQ"], {}, os.path.join(root, "teq-cache"), lambda t: set()
SEALED = "sealed trait T%s\ncase object P%s extends T%s\ncase object Q%s extends T%s\n"
MATCH = "  def %s(t: T%s) = t match\n    case P%s => 1\n"


def sealed(n=""):
    return SEALED % (n, n, n, n, n)


def match(name="g", n=""):
    return MATCH % (name, n, n)


def compiled(t):
    scratch = os.path.join(root, "scratch", t.name)
    os.makedirs(scratch, exist_ok=True)
    outcome, line, diags, _ = D.compile_groups(ctx, t, scratch, "check", "check")
    return outcome, line, [d for d in diags if d.get("severity") != "outcome"]


def told(diags):
    return ["the -Werror record" if d.get("werror") else d.get("severity") for d in diags]


def same(name, got, want):
    print(("ok\t" + name) if got == want else f"FAIL\t{name}: wanted {want}, got {got}")


def as_scalac(diags):
    """teq's own records as an entry's diagnostics: the marks are what these scenarios ask, not the words."""
    return [scalac("error", None, None, D.WERROR, None) if d.get("werror") else
            scalac(d["severity"], d.get("line"), d.get("col"), d["message"], os.path.basename(d["file"]) if d.get("file") else None) for d in diags]


RECORD = "the -Werror record"
PURE = "  def f: Unit =\n    1\n    ()\n"
both = test("neg", "wb.scala", "object WB:\n  val x: Int = \"\"  // error\n" + PURE + "// nopos-error\n", ["-Werror"])
outcome, line, diags = compiled(both)
same("an error and a warning under --werror: the -Werror record is added, once, after them", told(diags), ["error", "warning", RECORD])
judged("a test marking its error and the -Werror error holds its marks where teq told an error and a warning", both, as_scalac(diags), diags, "pass", outcome=outcome, built=line)
judged("without the record such a test is one error short", both, as_scalac(diags), [d for d in diags if not d.get("werror")], "fail", "marks: 1 errors where 2 are marked", outcome=outcome, built=line)
alone = test("neg", "we.scala", "object WE:\n  val x: Int = \"\"  // error\n", ["-Werror"])
outcome, line, diags = compiled(alone)
same("an error alone under --werror: no record is added", told(diags), ["error"])
judged("a test marking its one error holds its marks under --werror", alone, as_scalac(diags), diags, "pass", outcome=outcome, built=line)
warned = test("neg", "ww.scala", sealed() + "object WW:\n" + match() + "// nopos-error\n", ["-Werror"])
outcome, line, diags = compiled(warned)
same("a warning alone under --werror: the record is added, the build failed by it", (outcome, told(diags)), ("errors", ["warning", RECORD]))
judged("a test marking the -Werror error alone holds its marks where teq warned", warned, as_scalac(diags), diags, "pass", outcome=outcome, built=line)
summed = test("neg", "ws.scala", "object WS:\n  val x: Int = \"\"  // error\n  implicit def conv(n: Int): String = n.toString\n// nopos-error\n", ["-Werror"])
outcome, line, diags = compiled(summed)
same("an error and a summary of unprinted warnings under --werror: the record is added", told(diags), ["error", "warning", RECORD])
os.makedirs(os.path.join(root, "tests", "neg", "wg"))
parts = [os.path.join(root, "tests", "neg", "wg", f) for f in ("A_1.scala", "B_2.scala")]
with open(parts[0], "w") as fh:
    fh.write(sealed(1) + "object A1:\n" + match("g", 1) + match("h", 1))
with open(parts[1], "w") as fh:
    fh.write(sealed(2) + "object B2:\n" + match("g", 2))
groups = D.Test(ROWS.Row("neg", "neg", "neg", "made up", ["-Werror"], []), "wg", [[parts[0]], [parts[1]]], [os.path.dirname(parts[0])])
outcome, line, diags = compiled(groups)
same("two groups under --werror, the first with two warnings: one record a compilation", told(diags), ["warning", "warning", RECORD, "warning", RECORD])
os.makedirs(os.path.join(root, "tests", "neg", "wh"))
parts = [os.path.join(root, "tests", "neg", "wh", f) for f in ("A_1.scala", "B_2.scala")]
with open(parts[0], "w") as fh:
    fh.write(sealed(1) + "object A1:\n" + match("g", 1))
with open(parts[1], "w") as fh:
    fh.write("object B2:\n  val x: Int = \"\"  // error\n// nopos-error\n")
halves = D.Test(ROWS.Row("neg", "neg", "neg", "made up", ["-Werror"], []), "wh", [[parts[0]], [parts[1]]], [os.path.dirname(parts[0])])
outcome, line, diags = compiled(halves)
same("two groups under --werror, the first warns and the second tells an error alone: one record, the first compilation's", told(diags), ["warning", RECORD, "error"])
judged("a test of two groups marking its error and the one -Werror error holds its marks", halves, as_scalac(diags), diags, "pass", outcome=outcome, built=line)
# a teq whose --werror fails no build (the binary, the flag taken out of its arguments): the record is of a build
# that failed, never an error teq did not tell
import shlex
stand_in = os.path.join(root, "teq-without-werror")
with open(stand_in, "w") as fh:
    fh.write('#!/bin/bash\nargs=()\nfor a in "$@"; do [ "$a" = "--werror" ] || args+=("$a"); done\nexec ' + shlex.quote(os.environ["TEQ"]) + ' "${args[@]}"\n')
os.chmod(stand_in, 0o755)
with_record = as_scalac(compiled(warned)[2])
ctx.teq = stand_in
outcome, line, diags = compiled(warned)
ctx.teq = os.environ["TEQ"]
same("a teq that warns under --werror and fails no build gets no record", (outcome, told(diags)), ("ok", ["warning"]))
judged("a test marking the -Werror error fails where teq's build did not fail", warned, with_record, diags, "fail", "marks: no error where 1 are marked", outcome=outcome, built=line)
plain = test("warn", "wn.scala", sealed() + "object WN:\n" + match())
outcome, line, diags = compiled(plain)
same("a warning without --werror: no record, the build passes", (outcome, told(diags)), ("ok", ["warning"]))
mixed = test("neg", "wm.scala", "object WM:\n  val x: Int = \"\"  // error\n" + PURE)
outcome, line, diags = compiled(mixed)
same("an error and a warning without --werror: no record", told(diags), ["error", "warning"])
same("a migration warning beside an error is a warning told", told(D.with_werror(["--werror"], 1, "1 error found", [{"severity": "error"}, {"severity": "migration warning"}])),
     ["error", "migration warning", RECORD])
same("teq's own word that warnings failed the build is a warning told, whatever its records hold",
     told(D.with_werror(["--werror"], 1, "1 warning found, errors under --werror", [])), [RECORD])
same("a warning's record under --werror in a build that did not fail is no -Werror error", told(D.with_werror(["--werror"], 0, "", [{"severity": "warning"}])), ["warning"])
same("an info beside an error is no warning told", told(D.with_werror(["--werror"], 1, "1 error found", [{"severity": "error"}, {"severity": "info"}])), ["error", "info"])
# the oracle's own validation (tests/board/oracle.py validate, no compiler), over a made-up corpus and a made-up file
# of a row of the board's: what the judge asks of an entry is asked of the data, and a run of the row is ended by it
import subprocess
corpus, held = os.path.join(root, "corpus"), os.path.join(root, "held")
os.makedirs(os.path.join(corpus, "tests", "init", "neg"))
os.makedirs(held)
with open(os.path.join(corpus, "tests", "init", "neg", "v.scala"), "w") as fh:
    fh.write("object V:\n  val x: Int = \"\"  // error\n")
v = D.tests_of(next(r for r in ROWS.rows() if r.name == "init-neg"), corpus)[0]
good = {"row": "init-neg", "test": "v.scala", "digest": D.digest(corpus, v.files), "scalac": D.SCALAC, "valid": True, "stable": True,
        "diagnostics": [scalac("error", 2, 16, E, "v.scala")]}


def without(key):
    return {k: x for k, x in good.items() if k != key}


def held_file(entries):
    with open(os.path.join(held, "init-neg.oracle.jsonl"), "w", encoding="utf-8") as fh:
        fh.write("".join(json.dumps(e) + "\n" for e in [{"head": True, "scalac": D.SCALAC, "corpus": D.TAG_COMMIT}] + entries))


def validation(name, entries, failure=None):
    held_file(entries)
    r = subprocess.run([sys.executable, "-B", "tests/board/oracle.py", "validate", "--dir", held, "--row", "init-neg", "--corpus", corpus],
                       capture_output=True, text=True, timeout=60)
    fails = [l for l in r.stdout.splitlines() if l.startswith("FAIL ")]
    ok = (r.returncode, fails) == ((1, ["FAIL init-neg/v.scala: " + failure]) if failure else (0, []))
    print(("ok\t" if ok else "FAIL\t") + name + ("" if ok else f": exit {r.returncode}, {fails} {r.stderr[-300:]}"))


validation("validate: a row's file that holds its corpus' test validates", [good])
validation("validate: an entry twice fails", [good, good], "an entry twice (in init-neg's file)")
validation("validate: an entry that does not say it is stable fails", [without("stable")], "the entry does not say its `stable`")
validation("validate: an entry that does not say it is valid fails", [without("valid")], "the entry does not say its `valid`")
validation("validate: an entry without a digest fails", [without("digest")], "the entry does not say its `digest`")
validation("validate: an entry of another scalac than its file's head fails", [dict(good, scalac="3.10.0")], "the entry is scalac 3.10.0's, its file's head says 3.8.4")
held_file([good])
fine = D.validated(corpus, ["init-neg"], held)
held_file([dict(good, digest="0" * 64)])
spoilt = D.validated(corpus, ["init-neg"], held)
ok = fine[0].startswith("oracle: 1 entries of 1 rows") and fine[1] == [] and spoilt[1] == ["init-neg/v.scala: the digest is not the test's files'"]
print(("ok\t" if ok else "FAIL\t") + "a run takes the validation's failures of the rows it judges" + ("" if ok else f": {fine}, {spoilt}"))

# the run itself, as a gate line runs it: the runner's `main` in a copy of the runner, the made-up corpus named a
# checkout at the tag's commit, the row's own lists beside a file of the row that does not validate
import shutil
copy = os.path.join(root, "copy")
for d in ("board/dotty", "support", "scala3-typing", "pending"):
    os.makedirs(os.path.join(copy, "tests", d))
for f in ("board/dotty.py", "board/oracle.py", "board/rows.py", "support/pending.py", "support/jars.sh", "scala3-typing/harness.py",
          "board/dotty/init-neg.tsv", "pending/dotty-init-neg.txt"):
    shutil.copy(os.path.join("tests", f), os.path.join(copy, "tests", f))
held_file([dict(good, digest="0" * 64)])
shutil.copy(os.path.join(held, "init-neg.oracle.jsonl"), os.path.join(copy, "tests", "board", "dotty"))
subprocess.run(["git", "init", "-q", corpus], capture_output=True, timeout=60)
with open(os.path.join(corpus, ".git", "HEAD"), "w") as fh:
    fh.write(D.TAG_COMMIT + "\n")


def lists():
    return {os.path.join(d, f): open(os.path.join(copy, "tests", d, f), "rb").read() for d in ("board/dotty", "pending") for f in sorted(os.listdir(os.path.join(copy, "tests", d)))}


before = lists()
r = subprocess.run([sys.executable, "-B", os.path.join(copy, "tests", "board", "dotty.py"), "--row", "init-neg", "--update", "--add", "--jobs", "2"],
                   capture_output=True, text=True, timeout=200, env=dict(os.environ, SCALA3_TAG=corpus, BOARD_OUT=os.path.join(root, "copy-out")))
cause = "board: the oracle does not validate (python3 tests/board/oracle.py validate): 1 failed, the first: init-neg/v.scala: the digest is not the test's files'"
ok = r.returncode == 2 and cause in r.stderr.splitlines() and lists() == before
print(("ok\t" if ok else "FAIL\t") + "a run with --update --add ends on a row's file that does not validate: exit 2, the cause named, no list written"
      + ("" if ok else f": exit {r.returncode}, lists {'as they were' if lists() == before else 'written'}, {(r.stdout + r.stderr)[-400:]}"))
PY
while IFS=$'\t' read -r said scenario; do
  check "board: $scenario" "$work/board.log" [ "$said" = ok ]
done < <(grep -E $'^(ok|FAIL)\t' "$work/board.log")
check "board: every scenario of the judge was held" "$work/board.log" eval '[ "$(grep -c "^ok[[:space:]]" "$work/board.log")" = 121 ]'
# A neg test whose .check names an error of a phase after the typing (tests/board/dotty.py's LATER_PHASES: the back
# end's names too long for the JVM and its parameter list past 254 slots, a clash after erasure): where the check
# leaves it failing, built for the JVM too, the marks held to both and its line saying so; never built for a .check
# naming the typer's error, for a row of Scala.js, nor where the check meets the marks; the JVM build's timeout or
# crash the verdict. The builds are a stand-in's records (compile_groups planted), so that no compiler runs.
python3 -B - "$work/board-later" > "$work/board-later.log" 2>&1 <<'PY'
import os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "tests/board")
import dotty as D
import rows as ROWS
root = sys.argv[1]
os.makedirs(os.path.join(root, "tests", "neg"))
ctx = D.Ctx()
ctx.root, ctx.group_args, ctx.oracle = root, {}, {}
LONG = "-- Error: tests/neg/{0}:1:8 ---\n1 |val x = \"AAAA\" // error\n  |        ^\n  |        String constant is too long for the JVM\n"
TYPER = "-- [E007] Type Mismatch Error: tests/neg/{0}:1:13 ---\n1 |val x: Int = \"\" // error\n  |             ^^\n"
CLASH = "-- [E120] Naming Error: tests/neg/{0}:1:7 ---\n1 |object D extends A: // error\n  |       Name clash between defined and inherited member:\n  |       have the same type (a: Object): Unit after erasure.\n"
def neg(name, check, platform="jvm"):
    path = os.path.join(root, "tests", "neg", name)
    with open(path, "w") as fh:
        fh.write('val x = "AAAA" // error\n')
    with open(path[:-len(".scala")] + ".check", "w") as fh:
        fh.write(check.format(name))
    return D.Test(ROWS.Row("neg", "neg", "neg", "made up", [], [], platform=platform), name, [[path]], [path[:-len(".scala")]])
built = []
def planted(error):
    def compile_groups(ctx, test, scratch, target, tag, extra=None):
        built.append((test.name, target))
        errors = [{"severity": "error", "file": test.files[0], "line": 1, "col": 9, "message": error}] if error else []
        return ("errors" if errors else "ok", errors[0]["message"] if errors else "", errors, None)
    return compile_groups
def said(name, got, verdict, line, builds):
    ok = got[0] == verdict and (got[1] == line if not line.endswith("...") else got[1].startswith(line[:-3])) and builds == built
    print(("ok\t" + name) if ok else f"FAIL\t{name}: wanted {(verdict, line, builds)}, the judge said {got} after the builds {built}")
    built.clear()
check_error = [{"severity": "error", "file": None, "line": None, "col": None, "message": "x"}]
D.compile_groups = planted("String constant is too long for the JVM")
t = neg("long.scala", LONG)
said("a back end's error the JVM build gives turns its test", D.neg_judged(ctx, t, root, "ok", "", []), "marks", D.MARKS_ALONE + "...", [("long.scala", "jvm")])
t = neg("clash.scala", CLASH)
said("a clash after erasure is built for the JVM too", D.neg_judged(ctx, t, root, "ok", "", []), "marks", D.MARKS_ALONE + "...", [("clash.scala", "jvm")])
D.compile_groups = planted(None)
t = neg("long2.scala", LONG)
said("a back end's error the JVM build does not give: failing, its line saying the build ran",
     D.neg_judged(ctx, t, root, "ok", "", []), "fail", "marks: no error where 1 are marked (the JVM build)", [("long2.scala", "jvm")])
t = neg("typer.scala", TYPER)
said("a .check naming the typer's error is never built", D.neg_judged(ctx, t, root, "ok", "", []), "fail", "marks: no error where 1 are marked", [])
t = neg("js.scala", LONG, platform="scala-js")
said("a row of Scala.js is never built for the JVM", D.neg_judged(ctx, t, root, "ok", "", []), "fail", "marks: no error where 1 are marked", [])
t = neg("met.scala", LONG)
met = [{"severity": "error", "file": t.files[0], "line": 1, "col": 9, "message": "String constant is too long for the JVM"}]
said("a test the check already meets is never built", D.neg_judged(ctx, t, root, "errors", "", met), "marks", D.MARKS_ALONE + "...", [])
for outcome, line in (("timeout", "a limit of 60 s"), ("crash", "teq: internal error")):
    def compile_groups(ctx, test, scratch, target, tag, extra=None, outcome=outcome, line=line):
        built.append((test.name, target))
        return (outcome, line, [], None)
    D.compile_groups = compile_groups
    t = neg(f"{outcome}.scala", LONG)
    said(f"the JVM build's {outcome} is the verdict, its line saying the build", D.neg_judged(ctx, t, root, "ok", "", []), outcome, f"{line} (the JVM build)", [(f"{outcome}.scala", "jvm")])
MIXIN = "-- Error: tests/neg/{0}:1:6 ---\n1 |class C extends B // error\n  |      ^\n  |      parameterized trait A is indirectly implemented,\n  |      needs to be implemented directly so that arguments can be passed\n"
t = neg("mixin.scala", MIXIN)
said("a later phase the table has and LATER_PHASES lacks: its line says so, never built", D.neg_judged(ctx, t, root, "ok", "", []), "fail", "a later phase not listed, Mixin (Mixin.scala:268): marks: no error where 1 are marked", [])
PY
while IFS=$'\t' read -r said scenario; do
  check "board: $scenario" "$work/board-later.log" [ "$said" = ok ]
done < <(grep -E $'^(ok|FAIL)\t' "$work/board-later.log")
check "board: every scenario of the later phases' leg was held" "$work/board-later.log" eval '[ "$(grep -c "^ok[[:space:]]" "$work/board-later.log")" = 9 ]'
# The table of dotty's later phases (tests/board/later_phases.py, generated from the tag's sources where they are):
# its generator and matcher over planted sources; and, binding, every error of the tag's neg .checks the table
# matches (tests/board/dotty/later-phase-tests.tsv) is one LATER_PHASES lists or one named with its reason in
# tests/board/dotty/later-phases-known.tsv, and every name there is one the table matches or one it says it cannot.
check "board: the later phases' table, its generator and its matches over planted sources" "$work/later-self.log" \
  eval 'python3 -B tests/board/later_phases.py --self-test > "$work/later-self.log" 2>&1'
python3 -B - > "$work/later-binding.log" 2>&1 <<'PY'
import json, sys
sys.dont_write_bytecode = True
sys.path.insert(0, "tests/board")
import dotty as D
import later_phases as LP
def unheld(tests, known):
    out = []
    for test, site, block in tests:
        if not any(rx.search("\n".join(block) + "\n") for rx in D.LATER_PHASES) and test not in known:
            out.append(f"{test}: {site}, a later phase LATER_PHASES lacks: name it in tests/board/dotty/later-phases-known.tsv with its reason")
    names = {t for t, _, _ in tests}
    out += [f"{t}: named in tests/board/dotty/later-phases-known.tsv, an error of no phase the table matches" for t, why in sorted(known.items()) if t not in names and "the table cannot match it" not in why]
    return out
planted = [("t/a", "Mixin.scala:268", ["-- Error: a ---", "  | parameterized trait A is indirectly implemented,"]),
           ("t/b", "BCodeBodyBuilder.scala:593", ["-- Error: b ---", "  | String constant is too long for the JVM"]),
           ("t/c", "Erasure.scala:535", ["-- Error: c ---", "  | x is declared as `erased`, but is in fact used"])]
got = unheld(planted, {"t/c": "erasure's", "t/gone": "a reason", "t/blind": "the table cannot match it: an id another phase raises too"})
want = ["t/a: Mixin.scala:268, a later phase LATER_PHASES lacks: name it in tests/board/dotty/later-phases-known.tsv with its reason",
        "t/gone: named in tests/board/dotty/later-phases-known.tsv, an error of no phase the table matches"]
tests = [(l.split("\t")[0], l.split("\t")[1], json.loads(l.rstrip("\n").split("\t")[2])) for l in open(LP.TESTS, encoding="utf-8") if l.strip() and not l.startswith("#")]
bad = ([] if got == want else [f"planted: {got}"]) + unheld(tests, LP.known())
print("\n".join(bad) or f"later phases: {len(tests)} errors of the tag's neg .checks the table matches, each LATER_PHASES' or named with its reason")
PY
check "board: every later phase of the tag's neg .checks is LATER_PHASES' or named with its reason (the table binding)" "$work/later-binding.log" \
  grep -q "^later phases: .* each LATER_PHASES' or named with its reason$" "$work/later-binding.log"

fi
if piece_has board-cap; then
piece_ran board-cap
# The board's memory cap leaves no cgroup behind: a test's cap is the run's watchdog, the run in one scope of its
# own (a cgroup a test's teq wrote files in outlives it while their page cache stays charged to it). Over a made-up
# corpus of 30 pos tests, outputs on a tmpfs, the real teq behind a stand-in that notes the cgroup it runs in: the
# tests ran in at most ten cgroups (a cgroup a test, the old form, is 30); a runaway killed with its child, read as
# the memory cap; the timeout's path; a terminating signal ends every
# test; a run in a board scope already is not executed again. No lingering manager, no systemd-run or no tmpfs:
# each line is `skip` with the reason (not run, never a pass).
python3 -B - "$work/memcap" > "$work/memcap.log" 2>&1 <<'PY'
import json, os, re, shutil, signal, subprocess, sys, tempfile, time
sys.path.insert(0, "tests/board")
import dotty as D
root = sys.argv[1]
def out(word, name, why=""):
    print(f"{word}\t{name}" + (f": {why}" if why else ""), flush=True)
shm = next((m for m in ("/dev/shm", "/tmp") if any(l.split()[1] == m and l.split()[2] == "tmpfs" for l in open("/proc/mounts"))), None)
lingers = subprocess.run(["/usr/bin/loginctl", "show-user", str(os.getuid()), "--value", "-p", "Linger"], capture_output=True, text=True).stdout.strip() == "yes" if os.path.exists("/usr/bin/loginctl") else False
CHECKS = ["the tests run in at most ten cgroups", "a runaway is the memory cap, its child killed with it", "a test past the wall is a timeout, its child killed with it",
          "a terminating signal to the run ends every test", "a run started in a scope of another name runs in a board scope of its own",
          "two processes that share their pages are counted once: not killed", "a grandchild its parent left is the test's: the memory cap",
          "a test's own signal 9 is a crash, not the memory cap", "a child in a process group of its own is killed at the wall",
          "a green run writes its lists, the committed one the run's own bytes", "a test that dies by its own signal 9 past the cap is no kill of the watchdog's",
          "a signal at any boundary of the publication leaves every list old or every list new, the exit 128 + the signal",
          "a test the kernel kills in the run's scope fails the run, no public list changed",
          "a kill at every interval of the run and of its publication changes no public list (the supervisor's own kill: the marker), the control publishes all",
          "without a scope a run goes on uncapped and unread; under BOARD_REQUIRE_SCOPE it refuses",
          "every outcome (a listed test passing, an unlisted one failing, both, neither) of a plain run, --update, --add and --update --add: a nonzero exit changes no public list, its stage the ratchet's list; exit 0 is exactly the ratchet's change",
          "a kernel kill before the supervisor's first look at the scope fails the run, no public list changed; one in a sibling scope fails no run"]
why = None if shm and lingers and os.path.exists("/usr/bin/systemd-run") else ("no tmpfs" if not shm else "no lingering user manager or no systemd-run")
if why:
    for c in CHECKS:
        out("skip", c, why)
    sys.exit(0)
os.makedirs(root)
outs = tempfile.mkdtemp(prefix="gate-memcap.", dir=shm)
corpus, copy = os.path.join(root, "corpus"), os.path.join(root, "copy")
os.makedirs(os.path.join(corpus, "tests", "pos"))
for i in range(1, 31):
    with open(os.path.join(corpus, "tests", "pos", f"t{i:02d}.scala"), "w") as fh:
        fh.write(f"object T{i:02d} {{ val x: Int = {i} }}\n")
os.makedirs(os.path.join(corpus, "compiler", "test", "dotc"))
open(os.path.join(corpus, "compiler", "test", "dotc", "pos-linting.allowlist"), "w").close()
subprocess.run(["git", "init", "-q", corpus], capture_output=True, timeout=60)
with open(os.path.join(corpus, ".git", "HEAD"), "w") as fh:
    fh.write(D.TAG_COMMIT + "\n")
for d in ("board/dotty", "support", "scala3-typing", "pending"):
    os.makedirs(os.path.join(copy, "tests", d))
for f in ("board/dotty.py", "board/oracle.py", "board/rows.py", "support/pending.py", "support/jars.sh", "scala3-typing/harness.py"):
    shutil.copy(os.path.join("tests", f), os.path.join(copy, "tests", f))
standin = os.path.join(root, "teq")
with open(standin, "w") as fh:
    fh.write("""#!/bin/sh
sed -n 's/^0:://p' /proc/self/cgroup >> "$MEMCAP_NOTE"
for a in "$@"; do case $a in
  *"/$MEMCAP_TEST") sleep 300 & echo $! > "$MEMCAP_CHILD"
    case $MEMCAP_DO in
      grow) exec python3 -c 'a=[]\nwhile True: a.append(bytearray(50000000))' ;;
      hold) exec python3 -c 'import time; a=bytearray(300000000); time.sleep(20)' ;;
      share) exec python3 -c 'import os, time; a=bytearray(300000000); pid=os.fork(); time.sleep(2); os._exit(0) if pid == 0 else os.waitpid(pid, 0)' ;;
      orphan) exec python3 -c 'import os, time\nr, w = os.pipe()\nif os.fork() == 0:\n    if os.fork() == 0:\n        a = []\n        while True: a.append(bytearray(50000000))\n    os._exit(0)\nos.wait(); time.sleep(30)' ;;
      selfkill) exec sh -c 'kill -9 $$' ;;
      fail) echo "$MEMCAP_TEST:1:1: error: a made-up failure" >&2; exit 1 ;;
      pgid) exec python3 -c 'import os, time\nif os.fork() == 0:\n    os.setpgid(0, 0); open(os.environ["MEMCAP_CHILD"], "w").write(str(os.getpid())); time.sleep(300)\ntime.sleep(60)' ;;
      *) exec sleep 60 ;;
    esac ;;
esac; done
exec "$MEMCAP_TEQ" "$@"
""")
os.chmod(standin, 0o755)
def board(tag, only=None, do="", test="", jobs=4, extra=None, wrap=None, wait=True):
    note, child = os.path.join(root, tag + ".cgroups"), os.path.join(root, tag + ".child")
    env = dict(os.environ, SCALA3_TAG=corpus, BOARD_OUT=os.path.join(outs, tag), TEQ=standin, MEMCAP_TEQ=os.environ["TEQ"], MEMCAP_NOTE=note,
               MEMCAP_CHILD=child, MEMCAP_DO=do, MEMCAP_TEST=test)
    env.pop("BOARD_SCOPE", None)
    env.update(extra or {})
    cmd = (wrap or []) + [sys.executable, "-B", os.path.join(copy, "tests", "board", "dotty.py"), "--row", "pos", "--update", "--add", "--jobs", str(jobs)] + (["--only", only] if only else [])
    if not wait:
        return subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True), note, child
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=300)
    return r, note, child
def verdict(tag, test):
    p = os.path.join(outs, tag, "lists", "pos.tsv")
    return next((l.rstrip("\n").split("\t") for l in open(p) if l.startswith(test + "\t")), None) if os.path.exists(p) else None
def gone(child):
    try:
        os.kill(int(open(child).read()), 0)
        return False
    except (OSError, ValueError):
        return True
try:
    U = "/sys/fs/cgroup/user.slice/user-%d.slice/user@%d.service/cgroup.stat" % (os.getuid(), os.getuid())
    dying = lambda: int(next((l.split()[1] for l in open(U) if l.startswith("nr_dying_descendants")), 0)) if os.path.exists(U) else -1
    before = dying()
    r, note, _ = board("all")
    cg = set(open(note).read().split()) if os.path.exists(note) else set()
    ok = r.returncode == 0 and 1 <= len(cg) <= 10
    out("ok" if ok else "FAIL", CHECKS[0], f"{len(cg)} cgroups, exit {r.returncode}; the user manager's dying cgroups {before} -> {dying()} (not judged)" + ("" if ok else " " + (r.stdout + r.stderr)[-300:]))
    run_list, committed = os.path.join(outs, "all", "lists", "pos.tsv"), os.path.join(copy, "tests", "board", "dotty", "pos.tsv")
    ok = (r.returncode == 0 and os.path.exists(run_list) and os.path.exists(committed) and open(run_list, "rb").read() == open(committed, "rb").read()
          and os.path.exists(os.path.join(copy, "tests", "pending", "dotty-pos.txt")) and os.path.exists(os.path.join(outs, "all", "peaks.tsv")))
    out("ok" if ok else "FAIL", CHECKS[9], "" if ok else f"exit {r.returncode}, {sorted(os.listdir(os.path.join(outs, 'all')))}")
    r, _, child = board("grow", only="^t01", do="grow", test="t01.scala", extra={"TEQ_CAP": "600000000"})
    v = verdict("grow", "t01.scala")
    ok = v is not None and v[1] == "crash" and v[3] == "teq: signal 9 (the memory cap)" and gone(child)
    out("ok" if ok else "FAIL", CHECKS[1], "" if ok else f"{v}, the child {'gone' if gone(child) else 'left'}")
    r, _, child = board("wall", only="^t02", do="sleep", test="t02.scala", extra={"BOARD_WALL_LIMIT": "3"})
    v = verdict("wall", "t02.scala")
    ok = v is not None and v[1] == "timeout" and gone(child)
    out("ok" if ok else "FAIL", CHECKS[2], "" if ok else f"{v}, the child {'gone' if gone(child) else 'left'}")
    p, _, child = board("signal", only="^t05", do="sleep", test="t05.scala", wait=False)
    deadline = time.time() + 120
    while not os.path.exists(child) and time.time() < deadline:
        time.sleep(0.2)
    time.sleep(0.5)
    p.send_signal(signal.SIGTERM)
    code = p.wait(timeout=60)
    deadline = time.time() + 5  # a killed process is gone once it is reaped, which a loaded machine does late
    while os.path.exists(child) and not gone(child) and time.time() < deadline:
        time.sleep(0.1)
    ok = code == 128 + signal.SIGTERM and os.path.exists(child) and gone(child)
    out("ok" if ok else "FAIL", CHECKS[3], "" if ok else f"exit {code}, the test {'gone' if gone(child) else 'left'}")
    unit = f"memcap-outer-{os.getpid()}"
    r, note, _ = board("nested", only="^t06", wrap=["/usr/bin/systemd-run", "--user", "--quiet", "--scope", f"--unit={unit}"])
    cg = set(open(note).read().split()) if os.path.exists(note) else set()
    ok = r.returncode == 0 and len(cg) == 1 and re.search(r"/board-\d+\.scope$", next(iter(cg))) is not None
    out("ok" if ok else "FAIL", CHECKS[4], "" if ok else f"{cg}, exit {r.returncode}")
    r, _, _ = board("share", only="^t07", do="share", test="t07.scala", extra={"TEQ_CAP": "450000000"})
    v = verdict("share", "t07.scala")
    ok = v is not None and v[1] == "pass"
    out("ok" if ok else "FAIL", CHECKS[5], "" if ok else f"{v}")
    r, _, _ = board("orphan", only="^t08", do="orphan", test="t08.scala", extra={"TEQ_CAP": "600000000"})
    v = verdict("orphan", "t08.scala")
    ok = v is not None and v[1] == "crash" and v[3] == "teq: signal 9 (the memory cap)"
    out("ok" if ok else "FAIL", CHECKS[6], "" if ok else f"{v}")
    r, _, _ = board("selfkill", only="^t09", do="selfkill", test="t09.scala")
    v = verdict("selfkill", "t09.scala")
    ok = v is not None and v[1] == "crash" and v[3] == "teq: signal 9"
    out("ok" if ok else "FAIL", CHECKS[7], "" if ok else f"{v}")
    r, _, child = board("pgid", only="^t10", do="pgid", test="t10.scala", extra={"BOARD_WALL_LIMIT": "3"})
    time.sleep(0.5)
    v = verdict("pgid", "t10.scala")
    ok = v is not None and v[1] == "timeout" and os.path.exists(child) and gone(child)
    out("ok" if ok else "FAIL", CHECKS[8], "" if ok else f"{v}, the child {'gone' if gone(child) else 'left'}")
    # the watchdog sees the test past the cap and reads its proportional memory; the test kills itself before the
    # kill, which then meets its zombie: the crash is the test's own
    sys.path.insert(0, os.path.join(copy, "tests", "board"))
    import importlib
    B = importlib.import_module("dotty")
    marker = os.path.join(root, "selfkill.go")
    real = B.proportional
    def proportional(pid):
        n = real(pid)
        if n > 32 << 20:
            open(marker, "w").close()
            until = time.monotonic() + 2
            while time.monotonic() < until:
                try:
                    if open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[0] == "Z":
                        break
                except OSError:
                    break
                time.sleep(0.001)
        return n
    B.proportional = proportional
    code = f"import os, time\na = bytearray(64 << 20)\nwhile not os.path.exists({marker!r}): time.sleep(0.001)\nos.kill(os.getpid(), 9)\n"
    status = B.run([sys.executable, "-B", "-c", code], os.path.join(root, "selfkill.out"), 0, 10, cap=32 << 20)[0]
    out("ok" if status == "signal 9" else "FAIL", CHECKS[10], "" if status == "signal 9" else f"read as {status!r}")
    # the publication: four writes (two through pending's writer, two files), a signal before the first, between
    # each pair, after the last; SIGTERM, SIGINT, SIGHUP, and two signals in a row
    pub = """import os, signal, sys
sys.path.insert(0, sys.argv[1])
import dotty as B
d, sigs, k = sys.argv[2], [int(x) for x in sys.argv[3].split(",")], int(sys.argv[4])
for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
    signal.signal(s, B.end_sessions)
def fire():
    for s in sigs:
        os.kill(os.getpid(), s)
def write_pending(suite, listed):
    if suite == "p2" and k == 2:
        fire()
    open(os.path.join(d, suite), "w").write("new")
    if (suite, k) in (("p0", 1), ("p2", 3), ("p0", 5)):
        fire()
    if (suite, k) == ("p4", 5):
        os.kill(os.getpid(), signal.SIGINT)
staged = [("pending", "p0", None), ("file", os.path.join(d, "f1"), b"new"), ("pending", "p2", None), ("file", os.path.join(d, "f3"), b"new")]
if k == 5:  # the handoff: a SIGTERM held at the first boundary, then a SIGINT after the last write
    sigs = [signal.SIGTERM]
    staged.append(("pending", "p4", None))
if k == 0:
    fire()
B.publish(staged, write_pending)
if k == 4:
    fire()
"""
    bad = []
    cases = [(str(s), k) for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP) for k in range(5)] + [(f"{int(signal.SIGTERM)},{int(signal.SIGINT)}", 2), (str(int(signal.SIGTERM)), 5)]
    for sigs, k in cases:
        d = tempfile.mkdtemp(dir=root)
        for n in ("p0", "f1", "p2", "f3"):
            open(os.path.join(d, n), "w").write("old")
        r = subprocess.run([sys.executable, "-B", "-c", pub, os.path.join(copy, "tests", "board"), d, sigs, str(k)], capture_output=True, text=True, timeout=60)
        got = {open(os.path.join(d, n)).read() for n in ("p0", "f1", "p2", "f3")}
        want = {"old"} if k == 0 else {"new"}
        if got != want or r.returncode != 128 + int(sigs.split(",")[0]):
            bad.append(f"signals {sigs} at boundary {k}: exit {r.returncode}, the lists {sorted(got)} {r.stderr[-200:]}")
    out("ok" if not bad else "FAIL", CHECKS[11], f"{len(cases)} cases" + ("" if not bad else ": " + "; ".join(bad[:3])))
    # the supervisor's two forms and its twin. The public lists: the copy's committed and pending lists of pos and
    # the twin's BOARD_OUT list, read before and after each run (its peaks.tsv changes with every run: no list)
    pub = lambda tag: {f: open(f, "rb").read() for f in [os.path.join(copy, "tests", "board", "dotty", "pos.tsv"), os.path.join(copy, "tests", "pending", "dotty-pos.txt"),
                                                       os.path.join(outs, tag, "lists", "pos.tsv")] if os.path.exists(f)}  # peaks.tsv a measure, not a list
    marker = os.path.join(copy, "tests", "board", "dotty", ".publication-interrupted")
    before = pub("twin")
    r, _, _ = board("twin", do="hold", test="t03.scala", jobs=2, extra={"BOARD_BACKSTOP": "250000000"})
    last = (r.stdout.strip().splitlines() or [""])[-1]
    ok = r.returncode == 1 and "the kernel killed" in last and pub("twin") == before
    out("ok" if ok else "FAIL", CHECKS[12], "" if ok else f"exit {r.returncode}, {last!r}, the lists {'as they were' if pub('twin') == before else 'changed'}")
    # the twin: t01 failing would change pos.tsv and the pending list; a kill at each interval must leave them
    r, _, _ = board("twin")
    base = pub("twin")
    probe, _, _ = board("twin", do="fail", test="t01.scala", extra={"BOARD_KILL_AT": "end"})
    kept = re.search(r"the stage kept in (\S+?)\)", probe.stdout)
    n = len(json.load(open(os.path.join(kept.group(1), "manifest.json")))["entries"]) if kept else 0
    bad, cases = [], 0
    if probe.returncode == 0 or pub("twin") != base or n < 3:
        bad.append(f"the probe: exit {probe.returncode}, {n} staged entries")
    for at in [f"stage:{k}" for k in range(1, n + 1)] + ["end", "holder"]:
        cases += 1
        r, _, _ = board("twin", do="fail", test="t01.scala", extra={"BOARD_KILL_AT": at})
        if r.returncode == 0 or pub("twin") != base:
            bad.append(f"{at}: exit {r.returncode}, the lists {'as they were' if pub('twin') == base else 'changed'}")
    for k in range(1, n + 1):
        cases += 1
        r, _, _ = board("twin", do="fail", test="t01.scala", extra={"BOARD_KILL_AT": f"rename:{k}"})
        plain, _, _ = board("twin", only="^t02")
        cleared, _, _ = board("twin")
        if not (r.returncode != 0 and plain.returncode == 1 and "a publication was interrupted" in plain.stdout and cleared.returncode == 0
                and not os.path.exists(marker) and pub("twin") == base):
            bad.append(f"rename:{k}: exit {r.returncode}, a plain run's {plain.returncode} {(plain.stdout.strip().splitlines() or [''])[-1][:60]!r}, "
                       f"the whole --update's {cleared.returncode}, the marker {'left' if os.path.exists(marker) else 'gone'}")
    cases += 1
    r, _, _ = board("twin", do="fail", test="t01.scala", extra={"BOARD_ALLOC_AT_RENAME": "300000000"})
    changed = pub("twin")
    if r.returncode != 0 or changed == base or b"t01.scala\tfail" not in changed.get(os.path.join(copy, "tests", "board", "dotty", "pos.tsv"), b""):
        bad.append(f"the pressure at each rename: exit {r.returncode}, the lists {'as they were' if changed == base else 'changed'}")
    out("ok" if not bad else "FAIL", CHECKS[13], f"{cases} cases, {n} staged entries" + ("" if not bad else ": " + "; ".join(bad[:3])))
    bare, _, _ = board("noscope", only="^t11", extra={"BOARD_SYSTEMD_RUN": "/bin/false"})
    gated, _, _ = board("noscope2", only="^t11", extra={"BOARD_SYSTEMD_RUN": "/bin/false", "BOARD_REQUIRE_SCOPE": "1"})
    ok = (bare.returncode == 0 and "uncapped and unread" in bare.stdout and gated.returncode == 2 and "the run refuses without one" in gated.stdout
          and not os.path.exists(os.path.join(outs, "noscope2", "lists")))
    out("ok" if ok else "FAIL", CHECKS[14], "" if ok else f"bare: exit {bare.returncode}, gated: exit {gated.returncode} {(gated.stdout.strip().splitlines() or [''])[-1][:80]!r}")
    # The counters from zero: the supervisor late to its first look at the scope (BOARD_DELAY_LOOK) while the kernel
    # kills a test of the run (a kill no reading before the run may absorb), for each delay; and the control, a kill
    # in a sibling scope during a clean run, which is not this run's
    base = pub("twin")
    bad = []
    for delay in ("4", "8"):
        r, _, _ = board("twin", do="hold", test="t03.scala", jobs=2, extra={"BOARD_BACKSTOP": "250000000", "BOARD_DELAY_LOOK": delay})
        last = (r.stdout.strip().splitlines() or [""])[-1]
        if r.returncode == 0 or "the kernel killed" not in last or pub("twin") != base:
            bad.append(f"late {delay} s: exit {r.returncode}, {last[:80]!r}, the lists {'as they were' if pub('twin') == base else 'changed'}")
    sibling = subprocess.Popen(["/usr/bin/systemd-run", "--user", "--quiet", "--scope", f"--unit=memcap-sibling-{os.getpid()}", "-pMemoryMax=100M",
                                "-pMemorySwapMax=0", sys.executable, "-c", "import time; a = bytearray(300000000); time.sleep(5)"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    r, _, _ = board("twin", jobs=2, extra={"BOARD_DELAY_LOOK": "2"})
    killed = sibling.wait(timeout=120)
    if r.returncode != 0 or killed not in (-9, 137):
        bad.append(f"a sibling's kill: the run's exit {r.returncode}, the sibling's {killed}, {(r.stdout.strip().splitlines() or [''])[-1][:80]!r}")
    out("ok" if not bad else "FAIL", CHECKS[16], "two delays and a sibling" + ("" if not bad else ": " + "; ".join(bad)))
    # The outcomes, generated: a corpus of a test that passes (was_bad) and one that fails (new_bad); a cell's pending
    # list holds was_bad (a listed test that passes now) or not, and new_bad (else an unlisted failure) or not; the
    # row's committed list is the run's own. By the ratchet (tests/support/pending.py hold): the run is as listed
    # (exit 0) when no listed test passes that --update does not take out and no test fails unlisted that --add does
    # not write in; the list after is the old one, less was_bad under --update, with new_bad under --add. Exit 0: the
    # public lists are exactly that; else they are the bytes before, and the stage's pending list, if it staged one,
    # is that list.
    oc, ocopy = os.path.join(root, "outcomes"), os.path.join(root, "ocopy")
    os.makedirs(os.path.join(oc, "tests", "pos"))
    open(os.path.join(oc, "tests", "pos", "was_bad.scala"), "w").write("object WasBad { val x: Int = 1 }\n")
    open(os.path.join(oc, "tests", "pos", "new_bad.scala"), "w").write('object NewBad { val x: Int = "wrong" }\n')
    os.makedirs(os.path.join(oc, "compiler", "test", "dotc"))
    open(os.path.join(oc, "compiler", "test", "dotc", "pos-linting.allowlist"), "w").close()
    subprocess.run(["git", "init", "-q", oc], capture_output=True, timeout=60)
    open(os.path.join(oc, ".git", "HEAD"), "w").write(D.TAG_COMMIT + "\n")
    shutil.copytree(copy, ocopy, ignore=shutil.ignore_patterns("*.tsv", "dotty-*.txt", ".publication-interrupted"))
    committed, pend = os.path.join(ocopy, "tests", "board", "dotty", "pos.tsv"), os.path.join(ocopy, "tests", "pending", "dotty-pos.txt")
    def orun(tag, flags):
        env = dict(os.environ, SCALA3_TAG=oc, BOARD_OUT=os.path.join(outs, tag))
        env.pop("BOARD_SCOPE", None)
        return subprocess.run([sys.executable, "-B", os.path.join(ocopy, "tests", "board", "dotty.py"), "--row", "pos", "--jobs", "2"] + flags,
                              env=env, capture_output=True, text=True, timeout=300)
    def names(path):
        return {l.split("\t")[0] for l in open(path, encoding="utf-8") if l.strip()} if os.path.exists(path) else set()
    # the committed list: the run's own, by a --add over an empty pending list (new_bad then listed)
    first = orun("oseed", ["--update", "--add"])
    seed = open(committed, "rb").read() if os.path.exists(committed) else b""
    bad, cells = [] if first.returncode == 0 and b"was_bad.scala\tpass" in seed and b"new_bad.scala\tfail" in seed else [f"the seed: exit {first.returncode} {first.stdout[-200:]!r}"], 0
    for listed_passes in (True, False):
        for unlisted_fails in (True, False):
            for flags in ([], ["--update"], ["--add"], ["--update", "--add"]):
                cells += 1
                old = ({"was_bad.scala": "previous failure"} if listed_passes else {}) | ({} if unlisted_fails else {"new_bad.scala": "listed failure"})
                open(pend, "w").write("".join(f"{n}\t{w}\n" for n, w in sorted(old.items())))
                open(committed, "wb").write(seed)
                before = {committed: seed, pend: open(pend, "rb").read()}
                update, add = "--update" in flags, "--add" in flags
                want_exit = 1 if (listed_passes and not update) or (unlisted_fails and not add) else 0
                want = (set(old) - ({"was_bad.scala"} if update else set())) | ({"new_bad.scala"} if add and unlisted_fails else set())
                tag = f"o{cells}"
                r = orun(tag, flags)
                after = {committed: open(committed, "rb").read(), pend: open(pend, "rb").read()}
                cell = f"{'listed passes' if listed_passes else ''}{'+' if listed_passes and unlisted_fails else ''}{'unlisted fails' if unlisted_fails else ''}{'neither' if not (listed_passes or unlisted_fails) else ''} {' '.join(flags) or 'plain'}"
                kept = re.search(r"the stage kept in (\S+?)\)", r.stdout)
                if r.returncode != want_exit:
                    bad.append(f"{cell}: exit {r.returncode}, the rule's {want_exit}")
                elif want_exit:
                    staged = D.read_stage(kept.group(1)) if kept else None
                    spend = next((dict(w) for k, s_, w in (staged or []) if k == "pending" and s_ == "dotty-pos"), None)
                    if after != before:
                        bad.append(f"{cell}: exit {want_exit} and a public list changed")
                    elif (update or add) and (staged is None or (spend is not None and set(spend) != want)):
                        bad.append(f"{cell}: the stage's list {sorted(spend) if spend is not None else staged and 'none'}, the ratchet's {sorted(want)}")
                else:
                    kept_lines = all(f"{n}\t{w}".encode() in after[pend] for n, w in old.items() if n in want)
                    run_list = open(os.path.join(outs, tag, "lists", "pos.tsv"), "rb").read() if os.path.exists(os.path.join(outs, tag, "lists", "pos.tsv")) else None
                    if names(pend) != want or not kept_lines:
                        bad.append(f"{cell}: the list {sorted(names(pend))}, the ratchet's {sorted(want)}")
                    elif (update or add) and after[committed] != run_list or not (update or add) and after[committed] != seed:
                        bad.append(f"{cell}: the row's list is not {'the run' if update or add else 'the one before'}'s")
    out("ok" if not bad else "FAIL", CHECKS[15], f"{cells} cells" + ("" if not bad else f", {len(bad)} wrong: " + "; ".join(bad[:4])))
finally:
    shutil.rmtree(outs, ignore_errors=True)
PY
while IFS=$'\t' read -r said scenario; do
  case $said in
    skip) echo "skip the board's memory cap: $scenario" ;;
    *) check "the board's memory cap: $scenario" "$work/memcap.log" [ "$said" = ok ] ;;
  esac
done < <(grep -E $'^(ok|FAIL|skip)\t' "$work/memcap.log")
memcap_reported=$(grep -c -E $'^(ok|FAIL|skip)\t' "$work/memcap.log")
check "the board's memory cap: every check reported" "$work/memcap.log" [ "$memcap_reported" = 17 ]

fi
if piece_has outcomes; then
piece_ran outcomes
# The board counts no check that did not run: a test's one outcome (a failure, then not run, then a pass) through
# tests/support/pending.py in a copy of the tree's lists, tests/board/board.py's project rows over a made-up record,
# the modules' known and deferred lists held both ways, a watch session's opening check that fails, and the JVM
# runner's checks without their tool or jar.
oc=$work/outcomes
mkdir -p "$oc/r/tests/support" "$oc/r/tests/pending" "$oc/r/tests/board/suites" "$oc/r/tests/board/dotty" "$oc/r/bench/probe"
cp tests/support/pending.py "$oc/r/tests/support/"
cp tests/board/board.py tests/board/rows.py "$oc/r/tests/board/"
pend() { (cd "$oc" && timeout 60 python3 -B r/tests/support/pending.py "$@") > "$oc/pending.log" 2>&1; }
printf 'package_reread\tearlier mismatch\n' > "$oc/r/tests/pending/w.txt"
printf 'skip package_reread\tnot in the coursier cache: sourcecode\n' > "$oc/skip.txt"
pend w skip.txt --fails-only --passed=0 --update
code=$?
check "outcomes: a skipped listed check is not run: the list keeps it, no pass, cannot run on the board" "$oc/pending.log" eval '[ $code = 0 ] &&
  [ "$(cat "$oc/r/tests/pending/w.txt")" = "$(printf "package_reread\tearlier mismatch")" ] &&
  grep -q -x "w: 0 pass, 0 fail as tests/pending/w.txt lists, 1 not run" "$oc/pending.log" &&
  grep -q -x "$(printf "package_reread\tcannot run\t-\tnot in the coursier cache: sourcecode")" "$oc/r/tests/board/suites/w.tsv"'
printf 'b\tolder\nc\tolder\n' > "$oc/r/tests/pending/v.txt"
printf 'pass a\nskip a\tno jar\nknown b\tknown classes: a reason\nfail c\twhy\nskip c\tno jar\npass d\n' > "$oc/one.txt"
pend v one.txt --update
code=$?
check "outcomes: one outcome a test, a failure before not run before a pass; a known one fails on the board, held by its own list" "$oc/pending.log" eval '[ $code = 0 ] &&
  [ "$(cat "$oc/r/tests/pending/v.txt")" = "$(printf "c\tolder")" ] &&
  grep -q -x "v: 1 pass, 1 fail as tests/pending/v.txt lists, 1 fail as the suite.s own lists of checks hold them, 1 not run" "$oc/pending.log" &&
  [ "$(grep -v "^#" "$oc/r/tests/board/suites/v.tsv" | cut -f1,2 | tr "\t\n" ": ")" = "a:cannot run b:fail c:fail d:pass " ]'
printf '# test\tverdict\tthe other ways\tthe first line of the difference\nwin\tpass\t-\t\n' > "$oc/r/tests/board/suites/u.tsv"
printf "skip win\tanother system's\n" > "$oc/os.txt"
pend u os.txt --update
check "outcomes: another system's test is not run on this one, no earlier machine's pass kept" "$oc/pending.log" \
  grep -q -x "$(printf "win\tcannot run\t-\tanother system's")" "$oc/r/tests/board/suites/u.tsv"
# A run that writes no board list is held to it (tests/support/pending.py unrecorded): a test it names with no row
# there fails the run, its name in the line, listed or not, judged or not run; --update writes the rows; a piece is
# held on its own tests; a suite under --fails-only keeps no row of a pass and is not held to it.
printf '# test\tverdict\tthe other ways\tthe first line of the difference\nold\tpass\t-\t\n' > "$oc/r/tests/board/suites/rec.tsv"
printf 'lone\tearlier\n' > "$oc/r/tests/pending/rec.txt"
printf "pass old\npass new\nfail lone\twhy\nskip far\tanother system's\n" > "$oc/rec.txt"
pend rec rec.txt
code=$?
check "outcomes: a test with no row in its board list fails the run, listed or not, not run or not, each named" "$oc/pending.log" eval '[ $code = 1 ] &&
  grep -q -x "rec: no row in tests/board/suites/rec.tsv for 3 of the run.s tests (record them: --update): far lone new" "$oc/pending.log"'
pend rec rec.txt --update
code=$?
check "outcomes: --update writes the rows the board list lacked" "$oc/pending.log" eval '[ $code = 0 ] &&
  [ "$(grep -v "^#" "$oc/r/tests/board/suites/rec.tsv" | cut -f1,2 | tr "\t\n" ": ")" = "far:cannot run lone:fail new:pass old:pass " ]'
pend rec rec.txt
code=$?
check "outcomes: with its rows the same run is its board list's" "$oc/pending.log" eval '[ $code = 0 ] && ! grep -q "no row in" "$oc/pending.log"'
printf 'pass piece\n' > "$oc/piece.txt"
pend rec piece.txt --partial
code=$?
check "outcomes: a piece of a suite is held to the board list on its own tests" "$oc/pending.log" eval '[ $code = 1 ] &&
  grep -q -x "rec: no row in tests/board/suites/rec.tsv for 1 of the run.s tests (record them: --update): piece" "$oc/pending.log"'
: > "$oc/r/tests/pending/fo.txt"
printf 'pass unrowed\n' > "$oc/fo.txt"
pend fo fo.txt --fails-only --passed=1
code=$?
check "outcomes: a suite under --fails-only, which keeps no row of a pass, is not held to its board list" "$oc/pending.log" eval '[ $code = 0 ] && ! grep -q "no row in" "$oc/pending.log"'
# The suites whose checks are listed by their failures (tests/support/pending.sh's pending_fails_begin, and
# tests/jvm-assertions.sh's list in the same form) refuse an argument they do not take, named, before they run
# anything: --add or --update for the list's flags would otherwise run them whole and write nothing; tasty's own
# --update stays its expectations'. The assertions row refuses --pending-add too (no run writes a panic in), and its
# --pending-update with a selection of its programs.
: > "$oc/flags.log"
for run in "workers --add" "workers --update" "split-watch --add" "tasty --add" "tasty --pending-updates" "jvm-assertions --add" "jvm-assertions --update"; do
  read -r fs fa <<< "$run"
  said=$(timeout 30 bash "tests/$fs.sh" "$fa" 2>&1 < /dev/null)
  code=$?
  [ $code = 2 ] && [ "$said" = "$fs: no argument $fa: its list takes --pending-update and --pending-add$([ "$fs" != tasty ] || echo ", the suite itself --update")" ] ||
    echo "$run: exit $code, $said" >> "$oc/flags.log"
done
said=$(timeout 30 bash tests/jvm-assertions.sh --pending-add 2>&1 < /dev/null)
code=$?
[ $code = 2 ] && [[ $said == "jvm-assertions: --pending-add refused: a new panic is a failure to mend, "* ]] || echo "jvm-assertions --pending-add: exit $code, $said" >> "$oc/flags.log"
said=$(JVM_ASSERTIONS_CASES=one timeout 30 bash tests/jvm-assertions.sh --pending-update 2>&1 < /dev/null)
code=$?
[ $code = 2 ] && [ "$said" = "jvm-assertions: --pending-update takes the whole corpus, not the programs JVM_ASSERTIONS_CASES names" ] ||
  echo "JVM_ASSERTIONS_CASES=one jvm-assertions --pending-update: exit $code, $said" >> "$oc/flags.log"
check "outcomes: a suite of listed failures refuses an argument it does not take, naming it and the list's flags" "$oc/flags.log" eval '[ ! -s "$oc/flags.log" ] &&
  grep -q -x -F "pending_fails_args workers \"\" \"\$@\"" tests/workers.sh && grep -q -x -F "pending_fails_args split-watch \"\" \"\$@\"" tests/split-watch.sh &&
  grep -q -x -F "pending_fails_args tasty --update \"\$@\"" tests/tasty.sh && grep -q -x -F "pending_fails_args jvm-assertions \"\" \"\$@\"" tests/jvm-assertions.sh'
# A deleted test's entry (tests/support/pending.py): a whole run whose list or board list names a test it did not
# judge fails, naming them; under --update they leave both lists, said. A piece given --inventory (every test of its
# suite) does so for what is outside it and keeps another piece's (in the inventory, not judged here); a piece
# without one keeps them all. tests/support/stale_entries.py finds the same without a run: its planted trees, and
# this tree with none.
printf 'gone\told failure\nlisted_fails\tits failure\n' > "$oc/r/tests/pending/st.txt"
printf '# test\tverdict\tthe other ways\tthe first line of the difference\ngone\tfail\t-\told failure\nlisted_fails\tfail\t-\tits failure\nrow_gone\tpass\t-\t\nkept\tpass\t-\t\n' > "$oc/r/tests/board/suites/st.tsv"
printf 'fail listed_fails\tits failure\npass kept\n' > "$oc/st-run.txt"
pend st st-run.txt
code1=$?
cp "$oc/pending.log" "$oc/st-check.log"
pend st st-run.txt --update
code2=$?
cp "$oc/pending.log" "$oc/st-update.log"
check "outcomes: a whole run fails on a listed name or a board row it did not judge (a deleted test's entry); --update takes them out" "$oc/st-check.log" eval '[ $code1 = 1 ] &&
  grep -q -F "st: 2 in tests/pending/st.txt or its board list, no test of this run (a deleted test" "$oc/st-check.log" && grep -q "): gone row_gone$" "$oc/st-check.log" &&
  [ $code2 = 0 ] && grep -q -x "st: 2 left tests/pending/st.txt and its board list, no test of this run: gone row_gone" "$oc/st-update.log" &&
  [ "$(cut -f1 "$oc/r/tests/pending/st.txt")" = "listed_fails" ] && [ "$(grep -v "^#" "$oc/r/tests/board/suites/st.tsv" | cut -f1 | tr "\n" " ")" = "kept listed_fails " ]'
printf 'gone\told\nother_piece\tits failure\nlisted_fails\tits failure\n' > "$oc/r/tests/pending/sp.txt"
printf '# test\tverdict\tthe other ways\tthe first line of the difference\ngone\tfail\t-\told\nother_piece\tfail\t-\tits failure\nrow_gone\tpass\t-\t\nother_pass\tpass\t-\t\nlisted_fails\tfail\t-\tits failure\n' > "$oc/r/tests/board/suites/sp.tsv"
printf 'listed_fails\nother_piece\nother_pass\n' > "$oc/sp-inventory"
printf 'fail listed_fails\tits failure\n' > "$oc/sp-run.txt"
pend sp sp-run.txt --partial
code0=$?
pend sp sp-run.txt --partial --inventory=sp-inventory
code1=$?
cp "$oc/pending.log" "$oc/sp-check.log"
pend sp sp-run.txt --partial --inventory=sp-inventory --update
code2=$?
cp "$oc/pending.log" "$oc/sp-update.log"
check "outcomes: a piece drops a deleted test's entries by its suite's inventory, keeps another piece's, and keeps all without one" "$oc/sp-update.log" eval '[ $code0 = 0 ] && [ $code1 = 1 ] &&
  grep -q -F "sp: 2 in tests/pending/sp.txt or its board list, no test of the suite" "$oc/sp-check.log" && grep -q "): gone row_gone$" "$oc/sp-check.log" &&
  [ $code2 = 0 ] && grep -q -x "sp: 2 left tests/pending/sp.txt and its board list, no test of the suite.s inventory: gone row_gone" "$oc/sp-update.log" &&
  [ "$(cut -f1 "$oc/r/tests/pending/sp.txt" | tr "\n" " ")" = "listed_fails other_piece " ] &&
  [ "$(grep -v "^#" "$oc/r/tests/board/suites/sp.tsv" | cut -f1 | tr "\n" " ")" = "listed_fails other_pass other_piece " ]'
python3 -I -B tests/support/stale_entries.py --self-test > "$oc/stale-self.log" 2>&1
code1=$?
timeout 120 python3 -I -B tests/support/stale_entries.py > "$oc/stale-tree.log" 2>&1
code2=$?
check "outcomes: stale_entries.py names a planted stale entry and no interop check; this tree has none" "$oc/stale-tree.log" eval '[ $code1 = 0 ] &&
  grep -q -x "stale_entries self-test: ok" "$oc/stale-self.log" && [ $code2 = 0 ] && tail -1 "$oc/stale-tree.log" | grep -q -x "stale entries: none"'
# A stack's overflow keeps its words in a list's note, not the count of frames the program printed after them, which
# the machine's stack sets (tests/support/pending.py's MACHINE_TAILS); a line of an expectation keeps its digits.
printf 'fail deep\tJavaScriptException:RangeError: Maximum call stack size exceeded 7373\nfail deeper\tException in thread "main" java.lang.StackOverflowError 4711\nfail kept\t< 100001\nfail macro\texception in macro: java.lang.StackOverflowError (called by rewrite in object M)\n' > "$oc/deep.txt"
pend deep deep.txt --add
check "outcomes: a stack's overflow is noted without the machine's count after it; an expectation's digits and a macro's caller stay" "$oc/pending.log" eval '
  grep -q -x "$(printf "deep\tJavaScriptException:RangeError: Maximum call stack size exceeded")" "$oc/r/tests/pending/deep.txt" &&
  grep -q -x "$(printf "deeper\tException in thread \"main\" java.lang.StackOverflowError")" "$oc/r/tests/pending/deep.txt" &&
  grep -q -x "$(printf "kept\t< 100001")" "$oc/r/tests/pending/deep.txt" &&
  grep -q -x "$(printf "macro\texception in macro: java.lang.StackOverflowError (called by rewrite in object M)")" "$oc/r/tests/pending/deep.txt" &&
  grep -q -x "$(printf "deep\tfail\t-\tJavaScriptException:RangeError: Maximum call stack size exceeded")" "$oc/r/tests/board/suites/deep.tsv"'
# tests/all.sh given only names it refuses (a piece of a suite it runs whole) runs no suite and fails: an empty
# selection is every suite, which a refused name must not leave behind.
mkdir -p "$oc/allsh/tests" && cp tests/all.sh tests/gate.sh "$oc/allsh/tests/"
(cd "$oc/allsh" && timeout 60 bash tests/all.sh cases.1/2) > "$oc/allsh.log" 2>&1
code=$?
check "outcomes: all.sh given only a name it refuses runs no suite and fails, the name said" "$oc/allsh.log" eval '[ $code = 1 ] &&
  [ "$(cat "$oc/allsh.log")" = "FAIL  cases.1/2: cases runs whole, in no pieces" ] && [ ! -s "$oc/allsh/out/all/times.txt" ]'
# A run over named programs alone (tests/support/cases.sh): the filter's programs in their order, a name of no
# program an error before anything runs, --update refused, the run's line saying the filter and its count, and a
# named program the suite's own rules leave out said on that line and failing it. Over a planted directory, then the cases suite over one case of the tree (its outputs apart), and each of the seven runners
# wired to it.
fd=$work/filter
mkdir -p "$fd/d/c3" && touch "$fd/d/a.scala" "$fd/d/b.scala" "$fd/d/a.expected"
( . tests/support/cases.sh
  echo "all $(case_sources "$fd/d" TEQ_CASES | sed 's|.*/||' | tr '\n' ' ')"
  TEQ_CASES='c3 b' cases_filter_begin cases "$fd/d" TEQ_CASES; TEQ_CASES='c3 b'
  echo "named $(case_sources "$fd/d" TEQ_CASES | sed 's|.*/||' | tr '\n' ' ')"
  cases_line "1 passed, 0 failed" ) > "$fd/sources.log" 2>&1
(. tests/support/cases.sh; TEQ_CASES='b nosuch'; cases_filter_begin cases "$fd/d" TEQ_CASES; echo ran) > "$fd/nosuch.log" 2>&1
nosuch=$?
(. tests/support/cases.sh; TEQ_CASES=b; cases_filter_begin cases "$fd/d" TEQ_CASES --update; echo ran) > "$fd/update.log" 2>&1
refused=$?
printf 'pass b\n' > "$fd/results-one"; printf 'pass b\nskip d/c3\tnot run\n' > "$fd/results-both"
( . tests/support/cases.sh; TEQ_CASES='c3 b'; cases_filter_begin stdlib "$fd/d" TEQ_CASES
  cases_judged "$fd/results-one"; echo "judged $?"; cases_line "1 passed, 0 failed"
  CASES_UNJUDGED=; cases_judged "$fd/results-both"; echo "judged $?"; cases_line "1 passed, 0 failed" ) > "$fd/judged.log" 2>&1
check "outcomes: a filter of the programs takes its names alone, in the glob's order, its line saying the filter and the count" "$fd/sources.log" eval '
  [ "$(sed -n 1p "$fd/sources.log")" = "all a.scala b.scala c3 " ] && [ "$(sed -n 2p "$fd/sources.log")" = "named b.scala c3 " ] &&
  [ "$(sed -n 3p "$fd/sources.log")" = "cases: 2 of 3 by TEQ_CASES: 1 passed, 0 failed" ]'
check "outcomes: a filter's name that names no program is an error before anything runs; --update under a filter is refused" "$fd/nosuch.log" eval '
  [ $nosuch = 2 ] && [ "$(cat "$fd/nosuch.log")" = "cases: TEQ_CASES names no program of $fd/d: nosuch" ] &&
  [ $refused = 2 ] && grep -q -x "cases: --update refused under TEQ_CASES: a filtered run writes no list" "$fd/update.log"'
check "outcomes: a named program a suite takes no test of (its own rules) is said on its line and fails it, a skip being a test" "$fd/judged.log" eval '
  [ "$(cat "$fd/judged.log")" = "$(printf "judged 1\nstdlib: 2 of 3 by TEQ_CASES, this suite taking no test of c3: 1 passed, 0 failed\njudged 0\nstdlib: 2 of 3 by TEQ_CASES: 1 passed, 0 failed")" ] &&
  [ -z "$(for f in run.sh run_interp.sh run_jvm.sh run_stdlib.sh run_errors.sh pairs-twin.sh; do grep -q "^ *cases_judged " "tests/$f" || echo "$f"; done)" ] &&
  grep -q "^ *cases_judged <(.*split_programs" tests/split.sh'
one=$(awk -F'\t' '$2 == "pass" { print $1 }' tests/board/suites/cases.tsv | while read -r n; do [ -f "tests/cases/$n.scala" ] && ! grep -q -E '^// (jars|os):' "tests/cases/$n.scala" && { echo "$n"; break; }; done)
TEQ_TEST_OUT=$fd/out TEQ_CASES=$one timeout 120 tests/run.sh > "$fd/run.log" 2>&1
code=$?
TEQ_TEST_OUT=$fd/out TEQ_CASES="$one nosuch_case" timeout 60 tests/run.sh > "$fd/run-nosuch.log" 2>&1
code2=$?
check "outcomes: the cases suite over one named case: its line says the filter and its count, and a mistyped name fails it" "$fd/run.log" eval '[ $code = 0 ] &&
  tail -1 "$fd/run.log" | grep -q "^cases: 1 of [0-9]* by TEQ_CASES: cases: 1 pass, " && [ $code2 = 2 ] && grep -q "names no program of tests/cases: nosuch_case" "$fd/run-nosuch.log"'
unwired=$(for f in run.sh run_interp.sh run_jvm.sh run_stdlib.sh split.sh run_errors.sh pairs-twin.sh; do
  grep -q '^\. tests/support/cases.sh$' "tests/$f" && grep -q 'cases_filter_begin ' "tests/$f" && grep -q 'case_sources tests/\(cases\|errors\)\|cases_line ' "tests/$f" || echo "$f"; done)
check "outcomes: the seven runners over tests/cases and tests/errors take the filter (tests/support/cases.sh)" /dev/null [ -z "$unwired" ]
# tests/new-cases.sh --plan over planted histories: a change adding a case each suite kind reaches (a plain case, an
# *export* case, a case of tasty-exec's closure, a case whose JVM row passes, an errors program, a module), a case
# the JVM's platform keeps from split (its own rule) and a file of tests/cases no suite takes, and the line naming all
# fifteen suites; the same change run over stand-ins of the suites (one red, one reading its stdin); and a change
# adding nothing any suite takes, every one not reached by its rule.
nc=$work/newcases
mkdir -p "$nc/tests/support" "$nc/tests/board/suites" "$nc/tests/pending" "$nc/tests/tasty/exec" "$nc/tests/cases" "$nc/tests/errors" "$nc/tests/modules" "$nc/tests/interop"
cp tests/new-cases.sh "$nc/tests/" && cp tests/support/new_cases.py tests/support/board_names.py tests/support/pairs_programs.py tests/support/case_jars.py "$nc/tests/support/"
: > "$nc/tests/pending/cases.txt"; : > "$nc/tests/pending/modules.txt"; echo in_closure > "$nc/tests/tasty/exec/closure.txt"
printf '@main def m() = println(1)\n' > "$nc/tests/cases/old.scala"; echo 1 > "$nc/tests/cases/old.expected"; touch "$nc/tests/interop/.keep" "$nc/tests/errors/.keep" "$nc/tests/modules/.keep"
rows() { for l in cases interp jvm stdlib interop errors modules pairs-twin; do printf '# test\tverdict\tthe other ways\tthe first line of the difference\n' > "$nc/tests/board/suites/$l.tsv"; done
  for n in "$@"; do for l in cases interp stdlib; do printf '%s\tpass\t-\t\n' "${n#*:}" >> "$nc/tests/board/suites/$l.tsv"; done
    printf '%s\tpass\t-\t\n' "${n#*:}" >> "$nc/tests/board/suites/jvm.tsv"; printf 'cases/%s\tpass\t-\t\n' "${n#*:}" >> "$nc/tests/board/suites/pairs-twin.tsv"; done; }
rows old
(cd "$nc" && git init -q && git add -A && git -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m base)
for n in plain foo_export in_closure on_jvm; do printf '@main def m() = println(2)\n' > "$nc/tests/cases/$n.scala"; echo 2 > "$nc/tests/cases/$n.expected"; done
sed -i '1i //> using platform jvm' "$nc/tests/cases/on_jvm.scala"; echo loose > "$nc/tests/cases/loose.txt"
printf 'object E { val x: Int = "" }\n' > "$nc/tests/errors/e_new.scala"; mkdir -p "$nc/tests/modules/m_new"; printf 'object M\n' > "$nc/tests/modules/m_new/a.scala"
rows old plain foo_export in_closure on_jvm
printf 'e_new\tpass\t-\t\n' >> "$nc/tests/board/suites/errors.tsv"; printf 'm_new\tpass\t-\t\n' >> "$nc/tests/board/suites/modules.tsv"
(cd "$nc" && git add -A && git -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m cases)
(cd "$nc" && timeout 120 bash tests/new-cases.sh HEAD~1 --plan) > "$nc/plan.log" 2>&1
code=$?
check "outcomes: new-cases.sh's plan routes a part's new programs to every suite that makes tests of them, its last line naming all fifteen" "$nc/plan.log" eval '[ $code = 0 ] &&
  grep -q -x "new-cases: new programs over HEAD~1: 4 cases, 1 errors programs, 1 modules" "$nc/plan.log" &&
  grep -q -x "board rows: every list over the tree.s programs has their rows" "$nc/plan.log" &&
  ( for s in cases interp jvm jvm-21 stdlib; do grep -q -x "$s: would run named: foo_export in_closure on_jvm plain" "$nc/plan.log" || exit 1; done ) &&
  grep -q -x "split: would run named: foo_export in_closure plain" "$nc/plan.log" && ! grep -q loose "$nc/plan.log" &&
  grep -q -x "errors: would run named: e_new" "$nc/plan.log" && grep -q -x "modules: would run named: m_new" "$nc/plan.log" &&
  grep -q -x "pairs-twin: would run named: cases/foo_export,cases/in_closure,cases/on_jvm,cases/plain" "$nc/plan.log" &&
  grep -q -x "tasty-exec: would run named: in_closure" "$nc/plan.log" &&
  ( for s in workers split-watch jvm-watch analysis-bytes; do grep -q -x "$s: would run whole" "$nc/plan.log" || exit 1; done ) &&
  grep -q -x "cargo-test: not reached (it reads the whole tree whatever is new: the gate runs it)" "$nc/plan.log" &&
  tail -1 "$nc/plan.log" | grep -q -x "new-cases: would run 14: cases interp jvm jvm-21 stdlib split errors pairs-twin modules tasty-exec workers split-watch jvm-watch analysis-bytes; not reached by rule 1: cargo-test (.*)"'
# The run over stand-ins: each suite's command, its variable and arguments, logged; red, jvm-watch's line followed by
# a failure, workers' by a bound's kill (124), and analysis-bytes' run that printed nothing; the cases suite's reading
# its stdin (the plan is never a suite's input).
printf '%s\n' '#!/bin/bash' 'echo "${0##*/} TEQ_CASES=${TEQ_CASES:-} TEQ_ERRORS=${TEQ_ERRORS:-}: $*" >> "$NC_STUBS"' \
  '[ "${0##*/}" != run.sh ] || cat >> "$NC_STUBS.stdin"' '[ "${0##*/}" = analysis-bytes.sh ] || echo "stand-in ${0##*/}: its line"' \
  '[ "${0##*/}" != workers.sh ] || exit 124' '[ "${0##*/}" != jvm-watch.sh ]' > "$nc/stub"
chmod +x "$nc/stub"
for s in run.sh run_interp.sh run_jvm.sh run_stdlib.sh split.sh run_errors.sh pairs-twin.sh modules.sh workers.sh split-watch.sh jvm-watch.sh analysis-bytes.sh; do
  cp "$nc/stub" "$nc/tests/$s"; done
cp "$nc/stub" "$nc/teq"; : > "$nc/stubs.log"; : > "$nc/stubs.log.stdin"
(cd "$nc" && NC_STUBS=$nc/stubs.log timeout 120 bash tests/new-cases.sh HEAD~1) > "$nc/run.log" 2>&1
code=$?
check "outcomes: new-cases.sh runs each suite the plan reaches on its names, never on its stdin, a red one failing it and named last" "$nc/run.log" eval '[ $code = 1 ] &&
  [ "$(grep -c -x "[a-z0-9-]*: stand-in [a-z_.-]*: its line" "$nc/run.log")" = 11 ] &&
  grep -q -x "jvm-watch: stand-in jvm-watch.sh: its line (exit 1)" "$nc/run.log" && grep -q -x "workers: stand-in workers.sh: its line (exit 124)" "$nc/run.log" &&
  grep -q -x "analysis-bytes: no line of its own" "$nc/run.log" && [ ! -s "$nc/stubs.log.stdin" ] &&
  [ "$(printf "%s\n" "run.sh TEQ_CASES=foo_export in_closure on_jvm plain TEQ_ERRORS=: " "run_interp.sh TEQ_CASES=foo_export in_closure on_jvm plain TEQ_ERRORS=: " \
    "run_jvm.sh TEQ_CASES=foo_export in_closure on_jvm plain TEQ_ERRORS=: " "run_jvm.sh TEQ_CASES=foo_export in_closure on_jvm plain TEQ_ERRORS=: --java-output-version=21" \
    "run_stdlib.sh TEQ_CASES=foo_export in_closure on_jvm plain TEQ_ERRORS=: " "split.sh TEQ_CASES=foo_export in_closure plain TEQ_ERRORS=: " \
    "run_errors.sh TEQ_CASES= TEQ_ERRORS=e_new: " "pairs-twin.sh TEQ_CASES=foo_export in_closure on_jvm plain TEQ_ERRORS=: " "modules.sh TEQ_CASES= TEQ_ERRORS=: m_new" \
    "teq TEQ_CASES= TEQ_ERRORS=: interp tests/tasty-exec.scala -- in_closure" "workers.sh TEQ_CASES= TEQ_ERRORS=: " "split-watch.sh TEQ_CASES= TEQ_ERRORS=: " \
    "jvm-watch.sh TEQ_CASES= TEQ_ERRORS=: " "analysis-bytes.sh TEQ_CASES= TEQ_ERRORS=: ")" = "$(cat "$nc/stubs.log")" ] &&
  tail -1 "$nc/run.log" | grep -q -x "new-cases: ran 14: cases interp jvm jvm-21 stdlib split errors pairs-twin modules tasty-exec workers split-watch jvm-watch analysis-bytes; not reached by rule 1: cargo-test (.*); red: workers jvm-watch analysis-bytes"'
mkdir -p "$nc/tests/fixtures" && echo x > "$nc/tests/fixtures/x.txt"
(cd "$nc" && git add -A && git -c user.name=gate-scripts -c user.email=gate-scripts@localhost commit -q -m fixture)
(cd "$nc" && timeout 120 bash tests/new-cases.sh HEAD~1 --plan) > "$nc/none.log" 2>&1
code=$?
check "outcomes: new-cases.sh over a change adding no program a suite takes: all fifteen not reached, each by its rule" "$nc/none.log" eval '[ $code = 0 ] &&
  grep -q -x "new-cases: new programs over HEAD~1: 0 cases, 0 errors programs, 0 modules" "$nc/none.log" &&
  [ "$(grep -c ": not reached (" "$nc/none.log")" = 15 ] && tail -1 "$nc/none.log" | grep -q "^new-cases: would run 0: none; not reached by rule 15: cases (no new case);"'
# a project's test the oracle's run ignored: not run, no pass
printf '{}\n' > "$oc/r/bench/probe/pin.json"
printf '{"cases_count":2,"modules":{"probe.js":{"cases":{"Success":["p.Ran.a"],"Ignored":["p.Unrun.b"]}}}}\n' > "$oc/r/bench/probe/tests.json"
printf '{"projects":["probe.js"],"deviations":[]}\n' > "$oc/r/bench/probe/deviations.json"
(cd "$oc/r" && timeout 60 python3 -B tests/board/board.py --tsv) > "$oc/board.log" 2>&1
check "outcomes: a project's test its oracle ignored is not run: 2 tests, 1 pass, 1 cannot run" "$oc/board.log" \
  grep -q -x "$(printf "probe test\t2\t1\t0\t0\t1\t")" "$oc/board.log"
# the modules' lists, both ways: a listed check that passes fails the run, or under --update leaves its list
(
  out=$oc/m; mkdir -p "$out/results"; pass=0; fail=0; stale=0; known_count=0; deferred_count=0
  known=$oc/known.txt deferred=$oc/deferred.txt
  printf 'ledgerlocalclass classes  a reason\nother subset  another\n' > "$known"; : > "$deferred"
  source <(sed -n '/^is_known() {/p; /^is_deferred() {/p; /^listed_passes() {/,/^}/p; /^result() {/,/^}/p' tests/modules.sh)
  result ledgerlocalclass classes 1 ""
  echo "counts: pass=$pass fail=$fail stale=$stale known=$known_count"
  result ledgerlocalclass classes 0 ""
  echo "counts: pass=$pass fail=$fail stale=$stale known=$known_count"
  MODULES_LISTS_UPDATE=1 result ledgerlocalclass classes 1 ""
  echo "counts: pass=$pass fail=$fail stale=$stale known=$known_count"
  cat "$out/results/lists-off.txt"
) > "$oc/modules.log" 2>&1
check "outcomes: a known check that passes fails the run; under --update it leaves the list as a pass" "$oc/modules.log" eval '
  grep -q -x "FAIL ledgerlocalclass classes: listed in $oc/known.txt and passes now (take it off: --update)" "$oc/modules.log" &&
  [ "$(grep "^counts: " "$oc/modules.log" | tr "\n" " ")" = "counts: pass=0 fail=0 stale=1 known=0 counts: pass=0 fail=0 stale=1 known=1 counts: pass=1 fail=0 stale=1 known=1 " ] &&
  grep -q -x "$oc/known.txt ledgerlocalclass classes" "$oc/modules.log"'
# a watch session's opening check: the jar there, a type error in the source is a failure, never a skip
(
  pass=0; fail=0; skipped=0
  bad() { echo "FAIL $1"; fail=$((fail + 1)); }
  not_run() { echo "skip $1: $2"; skipped=$((skipped + 1)); }
  start() { echo "started"; }
  src=$oc/bad; work=$oc; mkdir -p "$src"; printf 'object Bad { val n: Int = "wrong" }\n' > "$src/Bad.scala"
  . tests/support/jars.sh
  # the jar there whatever the machine's cache holds: the check that opens the session runs and fails
  : > "$oc/stand-in.jar"
  jar_of() { echo "$oc/stand-in.jar"; }
  eval "$(sed -n '/^# The session needs the scala-library jar/,/^  start "\$src" --split/p' tests/split-watch.sh | sed '$d'; echo '  :'; echo 'fi')"
  echo "counts: pass=$pass fail=$fail skipped=$skipped"
  jar_of() { echo "$oc/no-such.jar"; }
  eval "$(sed -n '/^# The session needs the scala-library jar/,/^  start "\$src" --split/p' tests/split-watch.sh | sed '$d'; echo '  :'; echo 'fi')"
  echo "counts: pass=$pass fail=$fail skipped=$skipped"
) > "$oc/watch.log" 2>&1
check "outcomes: a watch session's opening check that fails is a failure; without the jar it is not run" "$oc/watch.log" eval '
  grep -q "^FAIL classpath: the check over scala-library that opens the session failed: " "$oc/watch.log" &&
  grep -q -x "skip the classpath session: not in the coursier cache: scala-library" "$oc/watch.log" &&
  [ "$(grep "^counts: " "$oc/watch.log" | tr "\n" " ")" = "counts: pass=0 fail=1 skipped=0 counts: pass=0 fail=1 skipped=1 " ] &&
  ! grep -q "^started" "$oc/watch.log"'
# the JVM runner's own checks without javap, and its determinism check without its jars: a skip line each, not run
(
  out=$oc/jvm; mkdir -p "$out"
  source <(sed -n '/^# aux_not_run <check> <why>/,/^}/p; /^same_jars() {/,/^}/p; /^forwarder_order() {/,/^}/p' tests/run_jvm.sh)
  PATH=$oc/empty-path forwarder_order; echo "forwarder_order exit $?"
  COURSIER_CACHE=$oc/empty-cache same_jars; echo "same_jars exit $?"
  echo "not run: $aux_not_run"
) > "$oc/jvm.log" 2>&1
check "outcomes: the JVM runner's checks without javap or their jars print a skip line each and are not run" "$oc/jvm.log" eval '
  grep -q -x "skip forwarder_order: no javap" "$oc/jvm.log" && grep -q -x "skip the corpus.s determinism: not in the coursier cache: scala-library" "$oc/jvm.log" &&
  grep -q -x "not run: 2" "$oc/jvm.log" && [ -z "$(lacking "$oc/jvm.log" | grep -v "^skip")" ] && [ -n "$(lacking "$oc/jvm.log")" ]'

# The fix round's five: a check that ran nothing passes nowhere.
# an empty selection fails, the dotty run suites' and the board's
mkdir -p "$oc/s3/tests/run" && printf 'object Test { def main(a: Array[String]): Unit = println(1) }\n' > "$oc/s3/tests/run/one.scala" && printf '1\n' > "$oc/s3/tests/run/one.check"
SCALA3=$oc/s3 timeout 120 python3 -B tests/scala3/run.py --only '^no_such_test$' --out "$oc/s3out" > "$oc/s3-empty.log" 2>&1
code=$?
check "outcomes: the dotty run suite's empty selection fails, never 0 pass" "$oc/s3-empty.log" eval '[ $code = 2 ] && grep -q "^no test of the selection: nothing ran$" "$oc/s3-empty.log"'
mkdir -p "$oc/corpus/tests/pos" "$oc/corpus/compiler/test/dotc" && printf 'object P\n' > "$oc/corpus/tests/pos/p.scala"
: > "$oc/corpus/compiler/test/dotc/pos-linting.allowlist"
: > "$oc/corpus/compiler/test/dotc/scala2-library-tasty.excludelist"
timeout 60 git init -q "$oc/corpus" && printf '%s\n' "$(python3 -B -c 'import sys; sys.path.insert(0, "tests/board"); import dotty; print(dotty.TAG_COMMIT)')" > "$oc/corpus/.git/HEAD"
SCALA3_TAG=$oc/corpus BOARD_OUT=$oc/board-out timeout 200 python3 -B tests/board/dotty.py --row pos --only '^no_such_test$' > "$oc/dotty-empty.log" 2>&1
code=$?
check "outcomes: the board's empty selection fails, never 0 tests" "$oc/dotty-empty.log" eval '[ $code = 2 ] && grep -q "^board: no test of the rows pos matches --only .*: nothing ran$" "$oc/dotty-empty.log"'
# an empty results file takes no entry out of a fails-only list
printf 'never_executed\told failure\n' > "$oc/r/tests/pending/e.txt"
: > "$oc/empty.txt"
pend e empty.txt --fails-only --passed=0 --update
code=$?
check "outcomes: an empty results file takes no entry out of a fails-only list, the run fails on it" "$oc/pending.log" eval '[ $code = 1 ] &&
  [ "$(cat "$oc/r/tests/pending/e.txt")" = "$(printf "never_executed\told failure")" ] && grep -q "named neither failing, skipped nor passing (kept" "$oc/pending.log"'
printf 'pass never_executed\n' > "$oc/named.txt"
pend e named.txt --fails-only --passed=1 --update
code=$?
check "outcomes: a fails-only entry leaves its list by a line naming it passing" "$oc/pending.log" eval '[ $code = 0 ] && [ ! -s "$oc/r/tests/pending/e.txt" ]'
# the stdlib suite without the jar: every case cannot run on the board under --update, no earlier pass kept
st=$oc/st; mkdir -p "$st/tests/support" "$st/tests/cases" "$st/tests/pending" "$st/tests/board/suites"
cp tests/run_stdlib.sh "$st/tests/" && cp tests/support/jars.sh tests/support/pending.py tests/support/cases.sh "$st/tests/support/"
printf '@main def m() = println(1)\n' > "$st/tests/cases/one.scala"; printf '1\n' > "$st/tests/cases/one.expected"; : > "$st/tests/stdlib-summaries.txt"
printf '# test\tverdict\tthe other ways\tthe first line of the difference\none\tpass\t-\t\n' > "$st/tests/board/suites/stdlib.tsv"
(cd "$st" && COURSIER_CACHE=$oc/empty-cache timeout 120 bash tests/run_stdlib.sh --update) > "$oc/stdlib.log" 2>&1
code=$?
check "outcomes: the stdlib suite without its jar writes every case cannot run, no earlier pass kept" "$oc/stdlib.log" eval '[ $code = 0 ] &&
  grep -q "^stdlib: skipped, no scala-library 3.x jar in the coursier cache$" "$oc/stdlib.log" &&
  grep -q -x "$(printf "one\tcannot run\t-\tno scala-library 3.x jar in the coursier cache")" "$st/tests/board/suites/stdlib.tsv"'
# identity: a stand-in compiler writing what it is asked (a jar a zip), STANDIN_KILL=<program> a run that dies of a
# signal, STANDIN_FAIL=<programs, or all> a build that fails alike on both sides; the fixture's lists pass base (the
# canary) and hello
mkdir -p "$oc/standin-teq" && cat > "$oc/standin-teq/teq" << 'EOF'
#!/bin/bash
[ "$1" = compiler ] && shift
[ "$1" = --help ] && exit 0
verb=$1 src=$2 out=
shift 2
while [ $# -gt 0 ]; do [ "$1" = -o ] && out=$2; shift; done
name=$(basename "$src" .scala)
[ "$name" != "${STANDIN_KILL:-}" ] || kill -9 $$
case " ${STANDIN_FAIL:-} " in *" $name "* | *" all "*) echo "error: cannot open scala-library.jar"; exit 1 ;; esac
case $out in
  *.jar) python3 -c 'import sys, zipfile; zipfile.ZipFile(sys.argv[1], "w").writestr("A.class", sys.argv[2])' "$out" "$name" ;;
  ?*) echo "// $name" > "$out" ;;
esac
echo "$verb $src"
EOF
chmod +x "$oc/standin-teq/teq"
standin=$oc/standin-teq/teq
id=$oc/id; mkdir -p "$id/tests/support" "$id/tests/cases" "$id/tests/board/suites"
cp tests/support/identity.sh tests/support/identity-across.sh tests/support/jars.sh tests/support/compiler-words.sh "$id/tests/support/" 2> /dev/null
for p in base hello; do printf 'object Main { def main(args: Array[String]): Unit = println("%s") }\n' "$p" > "$id/tests/cases/$p.scala"; done
lists() { printf '# test\tverdict\tthe other ways\tthe first line of the difference\nbase\tpass\t-\t\nhello\t%s\t-\t\n' "$1" | tee "$id/tests/board/suites/cases.tsv" > "$id/tests/board/suites/jvm.tsv"; }
lists pass
# a launch that did not run on both sides is no identical program, its differs line its one result, a jar's build too
STANDIN_KILL=hello timeout 200 bash "$id/tests/support/identity.sh" "$standin" "$standin" "$oc/id-out" js,jvm > "$oc/identity.log" 2>&1
code=$?
check "outcomes: identity counts no program identical whose runs did not run on both sides, a jar's build too" "$oc/identity.log" eval '[ $code = 1 ] &&
  grep -q "^differs: js hello (did not run: ref:137 new:137)$" "$oc/identity.log" &&
  grep -q "^differs: jvm hello (did not run: ref:137 new:137)$" "$oc/identity.log" &&
  grep -q "^identity js: 1 of 2 programs identical (1 built on both sides, 0 failed alike of 0 the lists allow), 1 differing, 0 not run$" "$oc/identity.log" &&
  grep -q "^identity jvm: 1 of 2 programs identical (1 built on both sides, 0 failed alike of 0 the lists allow), 1 differing, 0 not run$" "$oc/identity.log" &&
  grep -q "^identity self-test: [0-9]* of [0-9]* planted bad records failed$" "$oc/identity.log" &&
  ! grep -q "^FAIL" "$oc/identity.log"'
# a run whose every build fails alike is void: its canary does not build with the reference
STANDIN_FAIL=all timeout 200 bash "$id/tests/support/identity.sh" "$standin" "$standin" "$oc/id-out" js,jvm > "$oc/identity-void.log" 2>&1
code=$?
check "outcomes: identity of every build failing alike is void, its kinds' programs not run" "$oc/identity-void.log" eval '[ $code = 1 ] &&
  grep -q -x "VOID identity js: the canary base does not build with the reference binary: error: cannot open scala-library.jar" "$oc/identity-void.log" &&
  grep -q -x "VOID identity jvm: the canary base does not build with the reference binary: error: cannot open scala-library.jar" "$oc/identity-void.log" &&
  ! grep -q -E "^(identity (js|jvm):|differs)" "$oc/identity-void.log" && [ ! -e "$oc/id-out/js.results" ]'
# a program the lists pass failed alike fails the run, named; one they fail is counted
STANDIN_FAIL=hello timeout 200 bash "$id/tests/support/identity.sh" "$standin" "$standin" "$oc/id-out" js > "$oc/identity-beyond.log" 2>&1
code=$?
check "outcomes: identity fails on a program failed alike that the lists say builds, naming it" "$oc/identity-beyond.log" eval '[ $code = 1 ] &&
  grep -q -x "identity js: 2 of 2 programs identical (1 built on both sides, 1 failed alike of 0 the lists allow), 0 differing, 0 not run" "$oc/identity-beyond.log" &&
  grep -q -x "FAIL identity js: 1 programs failed alike that the lists say build: hello" "$oc/identity-beyond.log"'
lists fail
STANDIN_FAIL=hello timeout 200 bash "$id/tests/support/identity.sh" "$standin" "$standin" "$oc/id-out" js > "$oc/identity-allowed.log" 2>&1
code=$?
check "outcomes: identity passes a program failed alike that the lists fail, counting it" "$oc/identity-allowed.log" eval '[ $code = 0 ] &&
  grep -q -x "identity js: 2 of 2 programs identical (1 built on both sides, 1 failed alike of 1 the lists allow), 0 differing, 0 not run" "$oc/identity-allowed.log" &&
  ! grep -q "^FAIL" "$oc/identity-allowed.log"'
lists pass
# identity: a program not run for want of its jars fails the run, unless IDENTITY_SKIPS lists it; a FAIL under TEQ_GATE.
# Its jar is a library one (tests/support/jars.sh's maven_jar) under an empty cache, the machine's want of it.
printf '// jars: zio-jvm\nobject Lonely\n' > "$id/tests/cases/lonely.scala"
COURSIER_CACHE=$oc/empty-cache timeout 200 bash "$id/tests/support/identity.sh" "$standin" "$standin" "$oc/id-out" js > "$oc/identity-jars.log" 2>&1
code=$?
check "outcomes: identity fails on a program not run for want of its jars, naming it" "$oc/identity-jars.log" eval '[ $code = 1 ] &&
  grep -q "^not run js lonely: jars missing: zio-jvm$" "$oc/identity-jars.log" &&
  grep -q "^identity js: 2 of 3 programs identical (2 built on both sides, 0 failed alike of 1 the lists allow), 0 differing, 1 not run (jars missing)$" "$oc/identity-jars.log" &&
  ! grep -q "^FAIL" "$oc/identity-jars.log"'
printf 'js lonely\n' > "$oc/identity-skips"
COURSIER_CACHE=$oc/empty-cache IDENTITY_SKIPS=$oc/identity-skips timeout 200 bash "$id/tests/support/identity.sh" "$standin" "$standin" "$oc/id-out" js > "$oc/identity-skips.log" 2>&1
code=$?
check "outcomes: identity passes a program not run that IDENTITY_SKIPS lists" "$oc/identity-skips.log" eval '[ $code = 0 ] &&
  grep -q "^not run js lonely: jars missing: zio-jvm (listed in IDENTITY_SKIPS)$" "$oc/identity-skips.log"'
COURSIER_CACHE=$oc/empty-cache TEQ_GATE=1 timeout 200 bash "$id/tests/support/identity.sh" "$standin" "$standin" "$oc/id-out" js > "$oc/identity-gate.log" 2>&1
code=$?
check "outcomes: identity under TEQ_GATE fails a program not run with a FAIL line" "$oc/identity-gate.log" eval '[ $code = 1 ] &&
  grep -q "^FAIL identity js: 1 programs not run for want of their jars, a gate.s want of what it needs$" "$oc/identity-gate.log"'
# a name that names no jar (neither a library's nor one the tree builds) is the program's own error: red by its own
# words, never a program not run, whatever IDENTITY_SKIPS lists
printf '// jars: nosuch\nobject Lonely\n' > "$id/tests/cases/lonely.scala"
IDENTITY_SKIPS=$oc/identity-skips timeout 200 bash "$id/tests/support/identity.sh" "$standin" "$standin" "$oc/id-out" js > "$oc/identity-unknown.log" 2>&1
code=$?
check "outcomes: identity fails on a program whose jar name names no jar, by that name, never as not run" "$oc/identity-unknown.log" eval '[ $code = 1 ] &&
  grep -q "^FAIL lonely: unknown jar: nosuch$" "$oc/identity-unknown.log" &&
  ! grep -q "fixture not built" "$oc/identity-unknown.log" && ! grep -q "^not run" "$oc/identity-unknown.log"'
# jars.sh knows the names it builds by bash's own listing of jar_build (jar_builds): that listing gives the arms the
# source writes, every one, on this bash; a library name is known, an unknown one and an empty one are not
(
  scratch=$oc/known-names; mkdir -p "$scratch"
  . tests/support/jars.sh
  set -f
  jar_builds fixtures; echo "fixtures builds: $?"
  printf '%s\n' $JAR_BUILT_NAMES | sort > "$oc/known-listed.txt"
  sed -n '/^jar_build() {$/,/^}$/p' tests/support/jars.sh | sed '1d' | sed -n 's/^ *\([^ #*][^ ]*\)) .*/\1/p' | sort > "$oc/known-written.txt"
  echo "listed $(wc -l < "$oc/known-listed.txt"), written $(wc -l < "$oc/known-written.txt")"
  jar_known zio-jvm; echo "zio-jvm known: $?"
  jar_known nosuch; echo "nosuch known: $?"
  jar_known ""; echo "empty known: $?"
) > "$oc/known-names.log" 2>&1
check "outcomes: jars.sh reads every arm of jar_build's dispatch as a name it builds, on this bash; a library name is known, no other" "$oc/known-names.log" eval '
  grep -q -x "fixtures builds: 0" "$oc/known-names.log" && cmp -s "$oc/known-listed.txt" "$oc/known-written.txt" &&
  [ "$(wc -l < "$oc/known-written.txt")" -gt 50 ] && grep -q -x "zio-jvm known: 0" "$oc/known-names.log" &&
  grep -q -x "nosuch known: 1" "$oc/known-names.log" && grep -q -x "empty known: 1" "$oc/known-names.log"'
# workers: a check whose command did not run fails it, never an absent pattern's pass
mkdir -p "$oc/killed-teq" && printf '#!/bin/bash\n[ "$1" = --help ] && exit 0\nkill -9 $$\n' > "$oc/killed-teq/teq" && chmod +x "$oc/killed-teq/teq"
(
  pass=0; fail=0
  said_fail() { echo "FAIL $1"; }
  source <(sed -n '/^bad() {/,/^}/p; /^# not_ran <code>/,/^not_ran/p; /^said_why=$/p; /^saw() {/,/^}/p' tests/workers.sh)
  TEQ=$oc/killed-teq/teq
  source <(sed -n '/^for p in tests\/cases\/charsequence_release.scala/,/^done/p' tests/workers.sh)
  echo "counts: pass=$pass fail=$fail"
) > "$oc/workers.log" 2>&1
check "outcomes: a workers check whose command did not run fails, with its reason" "$oc/workers.log" eval '
  grep -q -x "counts: pass=0 fail=6" "$oc/workers.log" && [ "$(grep -c "(its command did not run: exit 137)$" "$oc/workers.log")" = 6 ]'

fi
if piece_has pending-cases; then
piece_ran pending-cases
# The pending cases' runner (tests/run.sh --dir) on a tree of its own: its scripts, the directory tests/pc, a list and
# a board row of its own, a list of the programs recorded not runnable. The binary is TEQ, a run's bound five seconds.
# - a listed failure is bound to what it did (tests/support/pending.py --bound): the list written by --add holds its
#   kind, exit and observation; the review's plants, the listed program replaced by one printing 999, one refused for
#   a type error, one that throws, one that never ends and one printing another wrong output, each fail the run as
#   failing another way, by the whole run and by a run of that program alone (TEQ_CASES, --partial); --update binds
#   it anew, said; a compiler that cannot start fails the run, listed or not, and --update writes nothing of it;
# - a program without its expectation fails the run unless tests/support/not-runnable.txt names it, where it is
#   skipped in the words the gate's rule admits; the earlier words are refused.
pt=$work/pc-tree
mkdir -p "$pt/tests/support" "$pt/tests/pending" "$pt/tests/board/suites" "$pt/tests/pc" "$work/pc-tmp"
cp tests/run.sh tests/gate.sh "$pt/tests/" && cp tests/support/jars.sh tests/support/cases.sh tests/support/pending.py "$pt/tests/support/"
printf 'pc/kept\tkept by name for the cell, its reason here\n' > "$pt/tests/support/not-runnable.txt"
# pc <name> [env...] -- [run.sh flags...]: the suite run on the tree, its exit in pc-<name>.code, its output pc-<name>.log
pc() {
  local name=$1 envs=()
  shift
  while [ $# -gt 0 ] && [ "$1" != -- ]; do envs+=("$1"); shift; done
  [ $# = 0 ] || shift
  (cd "$pt" && env TEQ="$TEQ" TEQ_TEST_TIMEOUT=5 TMPDIR="$work/pc-tmp" "${envs[@]}" timeout 300 bash tests/run.sh --dir=tests/pc "$@") > "$work/pc-$name.log" 2>&1
  echo $? > "$work/pc-$name.code"
}
said_pc() { [ "$(cat "$work/pc-$1.code")" = "$2" ] && grep -q -- "$3" "$work/pc-$1.log"; }
told_pc() { echo "$1: exit $(cat "$work/pc-$1.code"), $2 wanted: $(grep -v '^ ' "$work/pc-$1.log" | tail -2 | tr '\n' ' ' | cut -c1-300)" >> "$work/pc-bound.log"; }
: > "$work/pc-bound.log"
printf '@main def run(): Unit = println(42)\n' > "$pt/tests/pc/ok.scala" && printf '42\n' > "$pt/tests/pc/ok.expected"
printf '@main def run(): Unit = println("wrong")\n' > "$pt/tests/pc/listed.scala" && printf 'right\n' > "$pt/tests/pc/listed.expected"
pc record -- --add
said_pc record 0 'failing tests written into tests/pending/pc.txt' || told_pc record "0 and the failure written"
grep -qx "listed	wrong output, exit 0, observation [0-9a-f]\{12\}" "$pt/tests/pending/pc.txt" ||
  echo "the listed failure is not bound to its observation: $(cat "$pt/tests/pending/pc.txt" 2> /dev/null)" >> "$work/pc-bound.log"
pc plain
said_pc plain 0 'pc: 1 pass, 1 fail as tests/pending/pc.txt lists' || told_pc plain "0, as listed"
cp "$pt/tests/pending/pc.txt" "$work/pc-list.kept" && cp "$pt/tests/pc/listed.scala" "$work/pc-listed.kept"
for plant in \
  'wrong-999|wrong output, exit 0|@main def run(): Unit = println(999)' \
  'refused|refused, exit 1|@main def run(): Unit = { val x: Int = "bad"; println(x) }' \
  'crashed|crashed, exit 1|@main def run(): Unit = throw new RuntimeException("planted exception")' \
  'timed-out|timed out, exit 124|@main def run(): Unit = { while true do (); () }' \
  'changed|wrong output, exit 0|@main def run(): Unit = println("changed wrong output")'; do
  IFS='|' read -r name kind src <<< "$plant"
  printf '%s\n' "$src" > "$pt/tests/pc/listed.scala"
  pc "$name"
  said_pc "$name" 1 "now: $kind, observation" && grep -q 'fail another way' "$work/pc-$name.log" || told_pc "$name" "1, failing another way as $kind"
  cmp -s "$pt/tests/pending/pc.txt" "$work/pc-list.kept" || echo "$name: the plain run changed the list" >> "$work/pc-bound.log"
done
printf '@main def run(): Unit = println(999)\n' > "$pt/tests/pc/listed.scala"
pc partial TEQ_CASES=listed
said_pc partial 1 'fail another way' || told_pc partial "1, failing another way (a run of the program alone)"
pc rebind -- --update
said_pc rebind 0 'bound anew in tests/pending/pc.txt: listed: wrong output, exit 0, observation' || told_pc rebind "0, bound anew"
cmp -s "$pt/tests/pending/pc.txt" "$work/pc-list.kept" && echo "rebind: the list kept its old note" >> "$work/pc-bound.log"
cp "$work/pc-listed.kept" "$pt/tests/pc/listed.scala" && cp "$work/pc-list.kept" "$pt/tests/pending/pc.txt"
pc cannot-start TEQ="$work/pc-tmp/no-such-teq"
said_pc cannot-start 1 'failed as no kind a list takes' || told_pc cannot-start "1, no kind"
pc cannot-start-update TEQ="$work/pc-tmp/no-such-teq" -- --update
said_pc cannot-start-update 1 'cannot start, exit 127' && cmp -s "$pt/tests/pending/pc.txt" "$work/pc-list.kept" || told_pc cannot-start-update "1, the list unchanged"
# node's own lines of a thrown run's report leave the observation by their place alone: a listed program that throws,
# its message changed, fails another way; one that prints lines of node's two shapes itself before it throws keeps
# them, its printed frame changed failing another way
throws() { printf '@main def run(): Unit = { %s throw new RuntimeException("%s") }\n' "$1" "$2" > "$pt/tests/pc/listed.scala"; }
shaped='println("    at Module._compile (node:internal/modules/cjs/loader:%s)"); println(""); println("Node.js v1.0.0");'
throws "" "first message"
pc throw-bound -- --update
grep -qx "listed	crashed, exit 1, observation [0-9a-f]\{12\}" "$pt/tests/pending/pc.txt" || told_pc throw-bound "the throw bound as crashed"
throws "" "second message"
pc throw-message
said_pc throw-message 1 'fail another way' || told_pc throw-message "1, a throw of another message failing another way"
throws "$(printf "$shaped" 1:1)" "m"
pc shaped-bound -- --update
throws "$(printf "$shaped" 2:2)" "m"
pc shaped-changed
said_pc shaped-changed 1 'fail another way' || told_pc shaped-changed "1, the program's own node-shaped line kept in its observation"
cp "$work/pc-listed.kept" "$pt/tests/pc/listed.scala" && cp "$work/pc-list.kept" "$pt/tests/pending/pc.txt"
# a program without its expectation: unnamed, it fails; named, it is skipped as recorded, which the gate admits
printf '@main def run(): Unit = println(42)\n' > "$pt/tests/pc/p.scala"
printf '@main def run(): Unit = println(42)\n' > "$pt/tests/pc/kept.scala"
pc missing
said_pc missing 1 'FAIL p (no .expected beside it, and tests/support/not-runnable.txt does not name pc/p)' || told_pc missing "1, p failing"
grep -qx 'skip kept: recorded not runnable (tests/support/not-runnable.txt)' "$work/pc-missing.log" && [ -z "$(lacking "$work/pc-missing.log")" ] ||
  echo "kept: not skipped as recorded in the words the gate admits: $(grep '^skip' "$work/pc-missing.log")" >> "$work/pc-bound.log"
check "pending cases: a listed program bound to what it did (999, a refusal, a throw, a loop, another output each failing another way, whole and alone; --update binds anew; no compiler is no kind, never written; node's own report lines left out by their place, a program's own kept); a missing expectation fails unless recorded not runnable" \
  "$work/pc-bound.log" eval '[ ! -s "$work/pc-bound.log" ]'

fi
if piece_has tools; then
piece_ran tools
# The gate's cs and scala-cli (bench/actions/tools.sh), never coursier/setup-action, which resolved its apps channel on
# Maven Central in every job: copies of the script whose digests are stand-in archives' (both, or cs's alone), against a
# curl answering 429 for its first tries (or hanging on its first) and then serving the archive its URL names, uname's
# stand-in an x86-64 Linux (or another system).
check "tools: the workflow without coursier/setup-action" /dev/null eval '! grep -q coursier/setup-action .github/workflows/gate.yml'
check "tools: three tries a download, 10 s apart, each bounded at 120 s, within the workflow's 900 s" /dev/null \
  eval 'grep -qx "attempts=3" bench/actions/tools.sh && grep -qxF "delay=\${TOOLS_RETRY_DELAY:-10}" bench/actions/tools.sh &&
    grep -qxF "try=\${TOOLS_TRY_SECONDS:-120}" bench/actions/tools.sh && [ "$(grep -c "run: timeout 900 bench/actions/tools.sh" .github/workflows/gate.yml)" = 2 ]'
t=$work/tools
mkdir -p "$t/bin" "$t/other" "$t/files"
printf '#!/bin/sh\necho cs stand-in\n' | gzip > "$t/files/cs.gz"
printf '#!/bin/sh\necho scala-cli stand-in\n' | gzip > "$t/files/scala-cli.gz"
digest() { python3 -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$1"; }
cs_stand_in="s/^cs_sha256=.*/cs_sha256=$(digest "$t/files/cs.gz")/"
sed -e "$cs_stand_in" -e "s/^scala_cli_sha256=.*/scala_cli_sha256=$(digest "$t/files/scala-cli.gz")/" bench/actions/tools.sh > "$t/tools.sh"
sed -e "$cs_stand_in" bench/actions/tools.sh > "$t/cs-only.sh"
cp bench/actions/tools.sh "$t/pinned.sh"
check "tools: the copies differ from the script by their stand-in digests alone (two, one)" /dev/null \
  eval '[ "$(diff bench/actions/tools.sh "$t/tools.sh" | grep -c "^> ") $(diff bench/actions/tools.sh "$t/cs-only.sh" | grep -c "^> ")" = "2 1" ]'
printf '#!/bin/sh\ncase "$1" in -m) echo x86_64 ;; -s) echo Linux ;; *) exec %s "$@" ;; esac\n' "$(command -v uname)" > "$t/bin/uname"
printf '#!/bin/sh\ncase "$1" in -m) echo arm64 ;; -s) echo Darwin ;; *) exec %s "$@" ;; esac\n' "$(command -v uname)" > "$t/other/uname"
cat > "$t/bin/curl" << 'EOF'
#!/bin/bash
out= url=
while [ $# -gt 0 ]; do case $1 in -*o) out=$2; shift 2 ;; -*) shift ;; *) url=$1; shift ;; esac; done
echo "$url" >> "$TOOLS_T/urls"
python3 -c 'import time; print(time.time())' >> "$TOOLS_T/times"
if [ -e "$TOOLS_T/hang" ]; then rm -f "$TOOLS_T/hang"; exec sleep 300; fi
n=$(cat "$TOOLS_T/fails")
if [ "$n" -gt 0 ]; then echo $((n - 1)) > "$TOOLS_T/fails"; echo "curl: (22) The requested URL returned error: 429" >&2; exit 22; fi
case $url in
  */cs-x86_64-pc-linux.gz) cp "$TOOLS_T/files/cs.gz" "$out" ;;
  */scala-cli-x86_64-pc-linux.gz) cp "$TOOLS_T/files/scala-cli.gz" "$out" ;;
  *) exit 22 ;;
esac
EOF
cp "$t/bin/curl" "$t/other/curl"
chmod +x "$t/bin/uname" "$t/bin/curl" "$t/other/uname" "$t/other/curl" "$t/tools.sh" "$t/cs-only.sh" "$t/pinned.sh"
# tools_run <script> <429s before a serve> <dir>: the script's exit in $code, its stderr in $t/err, the URLs asked in
# $t/urls and the times of the asks in $t/times, the lines added to GITHUB_PATH in $t/path; the delay between tries
# $run_delay (0), each try's bound $run_try (30), the stand-ins of $run_bin ($t/bin).
tools_run() {
  echo "$2" > "$t/fails"
  : > "$t/urls"
  : > "$t/times"
  : > "$t/path"
  PATH="${run_bin:-$t/bin}:$PATH" TOOLS_T=$t TOOLS_RETRY_DELAY=${run_delay:-0} TOOLS_TRY_SECONDS=${run_try:-30} GITHUB_PATH=$t/path \
    timeout 60 "$1" "$3" > /dev/null 2> "$t/err"
  code=$?
}
pinned_urls="https://github.com/VirtusLab/scala-cli/releases/download/v$(sed -n 's/^scala_cli_version=//p' bench/actions/tools.sh)/scala-cli-x86_64-pc-linux.gz https://github.com/coursier/coursier/releases/download/v$(sed -n 's/^cs_version=//p' bench/actions/tools.sh)/cs-x86_64-pc-linux.gz "
tools_run "$t/tools.sh" 2 "$t/d1"
check "tools: two 429s, then both served and unpacked, runnable" "$t/err" \
  eval '[ $code = 0 ] && [ "$("$t/d1/cs") / $("$t/d1/scala-cli")" = "cs stand-in / scala-cli stand-in" ]'
check "tools: the pinned releases asked, four times (the two refused asked again)" "$t/urls" \
  eval '[ "$(sort -u "$t/urls" | tr "\n" " ")" = "$pinned_urls" ] && [ "$(wc -l < "$t/urls" | tr -d " ")" = 4 ]'
check "tools: the directory added to GITHUB_PATH" "$t/path" eval '[ "$(cat "$t/path")" = "$(cd "$t/d1" && pwd)" ]'
tools_run "$t/tools.sh" 3 "$t/d2"
check "tools: three 429s, the bound: exit 1, said, nothing installed nor added to GITHUB_PATH" "$t/err" \
  eval '[ $code = 1 ] && grep -q "cs-x86_64-pc-linux.gz could not be fetched in 3 attempts" "$t/err" && [ -z "$(ls "$t/d2")" ] && [ ! -s "$t/path" ]'
tools_run "$t/pinned.sh" 0 "$t/d3"
check "tools: cs of another digest refused, said, nothing installed nor added" "$t/err" \
  eval '[ $code = 1 ] && grep -qF "cs-x86_64-pc-linux.gz'"'"'s digest is not the pinned $(sed -n "s/^cs_sha256=//p" bench/actions/tools.sh)" "$t/err" && [ -z "$(ls "$t/d3")" ] && [ ! -s "$t/path" ]'
tools_run "$t/cs-only.sh" 0 "$t/d4"
check "tools: cs served, scala-cli of another digest refused, said, nothing of it installed nor added" "$t/err" \
  eval '[ $code = 1 ] && grep -qF "scala-cli-x86_64-pc-linux.gz'"'"'s digest is not the pinned $(sed -n "s/^scala_cli_sha256=//p" bench/actions/tools.sh)" "$t/err" && [ "$(ls "$t/d4")" = cs ] && [ ! -s "$t/path" ]'
touch "$t/hang"
run_try=2 tools_run "$t/tools.sh" 0 "$t/d5"
check "tools: a try that hangs is given up at its bound and tried again" "$t/err" \
  eval '[ $code = 0 ] && grep -q "cs-x86_64-pc-linux.gz not fetched (attempt 1 of 3)" "$t/err" && [ "$(wc -l < "$t/urls" | tr -d " ")" = 3 ] && [ -x "$t/d5/scala-cli" ]'
run_delay=1 tools_run "$t/tools.sh" 2 "$t/d6"
check "tools: the tries a delay apart" "$t/times" \
  eval '[ $code = 0 ] && python3 -c "import sys; t = [float(l) for l in open(sys.argv[1])]; sys.exit(0 if len(t) == 4 and t[1] - t[0] >= 0.9 and t[2] - t[1] >= 0.9 else 1)" "$t/times"'
run_bin=$t/other tools_run "$t/tools.sh" 0 "$t/d7"
check "tools: another system refused, said, nothing asked, installed nor added" "$t/err" \
  eval '[ $code = 1 ] && grep -q "for x86-64 Linux alone, not Darwin arm64" "$t/err" && [ ! -s "$t/urls" ] && [ ! -e "$t/d7" ] && [ ! -s "$t/path" ]'
mkdir -p "$t/d8/scala-cli"
tools_run "$t/tools.sh" 0 "$t/d8"
check "tools: a directory where a tool goes refused, said, nothing asked, installed nor added" "$t/err" \
  eval '[ $code = 1 ] && grep -q "d8/scala-cli is a directory, where the scala-cli binary goes" "$t/err" && [ ! -s "$t/urls" ] && [ "$(ls "$t/d8")" = scala-cli ] && [ -z "$(ls "$t/d8/scala-cli")" ] && [ ! -s "$t/path" ]'

# A watch suite's edited file (tests/support/sessions.sh `case_files`): a case whose sources are nested gives its first
# nested file and a case with none gives nothing; each watch runner takes its sources so and reds a case with none.
cf=$work/case-files
mkdir -p "$cf/nested/a" "$cf/nested/b" "$cf/none" && touch "$cf/nested/b/Use.scala" "$cf/nested/a/Lib.scala"
check "tools: a watch suite edits a nested case's first source and reds a case with none" /dev/null eval '
  [ "$(. tests/support/sessions.sh; case_files "$cf/nested" | head -1)" = "$cf/nested/a/Lib.scala" ] &&
  [ -z "$(. tests/support/sessions.sh; case_files "$cf/none")" ] &&
  ( for r in tests/jvm-watch.sh tests/split-watch.sh; do grep -qF "sources=\$(case_files \"\$src\")" $r &&
      grep -qF "|| { bad \"\$name: no source file to edit\";" $r || exit 1; done )'
fi
if piece_has members-self; then
piece_ran members-self
# tests/members' judge on its planted records, compilers, recorder and tables (tests/members/run.sh --self-test): every
# plant refused for its own reason, as the suite's last line names them.
check "members: the self-test refuses every planted record, compiler, recorder and table" "$work/members-self.log" \
  eval 'timeout 600 tests/members/run.sh --self-test > "$work/members-self.log" 2>&1 &&
    grep -q "^members self-test: missing rejected, .*, compiler and recorder plants passed; ran [1-9][0-9]* record plants against one collection, [1-9][0-9]* compiler and recorder plants through their wrappers, [1-9][0-9]* table plants$" "$work/members-self.log"'
fi
if piece_has ref-form-self; then
piece_ran ref-form-self
# tests/ref-form's judge on its planted records, compilers and recorder (tests/ref-form.sh --self-test): every record
# plant refused with its exit, and the compiler and recorder plants passed.
check "ref-form: the self-test refuses every planted record, compiler and recorder" "$work/ref-form-self.log" \
  eval 'timeout 300 tests/ref-form.sh --workers 8 --self-test > "$work/ref-form-self.log" 2>&1 &&
    grep -q "^self-test: clean control passed, [0-9]*/[0-9]* record plants rejected, compiler and recorder plants passed$" "$work/ref-form-self.log"'
fi
if piece_has library-vals-self; then
piece_ran library-vals-self
# tests/library-vals' judge on its planted records, judged against one collection of the corpus, and on its compilers,
# recorder and empty cell set (tests/library-vals/run.sh --self-test): every plant refused for its own reason.
check "library-vals: the self-test refuses every planted record, compiler and recorder" "$work/library-vals-self.log" \
  eval 'timeout 600 tests/library-vals/run.sh --self-test > "$work/library-vals-self.log" 2>&1 &&
    grep -q "^library-vals self-test: rejected missing, .*, compiler; ran [1-9][0-9]* record plants against one collection, [1-9][0-9]* compiler and recorder plants through their wrappers, [1-9][0-9]* green plants$" "$work/library-vals-self.log"'
fi
if piece_has tail; then
piece_ran tail
# The first words' readers are master's code, fed the head's output rendered back whole (rewording.render_stream): the
# rendered stream is master's byte for byte, and each reader decides on it as on master's (run.py's bucket and its
# source line, the typing harness's category, the parser's normalised lines, the app oracle's record); a backticked
# term named `type Widget` reads as the missing type (a row, pinned). tests/run_errors.sh holds a placed expectation
# by a diagnostic's header alone.
wd=$work/words
mkdir -p "$wd"
cat > "$wd/readers.py" <<'PY'
import importlib.util, json, sys
sys.argv = ['run.py']
for d in ('tests/scala3-typing', 'tests/scala3', 'tests/support'):
    sys.path.insert(0, d)
import run as R, harness as H, rewording as W
def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
P, A = load('parser_run', 'tests/parser/run.py'), load('app_diagnostics', 'bench/app/diagnostics.py')
def out(msg, src, col):
    return f'p.scala:1:{col}: error: {msg}\n  {src}\n  {" " * (col - 1)}^\n1 error found\n'
def decisions(o):
    first = next(m for m in (H.DIAG.match(l) for l in o.splitlines()) if m)
    return (R.bucket_of(*R.first_error(o)), R.first_error(o)[1], H.normalise(first.group(5)),
            sorted(P.normalise(m['path'], 1, 1, m['severity'], m['message']) for m in map(P.DIAG.match, o.splitlines()) if m))
def app(msg):
    r = A.record('teq', 'files', '.', '.', '/nowhere', {'file': 'p.scala', 'line': 1, 'col': 1, 'severity': 'error', 'message': msg})
    return r['category'], r['payload'], r['message']
cases = (('a missing type of two words', 'type Two Words not found', 'Not found: type Two Words', 'val b: `Two Words` = ???', 8),
         ('a backticked term', 'not found: two words', 'Not found: two words', 'val a = `two words`', 9),
         ('a mismatch whose literal holds the delimiter', 'type mismatch: found "a, required B", required Int', 'Found:    "a, required B"\nRequired: Int', 'val x: Int = "a, required B"', 14),
         ('a mismatch over a null source line', 'type mismatch: found "oops", required Int', 'Found:    "oops"\nRequired: Int', 'val x: Int = { val a = null; "oops" }', 30),
         ('a message of several lines, the same words', 'None of the overloaded alternatives of method area with types\n (r: Int): Int\n (w: Int, h: Int): Int\nmatch arguments ()', 'None of the overloaded alternatives of method area with types\n (r: Int): Int\n (w: Int, h: Int): Int\nmatch arguments ()', 'area()', 3))
for name, old, new, src, col in cases:
    o, n = out(old, src, col), out(new, src, col)
    rendered = W.render_stream(n)
    ok = rendered == o and decisions(rendered) == decisions(o) and app(new) == app(old)
    print(('ok ' if ok else 'FAIL ') + name)
o, n = out('not found: type Widget', 'val x = `type Widget`', 9), out('Not found: type Widget', 'val x = `type Widget`', 9)
d_old, d_new = decisions(o), decisions(W.render_stream(n))
print(('ok ' if (d_old[0], d_new[0], d_old[2], d_new[2]) == (('gap', 'standard library'), ('gap', 'typing'), 'not found: {}', 'type {} not found') else 'FAIL ')
      + 'a term named `type Widget`, read as the missing type (a row, pinned)')
# A row, pinned: two context bounds of one type and place (`def m[A: Need, B: Need]`, `m[Int, Int]`): master named the
# second `evidence$2`, which the new line does not hold; a reader renders both `evidence$1`. run.py and the harness
# read the first error alike, the parser's lines differ.
two = lambda a, b: f'p.scala:3:20: error: {a}\n  val x = m[Int, Int]\n                   ^\np.scala:3:20: error: {b}\n  val x = m[Int, Int]\n                   ^\n2 errors found\n'
o = two('no given instance of type Need[Int] was found for parameter evidence$1', 'no given instance of type Need[Int] was found for parameter evidence$2')
nw = two('No given instance of type Need[Int] was found for a context parameter of method m', 'No given instance of type Need[Int] was found for a context parameter of method m')
d_old, d_new = decisions(o), decisions(W.render_stream(nw))
print(('ok ' if (d_old[0], d_old[2]) == (d_new[0], d_new[2]) and d_old[3] != d_new[3] else 'FAIL ')
      + 'two context bounds of one type and place: the first error read alike, the second\'s evidence$2 a row (pinned)')
PY
timeout 60 python3 -B "$wd/readers.py" > "$wd/readers.log" 2>&1
check "words: master's readers on the head's output rendered back decide as on master's, a term named \`type Widget\` the pinned row" "$wd/readers.log" eval '
  [ "$(grep -c "^ok " "$wd/readers.log")" = 7 ] && ! grep -q -v "^ok " "$wd/readers.log"'
held_of() {
  local expected=$1 out=$2 held
  eval "$(sed -n '/^    if \[\[ \$expected =~ /,/^    fi$/p' tests/run_errors.sh)"
  echo "${held:-none}"
}
out='tests/errors/p.scala:1:14: error: Found:    "1:14: error: type mismatch"
Required: Int
  val x: Int = "1:14: error: type mismatch"
               ^^^^^^^^^^^^^^^^^^^^^^^^^^^'
check "words: a placed expectation is held by a diagnostic's header, never by its text inside a quoted value" /dev/null eval '
  [ "$(held_of "1:14: error: type mismatch" "$out")" = none ] && [ "$(held_of "1:14: error: Found:    \"1:14" "$out")" = held ] &&
  [ "$(held_of "p.scala:1:14: error: Found:" "$out")" = held ] && [ "$(held_of "Required: Int" "$out")" = held ]'

# The workflow's jobs as tests/support/workflow-jobs.py reads them, failing closed: the gate's matrix with every
# row's keys reversed reads the same suites by job, and a matrix of an axis and an `exclude` is refused.
check "workflow-jobs: the gate's matrix read in any key order, a form the reader does not handle refused" "$work/workflow-jobs.log" \
  eval 'python3 tests/support/workflow-jobs.py --self-test > "$work/workflow-jobs.log" 2>&1'
# The judge of tests/workers.sh's refused reads (tests/support/refused_reads.py) on planted records: the property at
# every read a build reaches, a read no build reaches said and not failed; red for a build not one worker's, a refused
# read not typed again, a count past the read with no refusal, five builds without a count, nothing reached.
check "refused reads: the judge's planted records judged as they must be" "$work/refused-reads.log" \
  eval 'python3 tests/support/refused_reads.py --self-test > "$work/refused-reads.log" 2>&1'
# Every line the gate deals to the shards has its row in tests/gate-times.txt (tests/support/gate_rows.py): a line
# without one is dealt as 120 s, whatever it takes. Its check on planted lists first, then the tree's own.
check "gate's rows: every line dealt to the shards has its row in tests/gate-times.txt" "$work/gate-rows.log" \
  eval 'python3 tests/support/gate_rows.py --self-test > "$work/gate-rows.log" 2>&1 && python3 tests/support/gate_rows.py tests/gate.sh tests/gate-times.txt >> "$work/gate-rows.log" 2>&1'
# A comparison job left running by an aborted gate, on the machine a later gate's job starts on (tests/gate.sh's
# earlier_job): ended with every process under it (its child's child among them), a process its pid file names whose
# command is not a job's left alone (a pid
# the system gave another process since); and a job's end (tests/gate-compare.sh's finish) removes the pid file while
# it is its own, and leaves a later job's.
ej=$work/earlier-job
mkdir -p "$ej/out/compare"
eval "$(sed -n "/^read -r -d '' earlier_job << 'EOF'/,/^EOF\$/p" tests/gate.sh)"
(exec -a "bash out/compare/gate-compare.sh" bash -c 'bash -c "sleep 300 & echo \$! > $1; wait" & wait' - "$ej/grandchild") &
fake=$!
sleep 1
echo $fake > "$ej/out/compare/pid"
ej_said=$(cd "$ej" && bash -c "$earlier_job")
sleep 1
if kill -0 $fake 2> /dev/null; then ej_fake=alive; kill $fake; else ej_fake=ended; fi
grandchild=$(cat "$ej/grandchild" 2> /dev/null)
if [ -n "$grandchild" ] && kill -0 "$grandchild" 2> /dev/null; then ej_grand=alive; kill "$grandchild"; else ej_grand=ended; fi
sleep 300 &
other=$!
echo $other > "$ej/out/compare/pid"
ej_other_said=$(cd "$ej" && bash -c "$earlier_job")
if kill -0 $other 2> /dev/null; then ej_other=alive; else ej_other=ended; fi
kill $other 2> /dev/null
eval "$(sed -n '/^finish() {/p' tests/gate-compare.sh)"
echo 1 > "$ej/out/compare/pid"
(out=$ej/out/compare status=$ej/out/compare/status; finish 0) > /dev/null 2>&1
ej_later=$([ -s "$ej/out/compare/pid" ] && echo kept || echo removed)
(out=$ej/out/compare status=$ej/out/compare/status; echo $$ > "$out/pid"; finish 0) > /dev/null 2>&1
ej_own=$([ -e "$ej/out/compare/pid" ] && echo kept || echo removed)
echo "fake $ej_fake ($ej_said), its child's child ${grandchild:-unread} $ej_grand; unrelated $ej_other ($ej_other_said); a later job's pid file $ej_later; its own $ej_own" > "$work/earlier-job.log"
check "comparison: an aborted gate's job ended at a later gate's start, another process left, a job's end removing its own pid file alone" "$work/earlier-job.log" \
  eval '[ $ej_fake = ended ] && [ -n "$grandchild" ] && [ $ej_grand = ended ] && [ "$ej_said" = "an earlier gate'"'"'s job ended: pid $fake" ] && [ $ej_other = alive ] && [ -z "$ej_other_said" ] &&
    [ $ej_later = kept ] && [ $ej_own = removed ]'

# The table of inline methods called through an export from a third module (tests/support/export_inline.py, run
# by tests/support/export-inline.sh): its templates and its judge over planted tables.
check "export-inline: the table's templates and its judge's planted tables judged as they must be" "$work/export-inline.log" \
  eval 'python3 tests/support/export_inline.py --self-test > "$work/export-inline.log" 2>&1'

# The table of an omitted default argument called through an export (tests/support/export_default.py, run by
# tests/support/export-inline.sh): its templates, the cells its change turns, and its judge over planted tables.
check "export-default: the table's templates, its part and its judge's planted tables judged as they must be" "$work/export-default.log" \
  eval 'python3 tests/support/export_default.py --self-test > "$work/export-default.log" 2>&1'

# The table of an inline definition's ordinary default (tests/support/inline_getters.py, run by
# tests/support/inline-getters.sh): its templates and its judge over planted tables.
check "inline-getters: the table's templates and its judge's planted tables judged as they must be" "$work/inline-getters.log" \
  eval 'python3 tests/support/inline_getters.py --self-test > "$work/inline-getters.log" 2>&1'

# The table of a local given that takes parameters (tests/support/local_given_params.py, run by
# tests/support/local-given-params.sh): its templates and its judge over planted tables.
check "local-given-params: the table's templates and its judge's planted tables judged as they must be" "$work/local-given-params.log" \
  eval 'python3 tests/support/local_given_params.py --self-test > "$work/local-given-params.log" 2>&1'

# The table of an export in a given instance's body (tests/support/export_given_body.py, run by
# tests/support/local-given-params.sh): its templates.
check "export-given-body: the table's templates" "$work/export-given-body.log" \
  eval 'python3 tests/support/export_given_body.py --self-test > "$work/export-given-body.log" 2>&1'

# The table of an import of exported givens, a package object's above all (tests/support/pkgobj_given_import.py, run
# by tests/support/pkgobj-given-import.sh and tests/support/scalac_cells.scala): its templates, its judge's planted tables.
check "pkgobj-given-import: the table's templates and its judge's planted tables judged as they must be" "$work/pkgobj-given-import.log" \
  eval 'python3 tests/support/pkgobj_given_import.py --self-test > "$work/pkgobj-given-import.log" 2>&1'

# The table of an import over a given instance and the other stable values a qualifier names
# (tests/support/given_instance_import.py, run by tests/support/pkgobj-given-import.sh): its templates.
check "given-instance-import: the table's templates" "$work/given-instance-import.log" \
  eval 'python3 tests/support/given_instance_import.py --self-test > "$work/given-instance-import.log" 2>&1'

# The table of a cycle of singleton types and the programs near one (tests/support/singleton_cycles.py, run by
# tests/support/pkgobj-given-import.sh and tests/support/scalac_cells.scala): its templates, its judge's planted tables.
check "singleton-cycles: the table's templates and its judge's planted tables judged as they must be" "$work/singleton-cycles.log" \
  eval 'python3 tests/support/singleton_cycles.py --self-test > "$work/singleton-cycles.log" 2>&1'

# The table of an extension on a builtin receiver's parent (tests/support/builtin_receiver_extensions.py, run by
# tests/support/pkgobj-given-import.sh and tests/support/scalac_cells.scala): its templates, its judge's planted tables.
check "builtin-receiver-extensions: the table's templates and its judge's planted tables judged as they must be" "$work/builtin-receiver-extensions.log" \
  eval 'python3 tests/support/builtin_receiver_extensions.py --self-test > "$work/builtin-receiver-extensions.log" 2>&1'

# The table of an import over a block's local object (tests/support/block_object_imports.py, run by
# tests/support/pkgobj-given-import.sh and tests/support/scalac_cells.scala): its templates, its judge's planted tables.
check "block-object-imports: the table's templates and its judge's planted tables judged as they must be" "$work/block-object-imports.log" \
  eval 'python3 tests/support/block_object_imports.py --self-test > "$work/block-object-imports.log" 2>&1'

# The judge of the native lowering's listings and modules by teq's null-check rule against Scala Native's
# (tests/support/null_guards.py, run by tests/native-link.scala): the classifier's, the reconciliation's and the
# comparison's planted records, and its exit codes and summary lines.
check "null-guards: the classifier's and its reconciliation's planted records judged as they must be" "$work/null-guards.log" \
  eval 'python3 -I -B tests/support/null_guards.py --self-test > "$work/null-guards.log" 2>&1 &&
    grep -q -x "null_guards self-test: [0-9]* planted records judged as planted" "$work/null-guards.log"'

fi
unit_close
check "units: each unit within its bound (three times its weight, by the CPUs of its machine, 180 s at least)" "$work/unit-bounds.log" \
  eval 'python3 tests/support/pieces.py bounds gate-scripts "$work/unit-seconds" --cpus="${GATE_CPUS:-$(nproc)}" > "$work/unit-bounds.log" 2>&1'
over=$(sed -n 's/^FAIL units: \([^ ]*\) ran \([0-9]*\) s, over its bound of \([0-9]*\) s .*/\1_\2_s_of_\3/p' "$work/unit-bounds.log" | paste -sd, -)
# each unit's seconds, on a pass too, so that a machine's log says where a piece's time went
echo "gate-scripts: each unit's seconds: $(awk '{printf "%s%s %s", sep, $1, $2; sep = ", "}' "$work/unit-seconds")"
echo "gate-scripts: $pass passed, $fail failed"
pieces_end $((fail > 0)) passed=$pass failed=$fail ${over:+note:units-over=$over}
[ $fail = 0 ]
