#!/usr/bin/env bash
# The landing gate: tests/gate.sh <worktree> [--master <binary>] [--master-rev <revision>] [--app <build.json>]
#   [--export-manifest <file>] [--lila <checkout>] [--airstream <checkout>] [--laminar <checkout>] [--tyrian <checkout>]
#   [--indigo <checkout>] [--only <name,...>] [--with <name,...>] [--without <name,...>] [--record]
#
# <worktree> holds the landing: a branch rebased onto master, committed (the gate refuses a tree with changes outside
# its head, since the machines get the tree and every binary names the head). The gate takes thirty minutes at most
# from its first command to its last, the builds, claims, transfers and collection included (the owner's rule): its
# lines run at once across the remote machines (REMOTE_AGENT, the directory of the remote machines' scripts) and the
# reference machine it runs on, and its last line is that total, flagged when over thirty minutes. What is timed runs
# on the remote machines, and nothing waits for the reference machine to be quiet.
#
# The head's binary on the machines is built once, by the machine of the first shard (the builder; build_teq of
# tests/support/build-manifest.sh: stamped with the head's revision, described in its manifest with the binary's
# digest and what it needs of a machine), and shipped from there to every other machine of the gate, mirrored as the
# project teq-head: each takes it once it has the builder's digest, the manifest's revision and source and runs there
# as a plain build of the head (`received`), and builds it itself where it does not, which its build row says. With
# no shard, the comparison's and the projects' machines build it themselves.
#
# The correctness suites (the list `machine`, every suite of tests/all.sh but those its `excluded:` lines name and
# the comparison's and the reference machine's lines; tests/gate-coverage.sh checks it): each other free machine is
# claimed for one shard, the tree synced there, the shard's suites run one after another as tests/all.sh runs them
# (tests/gate-shard.sh), the machine released as soon as its shard ends, and at the end or on a failure whatever is
# still held. The suites are dealt out to the machines by their times in tests/gate-times.txt, longest first, so the
# shards end together, the longest of them as pieces dealt each as a suite of its own (`pieced` below); --record
# rewrites those times from this run, and only from a run whose every line passed or whose only lines not passed are
# timing lines inconclusive, none over (their durations not their verdicts'). The
# gate polls the machines and retries its claims every GATE_POLL_SECONDS (default 30; the comparison's polls at half
# of it).
# split-determinism, when the tree has it, compares with master's binary (REF), built on its machine from master's
# sources, the revision --master names, unless --export-manifest is given: the landing then changes the output, as
# the export line attests through the manifest, and the suite's own runs are compared with each other alone.
#
# The timing lines: compare the head with master on a machine of their own (tests/gate-compare.sh, bench/pairs.py;
# docs/DEVELOPING.md, "The timing lines on a machine"): budget, the type phase of every program of the compile
# budget, on one thread of each core of the machine's CPUs (`--affinity cores`, with master against a copy of itself
# beside a red row); budget8, the same programs' type phase summed per cycle on the CPUs as given, judged at 3 points
# (`--affinity given --aggregate`: the time at the machine's whole worker count that the budget line no longer
# sees); runtime, the generated programs' wall and steady-state time; and sentinel, the rows of
# bench/reference.txt against its reference revision under their cumulative ceilings. They measure once the suites on
# the pool's shards and the project lines have ended, since those machines share the comparison's host, its memory
# bandwidth and its scheduler, and a pair's band widens with their load (a named kind's machines are another host's:
# their shards go on, dealt the comparison's seconds more than the pool's); the comparison's claim, syncs, builds and
# the head's binary come beside the suites, on one machine a line (at most GATE_COMPARE_MACHINES), the first free ones
# of the pool, claimed before the shards are dealt the others, one of them at least left to the shards (`prepare`).
# When the suites have ended, the lines go to as few of those as end the gate within GATE_COMPARE_TARGET seconds
# (default 1620, the landing's admission of twenty-seven minutes) by the time it has taken and the lines' recorded
# times, one machine and its lines one after another when that fits (`deal_lines`); the shards take the other free
# machines but those the projects hold. Once the projects have ended, one more machine free then is taken for the
# comparison where it has fewer machines than lines (`extra_machine`): only where master's and the reference's builds
# are kept there (~/teq-bin, asked before it is prepared; one without them is released at once), and the measure never
# waits for it: one not waiting to measure when the lines are dealt is dealt none and ended at once in whatever state
# it is, a claim still in flight awaited alone (`end_extra`). The measure waits for the jobs that share a host with the
# comparison: a machine's look names its host (GATE_HOST in its own login environment); where every comparison
# machine names one, the lines are dealt once no shard and no projects' machine on those hosts runs (`hosts_quiet`), the
# shards elsewhere going on, and no shard is charged an allowance for the comparison (it is off their path); where any
# names none, it shares the gate host with the pool and waits for the pool's shards and the projects, as before.
# A comparison machine's job, its processes and theirs, is
# ended before its claim is released, on every path that leaves it running (`end_job`): one that cannot be ended is
# said, a failure. Every side is a
# plain release build stamped with its revision: master's (the revision --master-rev names, by default the head's
# merge base with master) and the reference's are kept on each machine under ~/teq-bin by the hash of their sources
# and the toolchain, built there on first use; the head's is the builder's, or built there when no shard ran or its
# manifest is not master's build. With every machine busy the claim waits at most GATE_CLAIM_WAIT seconds (default
# 1200), after which the lines read "not run: claim timeout". A machine is released when its lines end, and on any
# failure.
#
# The project lines, over the public reference projects, run in every gate (docs/DEVELOPING.md,
# "lila", "Airstream and Laminar"): four over lila, lila-export (sbt teqExportAll with bench/lila/overlay, JAVA_HOME's
# JDK the pin's), lila-compile (teq compile of every project and the generated inputs' digests against
# bench/lila/generated.json), lila-test (the suites and cases against bench/lila/tests.json) and lila-run (the server
# over MongoDB and Redis, LILA_MONGOD and LILA_REDIS, its home page and an asset); three each over Airstream and
# Laminar, airstream-export and laminar-export (sbt ++3.8.4! teqExportAll with the project's overlay, JAVA_HOME's JDK
# the pin's; an export that compiles the build or records a generator only sbt runs fails), airstream-compile and
# laminar-compile (teq compile of the pin's projects, the generators' outputs deleted first and written again with
# the pin's bytes) and airstream-test and laminar-test (teq test --verbose, the suites and cases by outcome against
# the project's tests.json); four each over Tyrian and Indigo, the public reference projects built by Mill,
# tyrian-export and indigo-export (mill-teq through `mill --import`, Indigo's plugin published first), tyrian-compile
# and indigo-compile (every module and the generated inputs' digests), tyrian-test and indigo-test (the cases against
# tests.json) and tyrian-run and indigo-run (the sandbox built by teq and checked in headless Chrome by
# bench/smoke.mjs, after the browser is checked to make a WebGL2 context, `node bench/smoke.mjs webgl`), each
# bench/mill-reference.scala's verb for the project; each bench/<project>/<project>.scala's verb under the head's
# binary otherwise, each checkout's lines one after another (export, compile, test, run: compile and test stop the
# project's daemon and delete its products). Each line is held to its project's records (bench/<project>/errors.txt,
# deviations.json, run.json; bench/reference/records.scala), a floor a landing may only lower: with --record a verb
# steps its record from its passing run, and the gate installs the steps in the worktree once every line passed, each
# admitted against the record it replaces (bench/reference/ratchet.scala install), for the landing to commit. A
# project's lines are a chain dealt to a free machine holding its checkout, its pool line carrying
# `holds=<project>,...` (or the one GATE_LILA_MACHINE names, for every project): the fewest such machines that hold
# the projects wanted, and more of them while the projects would end after the shards by the recorded times
# (deal_projects), each claimed, run and collected on its own and reserved, no shard and no comparison taking it. Its
# login shell gives the checkouts at the pins (GATE_LILA_CHECKOUT, GATE_AIRSTREAM_CHECKOUT, GATE_LAMINAR_CHECKOUT,
# GATE_TYRIAN_CHECKOUT, GATE_INDIGO_CHECKOUT, their npm fixtures installed: bench/gate-projects/setup.scala makes them
# and the variables), lila's services (LILA_MONGOD, LILA_REDIS), the pins' JDK (JAVA_HOME) and their jars in the
# coursier cache, and its lines take lila's ports (27017, 6379, 9663); they run without TEQ_PLUGIN_VERSION, their exports
# taking the head's sbt-teq. With --lila, --airstream, --laminar, --tyrian
# or --indigo naming a checkout here, that project's lines run on the reference machine instead, without --record. A
# line without its checkout, an export, a service or a suite fails, never skips, and so does a line with no free
# machine holding its project after GATE_CLAIM_WAIT seconds, saying whether no machine of the pool holds it or those
# that do were busy.
#
# Meanwhile on the reference machine, where the gate runs, over its release binary of the head (built by the gate when
# missing or not the head's, a row of its own): the line records, every reference project's record (bench/<project>/
# errors.txt, deviations.json, run.json) against master's committed one, the revision --master-rev names or master's
# head, independently of any run (bench/reference/ratchet.scala check: a head that does not contain that revision
# refused; for the same inputs the head's debt within master's, a first record a baseline, new inputs a migration, a
# record removed refused);
# tests/size.scala (its minified column is measured with its esbuild,
# which the remote machines do not have) and the instruction comparison against master's binary (bench/instr-compare.sh,
# five runs on the five programs depth_1, gview_1, core-only, realistic-api and realistic-frontend, each within 0.5%,
# and on derive30 and schema30 recorded apart; the programs generated once before both, both binaries plain builds, the
# gate refuses a head's or master's whose `--version` ends in pgo or instrumented), whose counts of instructions need no
# quiet; the resident sessions' memory over edits against the budgets this machine recorded (tests/watch-memory.sh as
# the line memory; a crossed budget on another machine says nothing, the footprints being the allocator's and the
# kernel's); and with --app, which names the application's export build file, the export's identity against master's
# saved build (bench/app/export-identity.sh; with APP_EXPECTED_REFUSALS, a list kept outside the repository of the
# refusals the build is expected to meet, a side whose build fails exactly as listed makes the line REFUSED AS
# LISTED, a state of its own, and app-export-accept and app-cypress NOT RUN, each naming why; the table counts both
# apart from ok, FAIL and skip, they leave the gate not red, and its last lines name them), the API check against
# master's diagnostics (bench/app/api-check.sh,
# app-api) and the check of the API's test configuration over each binary's own build of the main lists' products,
# against master's the same way (api-check.sh --test, app-api-test), the API's diagnostics and exit at one typer worker
# against the default count's and, where that typed nothing on an attached worker or gave way, every item's on one, for
# the main configuration and the test configuration over the main lists' products
# (bench/app/workers-check.sh, app-workers, with the application's warning flags), the API's type phase against master's binary's
# (bench/pairs.py api: `--time --all-mains` at eight workers, the binaries in balanced pairs, both plain builds,
# every run completed with a positive type phase and the first run's diagnostics, their first lines and count; over 8% fails,
# inconclusive is not a pass, app-api-time), all reading the application's checkout and the jars
# its sbt build resolved into the reference machine's coursier cache (the lists bench/app/app-lists.sh writes: the API's
# module list and class path the files APP_MODULES and APP_CLASSPATH name, its flags APP_FLAGS, the test configuration's
# APP_TEST_MODULES, APP_TEST_CLASSPATH and APP_TEST_FLAGS, all kept outside the repository); with --export-manifest as
# well, the export's differences against the manifest of permitted ones (bench/app/export-accept.sh), after the identity
# line, which still fails on any difference; and with --app, the application's modules built one against another's
# products and compared with the whole build, the Scala.js check chain and the JVM API chain (bench/app/chain.sh), which
# fails on a build's failure or a mismatch the list CHAIN_KNOWN names does not list (none when it is unset, which the
# line's result says); and with --app and APP_CYPRESS, the application's end-to-end suite run by that script over the
# binary's own build of the application (its services, its API, its served bundle, the ports 8080 and 9500), which fails
# on a failing spec (app-cypress; skipped without the script); and with --app, the application's lint and rewrite rules
# under teq fix over its pinned snapshot (bench/app/fix.sh: `teq fix --check` in a copy with every configured rule,
# its documents against the frozen manifest of what scalafix covers, the rules' fixtures), skipped while the snapshot predates the rules'
# migration, the application's commit app_fix_since below, as git answers it, and failed where git cannot answer
# (app-fix). One line runs only when --only or --with names it, at a
# release and nightly: app-scalac, scalac 3.8.4 as the oracle of teq's diagnostics on the API's main and test lists
# (tests/scalac-oracle.sh, then bench/app/api-scalac-diff.sh with the lists' scalacOptions APP_SCALAC_OPTIONS and
# APP_TEST_SCALAC_OPTIONS, both into the attempt's directory), which fails on a difference the list SCALAC_KNOWN does
# not list or a line of it that names no difference (no rows when it is unset, which the line's result says). These
# lines run at once, the export's acceptance after its identity, and then the API's type phase alone, its pairs
# measured on a machine no other line of this half loads, the end-to-end suite alone, the memory line
# alone, its growth rows depending on the machine's load (tests/watch-memory.sh), and the asymptotic probes alone
# (tests/asymptotics.sh as the line asymptotics, under the node NODE names there, node 22): their growth ratios at 10^6
# elements are the load's too, a shard's machine at a host load of 40 to 60 having taken the map's lookups past their
# bound on node 22, which a quiet machine passes. The paths of the lists and of CHAIN_KNOWN and SCALAC_KNOWN are read
# from the caller's directory. --only limits the gate to the named lines, and --with adds the named ones to the gate's
# own (app-scalac, which runs only when named); --without leaves the named ones out, whatever
# --only, --with or the gate's own would run.
#
# Each run's logs go to a new attempt directory, out/gate/<head>/<attempt>/: a suite's <name>.log, each machine's
# build log, manifest, status and shard output, and under compare-<machine>/ and projects-<machine>/ those machines'
# logs, raw runs and manifests. A line per suite is printed as it ends, and one table at the end: every line with where it
# ran, its seconds and its exit, the seconds each claim waited for its machine, the comparison's stages, the halves'
# times and the total. The gate exits non-zero when any line fails or is inconclusive. A suite the tree does not have
# (workers and split-determinism before the parallel typer lands) is a skip, not a failure.
caller=$PWD
gate_started=$(date +%s)
# The interval of the polls of the machines and of the claims' retries, the comparison's polls half of it.
poll=${GATE_POLL_SECONDS:-30}
cpoll=$(( ${GATE_POLL_SECONDS:-30} / 2 > 0 ? ${GATE_POLL_SECONDS:-30} / 2 : 1 ))
# The gate's end the comparison's deal aims at, in seconds, and the most machines it prepares (deal_lines, prepare)
compare_target=${GATE_COMPARE_TARGET:-1620}
compare_most=${GATE_COMPARE_MACHINES:-}
[[ $compare_target =~ ^[0123456789]{1,6}$ && $compare_most =~ ^([123456789][0123456789]{0,2})?$ ]] ||
  { echo "gate: GATE_COMPARE_TARGET is seconds (six digits at most), GATE_COMPARE_MACHINES a count of 1 to 999" >&2; exit 2; }
cd "$(dirname "$0")/.."
root=$PWD
ra=${REMOTE_AGENT:-}
usage() {
  echo "usage: tests/gate.sh <worktree> [--master <binary>] [--master-rev <revision>] [--app <build.json>] [--export-manifest <file>] [--lila <checkout>] [--airstream <checkout>] [--laminar <checkout>] [--tyrian <checkout>] [--indigo <checkout>] [--only <name,...>] [--with <name,...>] [--without <name,...>] [--record]" >&2
  exit 2
}
absolute() { case $1 in /*) echo "$1" ;; *) echo "$caller/$1" ;; esac; }
wt=
master=
master_rev=
app=
lila=
airstream=
laminar=
tyrian=
indigo=
manifest=
only=
with=
without=
record=0
while [ $# -gt 0 ]; do
  case $1 in
    --master) [ -n "$2" ] || usage; master=$(absolute "$2"); shift 2 ;;
    --master-rev) [ -n "$2" ] || usage; master_rev=$2; shift 2 ;;
    --pgo) echo "gate: --pgo is gone: the budget line compares plain builds of the head and master on a remote machine (docs/DEVELOPING.md, \"The timing lines on a machine\")" >&2; exit 2 ;;
    --app) [ -n "$2" ] || usage; app=$(absolute "$2"); shift 2 ;;
    --export-manifest) [ -n "$2" ] || usage; manifest=$(absolute "$2"); shift 2 ;;
    --lila) [ -n "$2" ] || usage; lila=$(absolute "$2"); shift 2 ;;
    --airstream) [ -n "$2" ] || usage; airstream=$(absolute "$2"); shift 2 ;;
    --laminar) [ -n "$2" ] || usage; laminar=$(absolute "$2"); shift 2 ;;
    --tyrian) [ -n "$2" ] || usage; tyrian=$(absolute "$2"); shift 2 ;;
    --indigo) [ -n "$2" ] || usage; indigo=$(absolute "$2"); shift 2 ;;
    --only) [ -n "$2" ] || usage; only=" ${2//,/ } "; shift 2 ;;
    --with) [ -n "$2" ] || usage; with=" ${2//,/ } "; shift 2 ;;
    --without) [ -n "$2" ] || usage; without=" ${2//,/ } "; shift 2 ;;
    --record) record=1; shift ;;
    -*) usage ;;
    *) [ -z "$wt" ] || usage; wt=$(absolute "$1"); shift ;;
  esac
done
[ -n "$wt" ] || usage
# The application's lists, kept outside the repository, named from the caller's directory.
for v in APP_MODULES APP_CLASSPATH APP_SCALAC_OPTIONS APP_TEST_MODULES APP_TEST_CLASSPATH APP_TEST_SCALAC_OPTIONS CHAIN_KNOWN SCALAC_KNOWN APP_CYPRESS; do
  [ -n "${!v}" ] && export "$v=$(absolute "${!v}")"
done
[ -z "$manifest" ] || [ -f "$manifest" ] || { echo "gate: no manifest $manifest" >&2; exit 2; }

# excluded: watch-memory  tests/watch-memory/budgets.txt's footprints are the recording machine's (a shard's host crossed the
# sixteen-worker rows by its load), so the suite runs here alone as the line memory, not on a machine
# The machines' suites, as tests/all.sh names and runs them; a command's first path is the script the tree must have
# (the repository's launcher, ./teq, aside: a suite written in Scala is the path it interprets).
machine=(
  "cases ./tests/run.sh"
  "pending-cases ./tests/run.sh --dir=tests/pending-cases"
  "cases-threads ./tests/cases_threads.sh"
  "for-map-inline ./tests/for-map-inline.sh"
  "eval-order ./tests/eval-order.sh"
  "errors ./tests/run_errors.sh"
  "parser ./tests/parser.sh"
  "interop ./tests/run_interop.sh"
  "interop-jvm ./tests/run_interop_jvm.sh"
  "dce ./tests/dce.sh"
  "split ./tests/split.sh"
  "split-watch ./tests/split-watch.sh"
  "check-watch ./tests/check-watch.sh"
  "jvm-watch ./tests/jvm-watch.sh"
  "lsp ./tests/lsp.sh"
  "task ./tests/task.sh"
  "runner-classes ./tests/runner-classes.sh"
  "tasty ./tests/tasty.sh"
  "init-view ./tests/init-view.sh"
  "modules ./tests/modules.sh"
  "tasty-exec ./teq interp tests/tasty-exec.scala"
  "analysis-bytes ./tests/analysis-bytes.sh"
  "analysis ./tests/analysis.sh"
  "invalidation ./tests/invalidation.sh"
  "classfile ./teq interp tests/classfile.scala"
  "nir ./teq interp tests/nir.scala"
  "native-link ./teq interp tests/native-link.scala"
  "idna ./teq interp tests/idna.scala"
  "native-build ./teq interp tests/native-build.scala"
  "classpath ./tests/classpath.sh"
  "java-sources ./tests/java-sources.sh"
  "java-reader ./tests/java-reader.sh"
  "library-members ./tests/library-members/run.sh"
  "stdlib ./tests/run_stdlib.sh"
  "app ./tests/app.sh"
  "lila-test-verb ./tests/lila-test-verb.sh"
  "reference-test-verb ./tests/reference-test-verb.sh"
  "mill-test-verb ./tests/mill-test-verb.sh"
  "std-entered ./tests/std-entered.sh"
  "std-kinds ./tests/std-kinds.sh"
  "java-lang-names ./tests/java-lang-names.sh"
  "jvm ./tests/run_jvm.sh"
  "jvm-21 ./tests/run_jvm.sh --java-output-version=21"
  "jvm-assertions ./tests/jvm-assertions.sh"
  "pairs-twin ./tests/pairs-twin.sh"
  "constants ./tests/constants/run.sh"
  "right-assoc ./tests/right-assoc/run.sh"
  "right-assoc-readers python3 tests/right-assoc/readers.py"
  "root-members ./tests/root-members/run.sh --sample"
  "qualified-super ./tests/qualified-super/check.sh"
  "numeric-operators ./tests/support/numeric-operators.sh --check"
  "members ./tests/members/run.sh"
  "ref-form ./tests/ref-form.sh --workers 8"
  "constant-val-reads ./tests/support/constant-val-reads.sh --check"
  "reporter-contract ./tests/support/reporter-contract.sh --check"
  "super-accessors ./tests/super-accessors/run.sh --sample"
  "library-vals ./tests/library-vals/run.sh"
  "box-ancestry ./tests/support/box-ancestry.sh --check"
  "getclass-receiver ./tests/support/getclass-receiver.sh --check"
  "inline-placeholder ./tests/support/inline-placeholder.sh --check"
  "java-enum-table ./tests/support/java-enum-table.sh --check"
  "inline-match ./tests/support/inline-match.sh --check"
  "resolved-annotations ./tests/support/resolved-annotations.sh --check"
  "default-getters ./tests/default-getters/run.sh"
  "using-second-try ./tests/using-second-try/run.sh"
  "interp ./tests/run_interp.sh"
  "interp-script ./tests/interp-script.sh"
  "fix ./teq interp tests/fix.scala"
  "fold ./tests/fold.sh"
  "planted ./tests/planted.sh"
  "prop-scripts ./tests/prop-scripts.sh"
  "products-modules ./tests/products-unique.sh --modules"
  "products-cases ./tests/products-unique.sh --cases"
  "mill-export ./tests/mill-export.sh --offline"
  "workers ./tests/workers.sh"
  "split-determinism ./tests/split-determinism.sh"
  "scala3-run tests/scala3/run.sh \${JOBS:+--jobs \$JOBS}"
  "scala3-interp tests/scala3/run.sh --target interp \${JOBS:+--jobs \$JOBS}"
  "scala3-macros tests/scala3/run.sh --suite run-macros \${JOBS:+--jobs \$JOBS}"
  "scala3-macros-interp tests/scala3/run.sh --suite run-macros --target interp \${JOBS:+--jobs \$JOBS}"
  "scala3-typing python3 tests/scala3-typing/harness.py \${JOBS:+--jobs \$JOBS}"
  "conversion-matrix python3 tests/conversion-matrix/run.py --tenth"
  "array-classes tests/array-classes/run.sh --tenth"
  "erasure tests/erasure/run.sh --tenth"
  "lifted-members tests/lifted-members/run.sh"
  "class-oracle tests/class-oracle/run.sh"
  "scalac-rows tests/scalac-rows/run.sh --sample"
  "worker-count tests/worker-count/run.sh --sample"
  "typed-tree tests/typed-tree/run.sh --sample"
  "kept-body-cut python3 tests/kept-body-cut/run.py"
  "kept-body-lists python3 tests/kept-body-lists/run.py"
  "watch-unchanged ./tests/watch-unchanged/run.sh"
  "board-run BOARD_REQUIRE_SCOPE=1 python3 tests/board/dotty.py --row run \${JOBS:+--jobs \$JOBS}"
  "board-run-scalajs BOARD_REQUIRE_SCOPE=1 python3 tests/board/dotty.py --row run-scalajs \${JOBS:+--jobs \$JOBS}"
  "board-pos BOARD_REQUIRE_SCOPE=1 python3 tests/board/dotty.py --row pos \${JOBS:+--jobs \$JOBS}"
  "board-rest BOARD_REQUIRE_SCOPE=1 python3 tests/board/dotty.py --except run,run-scalajs,pos \${JOBS:+--jobs \$JOBS}"
  "cargo-test CARGO_TARGET_DIR=target/gate-test cargo test --release"
  "rust-warnings ./tests/rust-warnings.sh"
  "gate-coverage ./tests/gate-coverage.sh"
)
# excluded: gate-scripts  run at the stack's head before the GO and by the hosted groups; a GO without its three lines is refused
# excluded: prop  outside the gate, as tests/all.sh says (its crates are fetched apart); the GitHub gate runs it
# excluded: extension-members  its run (the cells' scalac batch, three legs, the twins, Scala.js's export cells) takes about
#   ten minutes on an eight, past what one gate line may take; a part that turns its cells runs it in its lists, and a line
#   comes when its seconds fit
# excluded: constraint  a minute with scala-cli; runs hosted and as a required pre-check at a stack's head that carries
#   compiler source
# excluded: for-map-inline-full  four legs and five counts, about three minutes (master's release, 139 and 182 s on a sixteen
#   at a host load of 42 to 66); runs hosted and as a required pre-check at a stack's head that carries compiler source
# excluded: inline-bindings  the inline receiver tables (13,554 legs) and scalac 3.8.4 compiling the receiver table's 487
#   libraries, about eight minutes (master's release, 462 s on a sixteen at a host load of 84 to 100); runs hosted
# excluded: match-reducer  12 to 23 seconds with scala-cli (its self-test 44); runs hosted and as a required pre-check at a stack's head
#   that carries compiler source
# excluded: release-actions  about eleven minutes, more than a shard's share; the GitHub gate runs it, a job of its own
# excluded: release-scripts  about eleven minutes, more than a shard's share; the GitHub gate runs it, a job of its own
# The suites the machines run as pieces (tests/support/pieces.sh), `<suite>:<n>`: each piece is a line of the plan
# of its own, `<suite>.<k>/<n>`, the suite's command with `--piece <k>/<n>`, dealt by its own time in
# tests/gate-times.txt (else the suite's divided by n, else 120), and the suite's row of the table merges the pieces'
# rows and summaries (tests/support/pieces.py merge), failing when one of them failed, is missing or is not one of
# the plan's.
pieced="lsp:4 jvm-watch:2 modules:2 split:2 analysis:3"
# pieces_of <suite>: its number of pieces, nothing for a suite run whole.
pieces_of() { local spec; for spec in $pieced; do [ "${spec%%:*}" != "$1" ] || echo "${spec#*:}"; done; }
# scripts-run: runs tests/gate-shard.sh on each shard's machine, shipped there in base64 and started as out/gate/shard.sh
# scripts-run: runs tests/gate-compare.sh on each comparison machine, shipped there in base64 and started as out/compare/gate-compare.sh
compare="budget budget8 runtime sentinel"
local_lines="records no-caps tree-paths size instructions instructions-derive app-api-time memory asymptotics app-export app-export-accept app-api app-api-test app-workers app-chain app-cypress app-fix app-scalac"
# The application's first commit with its rules under teq fix, which the app-fix line waits for in the pinned snapshot;
# empty until the application has merged them.
app_fix_since=
# app_fix_pin <checkout> <commit>: whether the checkout's HEAD holds the rules' migration <commit>: `holds` where git
# finds the commit its ancestor, `predates` where git finds it none or no commit is named; else, status 1, git's error,
# a lookup that fails (a shallow checkout without the commit) being no answer.
app_fix_pin() {
  [ -n "$2" ] || { echo predates; return 0; }
  local err code
  err=$(git -C "$1" merge-base --is-ancestor "$2" HEAD 2>&1)
  code=$?
  case $code in
    0) echo holds ;;
    1) echo predates ;;
    *) echo "the migration's ancestry not known (git exit $code): $(echo "$err" | head -1)"; return 1 ;;
  esac
}
project_lines="lila-export lila-compile lila-test lila-run airstream-export airstream-compile airstream-test laminar-export laminar-compile laminar-test tyrian-export tyrian-compile tyrian-test tyrian-run indigo-export indigo-compile indigo-test indigo-run"
# The lines run only when --only or --with names them: the scalac oracle, at a release and nightly. The reference
# projects' lines run in every gate (the rule: every reference project in, the gate never weakened
# to make it faster; a gate past thirty minutes is answered with machines, never with fewer lines).
optional="app-scalac"
names=" $compare $local_lines $project_lines "
for entry in "${machine[@]}"; do names="$names${entry%% *} "; done
[ -z "$only" ] || [ -z "$with" ] || { echo "gate: --only and --with exclude each other" >&2; exit 2; }
for name in $only $with $without; do
  [[ "$names" == *" $name "* ]] || { echo "gate: no line named $name (the lines:$names)" >&2; exit 2; }
done
# A line runs when --only names it, else when it is the gate's own (not optional) or --with names it; and never when
# --without names it, which applies last.
selected() {
  [[ "$without" != *" $1 "* ]] || return 1
  if [ -z "$only" ]; then [[ " $optional " != *" $1 "* || "$with" == *" $1 "* ]]; else [[ "$only" == *" $1 "* ]]; fi
}
# A suite that skips for want of something the machine or the reference machine should hold says so in one of these
# lines and exits 0; the gate fails it: a jar not in the coursier cache ("skip <x>: not in the coursier cache",
# "<suite>: skipped, ...", "not run, a jar of theirs not in the coursier cache", "skip the jvm session: ..."
# and the like), a tool ("skip ...: no javap", "esbuild not found", "skip: scala-cli not found"), the scala3
# checkout, or a check a tool's absence leaves undone ("note: no wine here, teq.cmd not run", "note: no shellcheck
# here, ...", "note: no npm here, ...", runner-classes' "not checked" without a javac 17). What is skipped by design
# is admitted: the tests whose expectations come from Scala.js on the JVM and in the interpreter ("skipped
# (expectations from Scala.js)"), another system's programs and, in the interpreter, another std's (tests/run_jvm.sh,
# tests/run_interp.sh: "skipped (another system's)", "skipped (another std's)"), a memory session whose budget is
# another platform's alone (tests/watch-memory.sh: "skipped (a budget of one platform)"), the JVM platform's programs
# in the JavaScript run (tests/run.sh: "skip <case>: the JVM's platform"), and in the split watch a case of another
# std or of the JVM alone (tests/split-watch.sh: "skip <case>: its std is <modes>", "skip <case>: the JVM's alone"), and
# in a directory of programs run by --dir a program without its expected output that tests/support/not-runnable.txt
# names with its reason (tests/run.sh: "skip <case>: recorded not runnable (tests/support/not-runnable.txt)"; one
# it does not name fails there).
skips='^skip|skipped, |counted as passed|not in the coursier cache|esbuild not found|note: no [^ ]+ here,|not checked'
allowed="^skipped \\((expectations from Scala\\.js|a budget of one platform|another system's|another std's)\\)|^skip [^ ]+: (the JVM's platform|its std is [^ ].*|the JVM's alone|recorded not runnable \\(tests/support/not-runnable\\.txt\\))\$"
# lacking <log>: the first line of the log that says it skipped for want of something, nothing when none does.
lacking() { grep -E "$skips" "$1" 2> /dev/null | grep -v -E "$allowed" | head -1; }
script_of() {
  local w
  for w in $1; do
    case $w in *=* | ./teq) ;; */*) echo "$w"; return ;; esac
  done
}
now() { date +%s; }
clock() { date +%H:%M:%S; }
# kind <version>: the word after the hash in a `teq --version`, pgo or instrumented, nothing for a plain build.
kind() { echo "$1" | awk '{print $4}'; }
# key_of <variable> <revision>: the key of what a binary is built from, its compiler inputs
# (tests/support/compiler_inputs.py), the key of its artifact on a machine, into the variable; a key not read stops the
# gate, by name (tests/support/build-manifest.sh's source_key_ok), before any build is looked at. Each revision's key is
# taken once, at the top, never in a subshell where the stop would end the subshell alone.
. tests/support/build-manifest.sh
key_of() {
  local k why
  k=$(cd "$wt" && python3 tests/support/compiler_inputs.py key "$2" 2>&1) && why=$(source_key_ok "$k") ||
    { echo "gate: the compiler inputs' key of $2 was not read: ${why:-$k}" >&2; exit 2; }
  printf -v "$1" %s "$k"
}

# The landing.
wt=$(git -C "$wt" rev-parse --show-toplevel 2> /dev/null) || { echo "gate: $wt is not a git working tree" >&2; exit 2; }
head=$(git -C "$wt" rev-parse --short HEAD)
full=$(git -C "$wt" rev-parse HEAD)
key_of head_source "$full"
dirty=$(git -C "$wt" status --porcelain --untracked-files=all | grep -v -E '^\?\? (\.metals|\.bsp|\.idea|\.vscode)/|\.DS_Store$')
if [ -n "$dirty" ]; then
  echo "gate: $wt has changes outside its head; commit or remove them:" >&2
  echo "$dirty" | head -10 >&2
  exit 2
fi
bin=$wt/target/release/teq
local_selected=0
for name in $local_lines; do selected $name && local_selected=1; done
remote_selected=0
for name in $compare; do selected $name && remote_selected=1; done
for entry in "${machine[@]}"; do selected "${entry%% *}" && remote_selected=1; done
# The projects whose lines run on the machine that holds their checkouts (projects), and those whose checkout
# --lila, --airstream, --laminar, --tyrian or --indigo names here, whose lines run on the reference machine (here_projects, here_lines).
projects=
here_projects=
here_lines=
for p in lila airstream laminar tyrian indigo; do
  wanted=0
  for name in $project_lines; do
    [[ $name == $p-* ]] && selected $name || continue
    wanted=1
    [ -z "${!p}" ] || here_lines="$here_lines $name"
  done
  [ $wanted = 1 ] || continue
  if [ -n "${!p}" ]; then here_projects="$here_projects $p"; else projects="$projects $p"; fi
done
[ -z "$projects" ] || remote_selected=1
[ -z "$here_projects" ] || local_selected=1
if [ $remote_selected = 1 ] && [ ! -x "$ra/run.sh" ]; then
  echo "gate: set REMOTE_AGENT to the directory of the remote machines' scripts (claim.sh, run.sh, sync.sh, get.sh, release.sh, pool.sh)" >&2
  exit 2
fi
# The remote agent's scripts' argument forms against tests/gate-agent/contract.txt, before any claim: each script's
# usage line as it SAYS it, whatever quotes wrote it (tests/support/agent_usage.py: the script read, never run), and the
# contract whole first (each script the gate calls named once, none other, none empty). This detects a changed FORM,
# not changed parsing. It runs only where REMOTE_AGENT is the real agent: under the stand-in (its STAND-IN file) it is
# skipped, by name, and passes nothing.
if [ $remote_selected = 1 ]; then
  if [ -e "$ra/STAND-IN" ]; then
    echo "gate: the agent's argument forms not compared with tests/gate-agent/contract.txt: REMOTE_AGENT is the stand-in"
  elif ! form=$(python3 tests/support/agent_usage.py tests/gate-agent/contract.txt "$ra" 2>&1); then
    echo "${form:-gate: tests/support/agent_usage.py gave no reason}" >&2
    exit 2
  fi
fi
# The reference machine's binary of the head: built by the gate's local half when it is missing or not the head's.
local_build=0
version=
if [ $local_selected = 1 ]; then
  version=$("$bin" --version 2> /dev/null)
  hash=$(echo "$version" | awk '{print $3}')
  [ -n "$hash" ] && [[ "$full" == "$hash"* ]] || local_build=1
fi
mfull=
if [ -n "$master" ]; then
  mversion=$("$master" --version 2> /dev/null) || { echo "gate: $master does not run" >&2; exit 2; }
  mhash=$(echo "$mversion" | awk '{print $3}')
  if selected instructions || selected instructions-derive || { [ -n "$app" ] && selected app-api-time; }; then
    [ -z "$(kind "$mversion")" ] || { echo "gate: $master is $mversion, not a plain build; the instruction comparison and the API's type phase are of two plain builds (cargo build --release)" >&2; exit 2; }
  fi
  mfull=$(git -C "$wt" rev-parse --verify -q "$mhash^{commit}") || { echo "gate: $master names $mhash, which $wt does not know" >&2; exit 2; }
  git -C "$wt" merge-base --is-ancestor "$mfull" "$full" || echo "gate: warning: master's binary ($mhash) is not an ancestor of the head"
fi
compare_selected=0
for name in $compare; do selected $name && compare_selected=1; done
crev=
refrev=
if [ $compare_selected = 1 ]; then
  # The timing lines' master and reference, resolved once.
  if [ -n "$master_rev" ]; then
    crev=$(git -C "$wt" rev-parse --verify -q "$master_rev^{commit}") || { echo "gate: --master-rev $master_rev is no commit of $wt" >&2; exit 2; }
  else
    crev=$(git -C "$wt" merge-base HEAD master) || { echo "gate: $wt has no merge base with master; name the revision with --master-rev" >&2; exit 2; }
  fi
  crev=$(git -C "$wt" rev-parse --short "$crev")
  [ -z "$mfull" ] || [ "$(git -C "$wt" rev-parse --short "$mfull")" = "$crev" ] || echo "gate: warning: --master's binary is $mhash and the timing lines' master $crev"
  refrev=$(awk '$1 == "reference" || $1 == "advance" {r = $2} END {print r}' "$wt/bench/reference.txt" 2> /dev/null)
  refrev=$(git -C "$wt" rev-parse --short --verify -q "$refrev^{commit}") || { echo "gate: bench/reference.txt names no revision $wt knows" >&2; exit 2; }
  key_of master_source "$crev"
  key_of reference_source "$refrev"
fi
# The records' accepted revision: master's committed records as master is now, the revision --master-rev names, by
# default master's head (never an older merge base: the line refuses a head that does not contain it).
records_rev=
if selected records; then
  records_rev=$(git -C "$wt" rev-parse --verify -q "${master_rev:-master}^{commit}") || { echo "gate: ${master_rev:-master} is no commit of $wt; name master's revision with --master-rev" >&2; exit 2; }
  records_rev=$(git -C "$wt" rev-parse --short "$records_rev")
fi
mkdir -p "$root/out/gate/$head"
for attempt in $(seq 1 1000); do mkdir "$root/out/gate/$head/$attempt" 2> /dev/null && break; done
out=$root/out/gate/$head/$attempt
[ -d "$out" ] || { echo "gate: no attempt directory left under out/gate/$head" >&2; exit 2; }
# The gate's own scratch, under the attempt's directory rather than the machine's /tmp, which the suites here fill
# (the memory line's sessions alone some 107,000 files) and which may be a tmpfs of few inodes; removed at the end.
tmp=$out/tmp
mkdir -p "$tmp"
results=$out/results
: > "$results"
# result <name> <where> <seconds> <exit or skip> <line>
result() { printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "$3" "$4" "$5" >> "${6:-$results}"; }
# export_refused: app-export's result is a build refused as listed (app-export-accept and app-cypress, which need its
# build, are then not run).
export_refused() { awk -F'\t' '$1 == "app-export" && $4 == "refused" { found = 1 } END { exit !found }' "$out/local.results" 2> /dev/null; }
echo "gate: $head $(git -C "$wt" log -1 --format=%s "$full" | cut -c1-80)${master:+, master $mhash}${crev:+, timing lines against master $crev and reference $refrev}; logs in ${out#$root/}"

# A claim is recorded in $tmp/claim.<machine> (a shard's), $tmp/cclaim.<machine> (the comparison's) or
# $tmp/pclaim.<machine> (the projects') as soon as claim.sh returns its handle, and its release in
# $tmp/released.<handle>; the exit releases every recorded claim not yet released, and a release that fails, there or
# earlier, fails the gate with the handle named.
claimers=()
local_pid=
compare_pid=
projects_pid=
kill_tree() {
  local c
  for c in $(pgrep -P "$1"); do kill_tree "$c"; done
  kill "$1" 2> /dev/null
}
mark() { echo "${1//\//_}"; }
# release <handle>: the machine released, and the release recorded.
release() {
  "$ra/release.sh" "$1" > "$tmp/release.$(mark "$1")" 2>&1 && touch "$tmp/released.$(mark "$1")"
}
# stop_scan: run on a claimed machine when a signal stops the gate (tests/support/stop_scan.sh, its text read here and
# sent to the machine): ends the processes of the shard the gate's own claim started there, by the marker its runner
# recorded, and touches nothing of another claim's.
stop_scan=$(grep -v '^#' tests/support/stop_scan.sh) && [ -n "$stop_scan" ] || { echo "gate: tests/support/stop_scan.sh unread" >&2; exit 2; }
finish() {
  local code=$? f h p i
  [ -z "$local_pid" ] || ! kill -0 "$local_pid" 2> /dev/null || kill_tree "$local_pid"
  # No claim starts once $tmp/stop is there, and a claim in flight ends first (claim.sh bounds itself): one stopped
  # halfway could leave a machine held under a handle the gate never learns. The comparison and the projects
  # announce a claim before they look for the stop, so a claim either sees the stop or is seen here.
  touch "$tmp/stop"
  for p in "$compare_pid" "$projects_pid"; do
    [ -n "$p" ] && kill -0 "$p" 2> /dev/null || continue
    for i in $(seq 1 200); do [ -e "$tmp/compare.claiming" ] || [ -e "$tmp/extra.claiming" ] || [ -e "$tmp/projects.claiming" ] || break; sleep 3; done
    kill_tree "$p"
  done
  [ ${#claimers[@]} = 0 ] || echo "gate: waiting for ${#claimers[@]} claims in flight before releasing" >&2
  for p in "${claimers[@]}"; do wait "$p" 2> /dev/null; done
  # Stopped by a signal (INT or TERM, exit 130): before its claims are released, every claimed machine's shard is
  # ended by its runner's marker (out/gate/remote-run, stop_scan), all the machines at once, each bounded; a release
  # ends the claim, not the processes a shard's runner started. Each machine's account in the log.
  if [ $code = 130 ]; then
    local stops=()
    for f in "$tmp"/claim.* "$tmp"/cclaim.* "$tmp"/pclaim.* "$tmp"/gclaim.* "$tmp"/xclaim.*; do
      [ -e "$f" ] || continue
      read -r h _ < "$f"
      [ -e "$tmp/released.$(mark "$h")" ] && continue
      "$ra/run.sh" "$h" teq -t 60 "$stop_scan" > "$tmp/stop-scan.$(mark "$h")" 2>&1 &
      stops+=($!)
    done
    for p in "${stops[@]}"; do wait "$p" 2> /dev/null; done
    for f in "$tmp"/stop-scan.*; do
      [ -e "$f" ] || continue
      if grep -q -x 'no marker' "$f"; then
        echo "gate: stopped: ${f#$tmp/stop-scan.}: no shard's runner there" >&2
      elif grep -q '^not of this claim: ' "$f"; then
        echo "gate: stopped: ${f#$tmp/stop-scan.}: its marker is another claim's ($(sed -n 's/^not of this claim: //p' "$f" | head -1)): nothing of it ended" >&2
      else
        echo "gate: stopped: ${f#$tmp/stop-scan.}: $(grep -c '^found ' "$f") process(es) of its shard ended, $(grep -c '^left ' "$f") left$(tail -1 "$f" | grep -q -x scanned || echo ", the scan not whole: $(tail -1 "$f" | cut -c1-120)")" >&2
      fi
    done
  fi
  # a comparison machine's job still there (a gate stopped, its comparison's processes here ended) is ended before its
  # claim is released, all the machines at once, each bounded; one left running is said and fails the gate
  local ends=() seen=
  for f in "$tmp"/cclaim.* "$tmp"/xclaim.*; do
    [ -e "$f" ] || continue
    read -r h _ < "$f"
    [ -e "$tmp/released.$(mark "$h")" ] && continue
    case " $seen " in *" $h "*) continue ;; esac
    seen="$seen $h"
    mkdir -p "$tmp/end.$(mark "$h")"
    end_job "$h" "$tmp/end.$(mark "$h")" > "$tmp/end.$(mark "$h")/said" &
    ends+=($!)
  done
  for p in "${ends[@]}"; do wait "$p" 2> /dev/null; done
  for f in "$tmp"/end.*/said; do
    [ -e "$f" ] || continue
    h=${f%/said}
    h=${h#$tmp/end.}
    case $(cat "$f") in "its job left running"*) echo "gate: FAIL: $h: $(cat "$f")" >&2; code=1 ;; esac
  done
  for f in "$tmp"/claim.* "$tmp"/cclaim.* "$tmp"/pclaim.* "$tmp"/gclaim.* "$tmp"/xclaim.*; do
    [ -e "$f" ] || continue
    read -r h _ < "$f"
    [ -e "$tmp/released.$(mark "$h")" ] || release "$h" || { echo "gate: FAIL: could not release $h: $(tail -1 "$tmp/release.$(mark "$h")")" >&2; code=1; }
  done
  rm -rf "$tmp"
  exit $code
}
trap finish EXIT
trap 'exit 130' INT TERM

# The reference machine's half, in the background: its results go to their own file.
# local_line <name>: one of its lines, when selected.
local_line() {
  local file=$out/local.results s code side
  selected "$1" || return 0
  s=$(now)
  # a run over named programs alone (tests/support/cases.sh's TEQ_CASES, TEQ_ERRORS) is never a gate's line
  if [ -n "${TEQ_CASES:-}${TEQ_ERRORS:-}" ]; then
    echo "FAIL: a filter of the programs is set in the gate's environment (${TEQ_CASES:+TEQ_CASES=$TEQ_CASES }${TEQ_ERRORS:+TEQ_ERRORS=$TEQ_ERRORS}): a gate's line runs its suite whole" > "$out/$1.filter.log"
    result "$1" local 0 1 "$(cat "$out/$1.filter.log")" "$file"
    return 0
  fi
  case $1 in
    records)
      # every project's record against master's committed one, independently of any run
      (cd "$wt" && timeout 300 "$bin" interp bench/reference/ratchet.scala -- check "$records_rev") > "$out/records.log" 2>&1
      code=$?
      result records local $(($(now) - s)) $code "$(tail -1 "$out/records.log")" "$file"
      ;;
    no-caps)
      # numeric cutoffs the head adds to the typing paths without dotty's constant named; needs the worktree's history
      (cd "$wt" && timeout 120 ./tests/no-caps.sh) > "$out/no-caps.log" 2>&1
      code=$?
      result no-caps local $(($(now) - s)) $code "$(tail -1 "$out/no-caps.log")" "$file"
      ;;
    tree-paths)
      # a machine's absolute path or a workflow word in a tracked file; the list of files is the worktree's (git ls-files)
      (cd "$wt" && timeout 120 ./tests/tree-paths.sh) > "$out/tree-paths.log" 2>&1
      code=$?
      result tree-paths local $(($(now) - s)) $code "$(tail -1 "$out/tree-paths.log")" "$file"
      ;;
    size)
      # the minified column of the size budgets is esbuild's output, measured with this machine's esbuild
      (cd "$wt" && TEQ=$bin timeout 600 ./teq interp tests/size.scala) > "$out/size.log" 2>&1
      code=$?
      [ $code != 0 ] || [ -z "$(lacking "$out/size.log")" ] || { echo "gate: a skip: $(lacking "$out/size.log")" >> "$out/size.log"; code=1; }
      result size local $(($(now) - s)) $code "$(tail -1 "$out/size.log")" "$file"
      ;;
    instructions | instructions-derive)
      if [ -z "$master" ]; then
        result $1 local 0 skip "no --master" "$file"
      elif [ $1 = instructions ]; then
        INSTR_COUNTS=$out/instructions.counts timeout 1500 "$root/bench/instr-compare.sh" "$master" "$bin" 5 depth_1 gview_1 core-only realistic-api realistic-frontend > "$out/instructions.log" 2>&1
        code=$?
        result instructions local $(($(now) - s)) $code "$(tail -1 "$out/instructions.log")" "$file"
      else
        INSTR_TOLERANCE=none INSTR_COUNTS=$out/instructions-derive.counts timeout 900 "$root/bench/instr-compare.sh" "$master" "$bin" 5 derive30 schema30 > "$out/instructions-derive.log" 2>&1
        code=$?
        result instructions-derive local $(($(now) - s)) $code "$(tail -1 "$out/instructions-derive.log")" "$file"
      fi
      ;;
    asymptotics)
      (cd "$wt" && TEQ=$bin timeout 900 ./tests/asymptotics.sh) > "$out/asymptotics.log" 2>&1
      code=$?
      [ $code != 0 ] || [ -z "$(lacking "$out/asymptotics.log")" ] || { echo "gate: a skip: $(lacking "$out/asymptotics.log")" >> "$out/asymptotics.log"; code=1; }
      result asymptotics local $(($(now) - s)) $code "$(tail -1 "$out/asymptotics.log") (alone, after the memory line)" "$file"
      ;;
    memory)
      (cd "$wt" && TEQ=$bin timeout 1500 ./tests/watch-memory.sh) > "$out/memory.log" 2>&1
      code=$?
      [ $code != 0 ] || [ -z "$(lacking "$out/memory.log")" ] || { echo "gate: a skip: $(lacking "$out/memory.log")" >> "$out/memory.log"; code=1; }
      result memory local $(($(now) - s)) $code "$(tail -1 "$out/memory.log") (alone, after the other lines here)" "$file"
      ;;
    app-export)
      if [ -z "$app" ] || [ -z "$master" ]; then
        result app-export local 0 skip "needs --app and --master" "$file"
      else
        timeout 900 "$root/bench/app/export-identity.sh" "$app" "$bin" "$master" "$out/app-export" > "$out/app-export.log" 2>&1
        code=$?
        # export-identity.sh's 4 with its own words is a build refused exactly as listed (its header): the line's state
        # of its own, never a pass; a 4 without those words is a failure
        if [ $code = 4 ]; then
          if tail -1 "$out/app-export.log" | grep -q "^export-identity: REFUSED AS LISTED: "; then code=refused; else code=1; fi
        fi
        result app-export local $(($(now) - s)) $code "$(tail -1 "$out/app-export.log")" "$file"
      fi
      ;;
    app-export-accept)
      if export_refused; then
        result app-export-accept local 0 notrun "no export build: the frontend's build is refused, as app-export says" "$file"
      elif [ -z "$manifest" ] && [ -n "$app" ] && [ -n "$master" ] && grep -q "identical to master's build" "$out/app-export.log" 2>/dev/null; then
        result app-export-accept local 0 0 "no manifest: the export is identical to master's" "$file"
      elif [ -z "$app" ] || [ -z "$master" ] || [ -z "$manifest" ]; then
        result app-export-accept local 0 skip "needs --app, --master and --export-manifest" "$file"
      else
        timeout 900 "$root/bench/app/export-accept.sh" "$manifest" "$app" "$bin" "$master" "$out/app-export-accept" "$wt" > "$out/app-export-accept.log" 2>&1
        code=$?
        result app-export-accept local $(($(now) - s)) $code "$(tail -1 "$out/app-export-accept.log")" "$file"
      fi
      ;;
    app-api-time)
      if [ -z "$app" ] || [ -z "$master" ]; then
        result $1 local 0 skip "needs --app and --master" "$file"
      elif [ -n "$(kind "$version")" ]; then
        result $1 local 0 1 "$bin is $version, not a plain build; the API's type phase is compared between two plain builds" "$file"
      else
        APP_ROOT=$(app_root) timeout 1500 python3 "$root/bench/pairs.py" api "$master" "$bin" --out "$out/app-api-time" > "$out/$1.log" 2>&1
        code=$?
        result $1 local $(($(now) - s)) $code "$(tail -1 "$out/$1.log")" "$file"
      fi
      ;;
    app-api | app-api-test)
      if [ -z "$app" ] || [ -z "$master" ]; then
        result $1 local 0 skip "needs --app and --master" "$file"
      else
        APP_ROOT=$(app_root) timeout 600 "$root/bench/app/api-check.sh" $([ $1 = app-api ] || echo --test) "$bin" "$master" > "$out/$1.log" 2>&1
        code=$?
        result $1 local $(($(now) - s)) $code "$(tail -1 "$out/$1.log")" "$file"
      fi
      ;;
    app-workers)
      if [ -z "$app" ]; then
        result $1 local 0 skip "needs --app" "$file"
      else
        APP_ROOT=$(app_root) OUT="$out/app-workers" timeout 1500 "$root/bench/app/workers-check.sh" "$bin" > "$out/$1.log" 2>&1
        code=$?
        result $1 local $(($(now) - s)) $code "$(tail -1 "$out/$1.log")" "$file"
      fi
      ;;
    app-chain)
      if [ -z "$app" ]; then
        result app-chain local 0 skip "needs --app" "$file"
      else
        code=0
        for side in frontend api; do
          timeout 600 "$root/bench/app/chain.sh" "$app" "$bin" "$out/app-chain/$side" $side > "$out/app-chain-$side.log" 2>&1 || code=1
        done
        result app-chain local $(($(now) - s)) $code "$(chain_counts "$out/app-chain-frontend.log" "$out/app-chain-api.log")$([ -n "$CHAIN_KNOWN" ] || echo "; no CHAIN_KNOWN, no known rows")" "$file"
      fi
      ;;
    app-cypress)
      if [ -z "$app" ] || [ -z "${APP_CYPRESS:-}" ]; then
        result app-cypress local 0 skip "needs --app and APP_CYPRESS, the application's end-to-end suite script" "$file"
      elif export_refused; then
        result app-cypress local 0 notrun "no export build: the frontend's build is refused, as app-export says" "$file"
      else
        timeout 7200 "$APP_CYPRESS" "$bin" "$out/app-cypress" > "$out/app-cypress.log" 2>&1
        code=$?
        result app-cypress local $(($(now) - s)) $code "$(tail -1 "$out/app-cypress.log")" "$file"
      fi
      ;;
    app-fix)
      if [ -z "$app" ]; then
        result app-fix local 0 skip "needs --app" "$file"
      elif ! fix_pin=$(app_fix_pin "$(app_root)" "$app_fix_since"); then
        result app-fix local 0 1 "$fix_pin" "$file"
      elif [ "$fix_pin" = predates ]; then
        result app-fix local 0 skip "the pinned snapshot predates the rules' migration${app_fix_since:+ ($app_fix_since)}" "$file"
      else
        timeout 2700 "$root/bench/app/fix.sh" "$(app_root)" "$bin" "$out/app-fix" > "$out/app-fix.log" 2>&1
        code=$?
        result app-fix local $(($(now) - s)) $code "$(tail -1 "$out/app-fix.log")" "$file"
      fi
      ;;
    app-scalac)
      if [ -z "$app" ]; then
        result app-scalac local 0 skip "needs --app" "$file"
      else
        { (cd "$wt" && TEQ=$bin timeout 900 ./tests/scalac-oracle.sh "$out/scalac-oracle") && \
          APP_ROOT=$(app_root) timeout 3600 "$root/bench/app/api-scalac-diff.sh" "$bin" "$out/app-scalac"; } > "$out/app-scalac.log" 2>&1
        code=$?
        [ $code != 0 ] || [ -z "$(lacking "$out/app-scalac.log")" ] || { echo "gate: a skip: $(lacking "$out/app-scalac.log")" >> "$out/app-scalac.log"; code=1; }
        result app-scalac local $(($(now) - s)) $code "$(tail -1 "$out/app-scalac.log")$([ -n "$SCALAC_KNOWN" ] || echo "; no SCALAC_KNOWN, no known rows")" "$file"
      fi
      ;;
  esac
}
# project_lines_of <project>: its selected lines, in the chain's order.
project_lines_of() {
  local name
  for name in $project_lines; do [[ $name == $1-* ]] && selected "$name" && echo "$name"; done
}
# project_script <project>: the script whose verbs a project's lines run and the arguments before the verb:
# bench/<project>/<project>.scala, or bench/mill-reference.scala with the project's name for Tyrian and Indigo.
project_script() {
  case $1 in
    tyrian|indigo) echo "bench/mill-reference.scala -- $1" ;;
    *) echo "bench/$1/$1.scala --" ;;
  esac
}
# project_preflight <project> <verb>: what a verb needs before it runs: Tyrian's and Indigo's run a browser that
# makes a WebGL2 context, which headless Chrome does through SwiftShader.
project_preflight() {
  case $1-$2 in
    tyrian-run|indigo-run) echo "timeout 120 node bench/smoke.mjs webgl && " ;;
  esac
}
# project_env <project>: the assignments a project's verbs run under (never TEQ_PLUGIN_VERSION, which the lines unset:
# their exports take the head's sbt-teq, published by the export for its digest, whatever plugin a machine's login
# shell names for another use): Indigo's at one typer worker, whose whole
# compile stays under 3 GB where the automatic count's (eight) reached 22.2 GB, past a driver's 16 GB allowance (the
# parallel typer's growth on indigo.js, a found line of its own).
project_env() {
  case $1 in
    indigo) echo "TEQ_THREADS=1 " ;;
  esac
}
# project_record <verb>: what a project's verb takes for the gate's --record: compile, test and run step their records
# from a passing run (bench/reference/records.scala), which the gate installs once every line passed.
project_record() {
  case $record-$1 in
    1-compile | 1-test | 1-run) echo " --record" ;;
  esac
}
# local_project <project>: the project's lines over its checkout here (--lila, --airstream, --laminar, --tyrian, --indigo), one after
# another: bench/<project>/<project>.scala's verbs, its logs and caches in a directory beside the worktree (the
# drivers keep them outside the repository), fresh at its export, and its logs copied into the attempt's afterwards.
# --record is not forwarded here, where the verbs would write the worktree's records as each passes: a record's step
# over a checkout of one's own is the verb's --record, run by hand.
local_project() {
  local p=$1 verb name s code checkout=${!1} d
  d=$(dirname "$wt")/gate-projects-$head/$p
  for name in $(project_lines_of "$p"); do
    verb=${name#$p-}
    s=$(now)
    [ $verb != export ] || rm -rf "$d"
    mkdir -p "$d" "$out/$p"
    (cd "$wt" && eval "$(project_preflight $p $verb)true" && env -u TEQ_PLUGIN_VERSION $(project_env $p)timeout 3600 "$bin" interp $(project_script $p) "$verb" "$checkout" "$d" --teq "$bin") > "$out/$p-$verb.log" 2>&1
    code=$?
    find "$d" -maxdepth 2 -name '*.log' -exec cp {} "$out/$p/" \;
    result "$p-$verb" local $(($(now) - s)) $code "$(grep -E "^(FAIL )?$p: " "$out/$p-$verb.log" | tail -1)" "$out/local.results"
  done
}
# The lines here run at once, but the export's acceptance after its identity (it reads the identity's log, and with
# a manifest builds master's saved export as the identity does), and then the end-to-end suite alone (its specs wait
# on the application's services within the browser's timeouts), the memory line alone (its growth rows depend on
# the machine's load) and the asymptotic probes alone (their growth ratios likewise); the budget programs are
# generated once before the two instruction lines read them. The binary of the head is built first when it is
# missing or not the head's.
local_half() {
  local s code name filter
  # a run over named programs alone (tests/support/cases.sh's TEQ_CASES, TEQ_ERRORS) is never a gate's line: every
  # line of this half reads red at once, the filter named, and nothing is built for lines that cannot pass
  if [ -n "${TEQ_CASES:-}${TEQ_ERRORS:-}" ]; then
    filter="FAIL: a filter of the programs is set in the gate's environment (${TEQ_CASES:+TEQ_CASES=$TEQ_CASES }${TEQ_ERRORS:+TEQ_ERRORS=$TEQ_ERRORS}): a gate's line runs its suite whole"
    for name in $local_lines $project_lines; do
      [[ " $local_lines $here_lines " == *" $name "* ]] && selected $name && result $name local 0 1 "$filter" "$out/local.results"
    done
    now > "$out/local.ended"
    return 1
  fi
  if [ $local_build = 1 ]; then
    s=$(now)
    (cd "$wt" && timeout 1500 cargo build --release) > "$out/build-local.log" 2>&1
    code=$?
    version=$("$bin" --version 2> /dev/null)
    [ $code != 0 ] || [[ "$full" == "$(echo "$version" | awk '{print $3}')"* ]] || { echo "the build is ${version:-missing}, not the head $head" >> "$out/build-local.log"; code=1; }
    result build local $(($(now) - s)) $code "the reference machine's binary of the head: $(tail -1 "$out/build-local.log")" "$out/local.results"
    if [ $code != 0 ]; then
      for name in $local_lines $project_lines; do
        [[ " $local_lines $here_lines " == *" $name "* ]] && selected $name && result $name local 0 1 "not run: no binary of the head here (build-local.log)" "$out/local.results"
      done
      now > "$out/local.ended"
      return 1
    fi
  fi
  if [ -n "$master" ] && { selected instructions || selected instructions-derive; } && [ -n "$(kind "$version")" ]; then
    for name in instructions instructions-derive; do
      selected $name && result $name local 0 1 "$bin is $version, not a plain build; the instruction comparison is of two plain builds" "$out/local.results"
    done
  elif selected instructions || selected instructions-derive; then
    (work=out/budget && . bench/programs.sh) > "$out/budget-programs.log" 2>&1
    local_line instructions &
    local_line instructions-derive &
  fi
  local_line records &
  local_line no-caps &
  local_line tree-paths &
  local_line size &
  { local_line app-export; local_line app-export-accept; } &
  local_line app-api &
  local_line app-api-test &
  local_line app-workers &
  local_line app-chain &
  local_line app-scalac &
  for p in $here_projects; do local_project $p & done
  wait
  local_line app-api-time
  local_line app-cypress
  local_line app-fix
  local_line memory
  local_line asymptotics
  now > "$out/local.ended"
}
# app_root: the application's checkout, the --app build file's root.
app_root() {
  python3 -c 'import json, os, sys; f = sys.argv[1]; print(os.path.normpath(os.path.join(os.path.dirname(f), json.load(open(f)).get("root", "../../.."))))' "$app"
}
# The two chains' summary lines as one: per side its counts and the module it defers, or the build that failed.
chain_counts() {
  python3 - "$@" <<'PYEOF'
import re, sys
parts = []
for log in sys.argv[1:]:
    lines = [l.rstrip() for l in open(log) if l.startswith("chain ")] or ["chain ?: no summary"]
    m = re.match(r"chain (\w+): .*; (\d+ files identical, \d+ listed, \d+ differ)(?:; deferred: (\S+))?", lines[-1])
    parts.append(f"{m.group(1)} {m.group(2)}" + (f", {m.group(3)} deferred" if m.group(3) else "") if m else lines[-1][:200])
print("; ".join(parts))
PYEOF
}
local_started=$(now)
if [ $local_selected = 1 ]; then
  { local_half; rc=$?; echo "$rc" > "$out/local.exit"; exit "$rc"; } &
  local_pid=$!
fi

# The suites the machines are to run, known before either half claims.
want=()
for entry in "${machine[@]}"; do
  name=${entry%% *}
  selected "$name" || continue
  path=$(script_of "${entry#* }")
  if [ -n "$path" ] && [ ! -e "$wt/$path" ]; then
    result "$name" - 0 skip "no $path in this tree"
    continue
  fi
  pn=$(pieces_of "$name")
  if [ -z "$pn" ]; then
    want+=("$entry")
  else
    for k in $(seq 1 "$pn"); do want+=("$name.$k/$pn ${entry#* } --piece $k/$pn"); done
  fi
done
for entry in "${want[@]}"; do echo "$entry"; done > "$tmp/want"
[ ${#want[@]} -gt 0 ] || touch "$tmp/shards.none" "$tmp/shards.asked"
# The plan's times, which the dealer reads: the recorded rows, then a row for each piece without one of its own, its
# suite's time divided among the pieces.
python3 - tests/gate-times.txt "$tmp/want" > "$tmp/times" <<'PY'
import sys
times = {}
for l in open(sys.argv[1]):
    if l.strip() and not l.startswith("#"):
        name, secs = l.split()
        times[name] = int(secs)
        print(name, secs)
for l in open(sys.argv[2]):
    name = l.split()[0]
    suite, _, piece = name.partition(".")
    if piece and name not in times and suite in times:
        print(name, round(times[suite] / int(piece.split("/")[1])))
PY

# sha256 <file>: its digest.
sha256() { { sha256sum "$1" 2> /dev/null || shasum -a 256 "$1"; } | cut -d' ' -f1; }
# free_hosts <pool>: the free machines, but, while project lines are to run, those the projects' half reserved (the
# machines it dealt chains to, $tmp/projects.reserved) and every machine holding a project it has not dealt yet (a
# pool line's holds=<project>,..., or the one GATE_LILA_MACHINE names): all the projects wanted before its first ask,
# then those still pending ($tmp/projects.pending, a holder busy at an ask that may be free at the next), until it has
# settled, every project dealt or given up. A machine the shards or the comparison claim is so never one the
# projects' half is waiting for.
pool_hosts() {
  local reserved= pending=$projects
  [ ! -e "$tmp/projects.reserved" ] || reserved=$(tr '\n' ' ' < "$tmp/projects.reserved")
  [ ! -e "$tmp/projects.asked" ] || pending=$(cat "$tmp/projects.pending" 2> /dev/null)
  [ ! -e "$tmp/projects.settled" ] || pending=
  echo "$2" | awk -v mode="$1" -v want="$pending" -v named="${GATE_LILA_MACHINE:-}" -v reserved=" $reserved " '
    function holder(   i, j, n, h, w, have) {
      if (named != "") return $1 == named
      for (i = 3; i <= NF; i++) if ($i ~ /^holds=/) { n = split(substr($i, 7), h, ","); for (j = 1; j <= n; j++) have[h[j]] = 1 }
      n = split(want, w, " ")
      for (j = 1; j <= n; j++) if (w[j] in have) return 1
      return 0
    }
    $2 == "free" && !(mode == "skip" && (index(reserved, " " $1 " ") || (want != "" && holder()))) { print $1 }'
}
free_hosts() {
  if [ -n "$projects" ]; then pool_hosts skip "$1"; else pool_hosts all "$1"; fi
}
# ship <handle> <log>: the builder's binary ($tmp/teq-head) mirrored to that machine as teq-head and announced there
# (defined before the halves start, which ship it too).
ship() {
  "$ra/sync.sh" "$1" "$tmp/teq-head" > "$2" 2>&1 &&
    "$ra/run.sh" "$1" teq -t 60 "echo $(cat "$tmp/head.from") $(cat "$tmp/head.digest") > ../teq-head/ready" >> "$2" 2>&1
}
# prepare <free machines> <lines>: how many of the free machines the comparison prepares: one a line (at most
# GATE_COMPARE_MACHINES, the others left to the shards), leaving the shards one when there are suites, and one at
# least, whatever the shards' end (the suites in pieces end later with every machine taken from them, which kept one
# machine and the lines one after another). Which of them measure is decided when the suites have ended (deal_lines),
# side by side when the gate is late.
prepare() {
  local most=$(($1 - ($(grep -c . "$tmp/want") > 0 ? 1 : 0)))
  local lines=$(echo $2 | wc -w)
  [ $lines -lt $most ] && most=$lines
  [ -z "$compare_most" ] || [ $compare_most -ge $most ] || most=$compare_most
  echo $((most > 0 ? most : 1))
}
# deal_lines <seconds so far> <machines ready> <lines>: the lines dealt to the fewest of the machines, in their order,
# with which the gate ends within GATE_COMPARE_TARGET seconds (the time so far, the lines' recorded times dealt longest
# first to the machine with the least, and two minutes for the measure's variance and the collection), all of them
# when none fits; a line "<machine> <lines>" each, "none" for one that measures nothing, and a line "# <the decision>".
deal_lines() {
  python3 - tests/gate-times.txt "$1" "$2" "$3" "$compare_target" <<'PY'
import sys
times = {}
for l in open(sys.argv[1]):
    if l.strip() and not l.startswith("#"):
        name, secs = l.split()
        times[name] = int(secs)
so_far, hosts, lines = int(sys.argv[2]), sys.argv[3].split(), sys.argv[4].split()
target = int(sys.argv[5])
def deal(k):
    load, dealt = [0] * k, [[] for _ in range(k)]
    for name in sorted(lines, key=lambda n: -times.get(n, 120)):
        i = load.index(min(load))
        load[i] += times.get(name, 120)
        dealt[i].append(name)
    return max(load, default=0), dealt
k = len(hosts)
for n in range(1, len(hosts) + 1):
    if so_far + deal(n)[0] + 120 <= target:
        k = n
        break
end, dealt = deal(k) if hosts else (0, [])
for i, h in enumerate(hosts):
    print(h, " ".join(n for n in lines if i < k and n in dealt[i]) or "none")
if not hosts:
    print(f"# no comparison machine ready to measure{''.join(' ' + n for n in lines)}")
else:
    print(f"# measure: the lines on {k} of {len(hosts)} machines ready, {so_far} s into the gate, by the recorded "
          f"times {end} s more: " + "; ".join(f"{hosts[i]} {' '.join(n for n in lines if n in dealt[i])}" for i in range(k)))
PY
}

# extra_machine <lines>: once the projects have ended, one more free machine for the comparison where it holds fewer
# than its lines: claimed, a named kind's released (no timing line runs on another host's kind), and kept only where
# master's and the reference's builds are kept under its ~/teq-bin by their sources (tests/gate-compare.sh's
# `artifact`); then prepared as the others are (compare_on), marked $tmp/extra.<machine>. The measure does not wait for
# it (compare_half, end_extra). Its claim is announced as the comparison's others are ($tmp/extra.claiming, which a
# stop waits for, claim.sh bounding itself) and none starts once the gate stops or the lines are dealt; the handle is
# recorded ($tmp/xclaim.<machine>) before any question to the machine, so that every exit releases it.
extra_machine() {
  local lines=$1 file=$out/compare.results answer host handle kept s=$(now)
  answer=$(timeout 60 "$ra/pool.sh" 2>&1) || return 0
  for host in $(pool_hosts all "$answer"); do
    [ ! -e "$tmp/cclaim.$host" ] && [ ! -e "$tmp/gclaim.$host" ] || continue
    touch "$tmp/extra.claiming"
    [ ! -e "$tmp/stop" ] && [ ! -e "$tmp/compare.dealt" ] || { rm -f "$tmp/extra.claiming"; return 0; }
    handle=$("$ra/claim.sh" "gate-$head" "$host" 2> "$tmp/claim-err.extra") || { rm -f "$tmp/extra.claiming"; continue; }
    echo "$handle" > "$tmp/xclaim.$host"
    rm -f "$tmp/extra.claiming"
    "$ra/run.sh" "$handle" teq -t 30 'echo "kind ${GATE_KIND:-}"; echo "host ${GATE_HOST:-}"' > "$tmp/look.$host" 2> /dev/null
    if [ -n "$(sed -n 's/^kind \(..*\)$/\1/p' "$tmp/look.$host" | tail -1)" ]; then
      release "$handle"
      continue
    fi
    where_of "$tmp/look.$host" "$tmp/cwhere.$host" || :
    kept=$("$ra/run.sh" "$handle" teq -t 30 "ls ~/teq-bin/$master_source-*/teq ~/teq-bin/$reference_source-*/teq 2> /dev/null | wc -l" 2> /dev/null | tail -1)
    # said before the release, so that a stop after the release never loses the line
    if [ "${kept:-0}" -lt 2 ]; then
      result compare "$host" $(($(now) - s)) 0 "not a fourth comparison machine: master's and the reference's builds are not kept there (~/teq-bin); released" "$file"
      release "$handle" || result compare "$host" 0 1 "release: $handle not released: $(tail -1 "$tmp/release.$(mark "$handle")")" "$file"
      return 0
    fi
    echo "$handle $(($(now) - s))" > "$tmp/cclaim.$host"
    touch "$tmp/extra.$host"
    echo "$(clock) comparison: $host taken once the projects ended, its builds kept, prepared for$lines"
    result compare "$host" $(($(now) - s)) 0 "claim: $host taken once the projects ended, master's and the reference's builds kept there, $handle" "$file"
    compare_on "$handle" "$lines"
    return 0
  done
}

# The comparison's half, in the background beside the shards: its results go to their own file. The shards hand it
# the head's binary through $tmp: the directory $tmp/teq-head (mirrored to a machine as the project teq-head) and
# $tmp/head.ready once it holds the builder's build ($tmp/head.digest its digest), $tmp/head.failed when no shard
# built one; $tmp/shards.claimed when the shards hold machines, $tmp/shards.asked once their first claim is over,
# $tmp/shards.none when they will hold none.
compare_half() {
  local file=$out/compare.results s handle host pool= answer i left deadline lines= name free k=1 held j pending ready
  for name in $compare; do selected $name && lines="$lines $name"; done
  s=$(now)
  deadline=$((s + ${GATE_CLAIM_WAIT:-1200}))
  # At the first ask that finds free machines, how many the comparison prepares (prepare); then it claims them, and
  # asks again while it holds none.
  for i in $(seq 1 100000); do
    left=$((deadline - $(now)))
    answer=$(timeout $((left > 30 ? left : 30)) "$ra/pool.sh" 2>&1) && pool=$answer
    free=$(free_hosts "$pool")
    if [ -n "$free" ] && [ ! -e "$tmp/compare.k" ]; then
      k=$(prepare "$(echo "$free" | wc -l)" "$lines")
      echo "$k" > "$tmp/compare.k"
    fi
    for host in $free; do
      [ ! -e "$tmp/gclaim.$host" ] || continue
      [ "$(ls "$tmp"/cclaim.* 2> /dev/null | wc -l)" -lt "$k" ] || break
      touch "$tmp/compare.claiming"
      [ ! -e "$tmp/stop" ] || { rm -f "$tmp/compare.claiming"; break 2; }
      if handle=$("$ra/claim.sh" "gate-$head" "$host" 2> "$tmp/claim-err.compare"); then
        # A machine whose login environment names a kind (GATE_KIND: another host's) runs no timing line: released at
        # once and never asked again by this half (its record, gclaim, released at the exit if this release failed).
        "$ra/run.sh" "$handle" teq -t 30 'echo "kind ${GATE_KIND:-}"; echo "host ${GATE_HOST:-}"' > "$tmp/look.$host" 2> /dev/null
        if [ -n "$(sed -n 's/^kind \(..*\)$/\1/p' "$tmp/look.$host" | tail -1)" ]; then
          echo "$handle" > "$tmp/gclaim.$host"
          release "$handle"
          result compare "$host" 0 0 "not a comparison machine: its kind is named (GATE_KIND), and no timing line runs on another host's kind; released" "$file"
        else
          where_of "$tmp/look.$host" "$tmp/cwhere.$host" || :
          echo "$handle $(($(now) - s))" > "$tmp/cclaim.$host"
        fi
      fi
      rm -f "$tmp/compare.claiming"
    done
    touch "$tmp/compare.asked"
    ls "$tmp"/cclaim.* > /dev/null 2>&1 && break
    left=$((deadline - $(now)))
    [ $left -gt 0 ] || break
    sleep $((left < poll ? left : poll))
  done
  if ! ls "$tmp"/cclaim.* > /dev/null 2>&1; then
    pool=$(echo "$pool" | awk '{printf "%s%s", sep, $0; sep = "; "}' | tr -s ' ')
    for name in $lines; do result $name - $(($(now) - s)) 1 "not run: claim timeout after $(($(now) - s))s (GATE_CLAIM_WAIT); the pool at the last ask: $pool" "$file"; done
    now > "$out/compare.ended"
    return
  fi
  # Every machine held is prepared for every line (its syncs, master's and the reference's builds, the head's binary),
  # beside the suites, all of them mirroring one clone of master's sources and one of the reference's (where their
  # sources differ), the gate's own.
  mkdir -p "$tmp/compare-trees"
  if ! { git clone -q --shared --no-checkout "$(git -C "$wt" rev-parse --path-format=absolute --git-common-dir)" "$tmp/compare-trees/teq-master" &&
    git -C "$tmp/compare-trees/teq-master" checkout -q -f --detach "$crev"; }; then
    echo "no clone of master at $crev" > "$tmp/compare-trees/failed"
  elif [ "$reference_source" != "$master_source" ] && ! { git clone -q --shared --no-checkout "$(git -C "$wt" rev-parse --path-format=absolute --git-common-dir)" "$tmp/compare-trees/teq-reference" &&
    git -C "$tmp/compare-trees/teq-reference" checkout -q -f --detach "$refrev"; }; then
    echo "no clone of the reference at $refrev" > "$tmp/compare-trees/failed"
  else
    touch "$tmp/compare-trees/ready"
  fi
  held=$(for f in "$tmp"/cclaim.*; do echo "${f#$tmp/cclaim.}"; done)
  echo "$(clock) comparison: $(echo $held) prepared for$lines"
  for host in $held; do
    read -r handle j < "$tmp/cclaim.$host"
    result compare "$host" "$j" 0 "claim: waited ${j}s for a comparison machine, $handle$(w=$(cat "$tmp/cwhere.$host" 2> /dev/null); [ -z "$w" ] || echo ", on the host $w")" "$file"
    compare_on "$handle" "$lines" &
  done
  # The measure: once the suites of the pool's shards (a named kind's machines are another host's) and the projects'
  # have ended and every machine held waits to measure or has ended, the lines go to as few of the machines ready as
  # end the gate within GATE_COMPARE_TARGET, by the time it has taken so far and the lines' recorded times (deal_lines);
  # the others measure nothing.
  while :; do
    if [ -n "$projects" ] && [ -e "$out/projects.ended" ] && [ ! -e "$tmp/pool.ended" ] && [ ! -e "$tmp/extra.asked" ] &&
      [ "$(echo $held | wc -w)" -lt "$(echo $lines | wc -w)" ]; then
      touch "$tmp/extra.asked"
      extra_machine "$lines" &
      echo $! > "$tmp/extra.pid"
    fi
    if hosts_quiet; then
      pending=0
      for host in $held; do
        grep -q '^measure-wanted ' "$tmp/compare-$host/status" 2> /dev/null || [ "$(tail -1 "$tmp/compare-$host/status" 2> /dev/null)" = done ] || pending=1
      done
      [ $pending = 1 ] || break
    fi
    [ $(now) -lt $((s + ${GATE_COMPARE_SECONDS:-3600})) ] || break
    sleep $cpoll
  done
  # the machines held, and the one taken once the projects ended where it is waiting to measure by now
  held=$(for f in "$tmp"/cclaim.*; do echo "${f#$tmp/cclaim.}"; done)
  ready=$(for host in $held; do grep -q '^measure-wanted ' "$tmp/compare-$host/status" 2> /dev/null && echo $host; done)
  deal_lines $(($(now) - gate_started)) "$(echo $ready)" "$lines" > "$tmp/compare.assign.new" && mv "$tmp/compare.assign.new" "$tmp/compare.assign"
  touch "$tmp/compare.dealt"
  end_extra "$(echo $ready)"
  result compare - 0 0 "$(sed -n 's/^# //p' "$tmp/compare.assign")" "$file"
  echo "$(clock) comparison: $(sed -n 's/^# //p' "$tmp/compare.assign")"
  wait
  now > "$out/compare.ended"
}
# earlier_job: run on a comparison machine before its job starts, and to end it (end_job): the job there (the pid
# out/compare/pid names, a live process whose command is out/compare/gate-compare.sh, so that a pid the system has
# given another process since is never one) is ended with every process under it (the whole tree stopped first, so
# that none starts another, then ended), so that no two jobs share out/compare: the old one would append to the new
# one's status, take its measure file and, at its end, remove its pid file. It says "an earlier gate's job ended: pid
# <p>" once none of them lives (at most ten seconds, then KILL), "... still running: pids ..." otherwise.
read -r -d '' earlier_job << 'EOF' || :
p=$(cat out/compare/pid 2> /dev/null)
if [ -n "$p" ] && ps -o args= -p "$p" 2> /dev/null | grep -q "out/compare/gate-compare\.sh"; then
  all=$p; new=$p
  while [ -n "$new" ]; do
    kill -STOP $new 2> /dev/null
    new=$(for q in $new; do pgrep -P "$q"; done | tr '\n' ' '); all="$all $new"
  done
  kill -TERM $all 2> /dev/null; kill -CONT $all 2> /dev/null
  for i in 1 2 3 4 5 6 7 8 9 10 11; do
    alive=; for q in $all; do kill -0 "$q" 2> /dev/null && alive="$alive $q"; done
    [ -n "$alive" ] || break
    [ $i -lt 10 ] || kill -KILL $alive 2> /dev/null
    sleep 1
  done
  if [ -n "$alive" ]; then echo "an earlier gate's job still running: pids$alive"; else echo "an earlier gate's job ended: pid $p"; fi
fi
EOF
# end_job <handle> <dir>: the comparison's job on that claim's machine ended (earlier_job) before the claim is
# released; on stdout "its job ended (pid <p>)" or "no job of it running", exit 0; or, where the stop command did not
# run (twice) or a process of the job outlived it, "its job left running: ...", exit 1.
end_job() {
  local i last left ended
  for i in 1 2; do
    "$ra/run.sh" "$1" teq -t 30 "$earlier_job; echo stop-ran" > "$2/stopped" 2>&1
    grep -q -x stop-ran "$2/stopped" && break
  done
  last=$(grep -v -x '' "$2/stopped" | tail -1 | cut -c1-120)
  left=$(sed -n "s/^an earlier gate's job still running: //p" "$2/stopped" | head -1)
  ended=$(sed -n "s/^an earlier gate's job ended: //p" "$2/stopped" | head -1)
  if ! grep -q -x stop-ran "$2/stopped"; then
    echo "its job left running: the stop did not run, twice ($last)"
    return 1
  elif [ -n "$left" ]; then
    echo "its job left running: $left"
    return 1
  elif [ -n "$ended" ]; then
    echo "its job ended ($ended)"
  else
    echo "no job of it running"
  fi
}
# where_of <look file> <file>: the host a machine's look names (`host <name>`), else `kind:<kind>` for a machine whose
# look names a kind (another host's, as before), else an empty line: the gate host, the pool's; published to <file>
# whole, at once (written beside it, then moved). A look that does not hold both its lines (`kind ...` and `host ...`:
# one that did not run, or ran and said nothing) and a parse that fails publish nothing: the machine's host stays
# unknown, which the measure's condition reads as on every comparison host.
where_of() {
  local h k
  grep -q '^kind ' "$1" 2> /dev/null && grep -q '^host ' "$1" 2> /dev/null || return 1
  h=$(sed -n 's/^host \([A-Za-z0-9_.-][A-Za-z0-9_.-]*\)$/\1/p' "$1") || return 1
  k=$(sed -n 's/^kind \([A-Za-z0-9_-][A-Za-z0-9_-]*\)$/\1/p' "$1") || return 1
  h=$(echo "$h" | tail -1)
  k=$(echo "$k" | tail -1)
  { if [ -n "$h" ]; then echo "$h"; elif [ -n "$k" ]; then echo "kind:$k"; else echo; fi; } > "$2.new" && mv "$2.new" "$2"
}
# off_host: whether every comparison machine held names its host ($tmp/cwhere.<machine>), so that the comparison
# shares no host with the pool; false with none held.
off_host() {
  local f any=0
  for f in "$tmp"/cclaim.*; do
    [ -e "$f" ] || continue
    any=1
    [ -n "$(cat "$tmp/cwhere.${f#$tmp/cclaim.}" 2> /dev/null)" ] || return 1
  done
  [ $any = 1 ]
}
# hosts_quiet: whether the comparison may measure now. Off the gate host: once the shards have started (or none) and
# the projects' claims are settled (or none), no machine busy with the gate's jobs ($tmp/busy.<machine>) is on a
# comparison machine's host, one whose host is not read yet counting as on it. On the gate host: once the pool's shards
# and the projects have ended, as before.
hosts_quiet() {
  local f m w hs
  if ! off_host; then
    [ -e "$tmp/pool.ended" ] && { [ -z "$projects" ] || [ -e "$out/projects.ended" ]; }
    return
  fi
  { [ -e "$tmp/shards.launched" ] || [ -e "$tmp/shards.none" ]; } && { [ -z "$projects" ] || [ -e "$tmp/projects.settled" ]; } || return 1
  # each comparison host between single spaces (tr ends each with one): an empty host, the gate host's, never matches
  hs=" $(for f in "$tmp"/cclaim.*; do cat "$tmp/cwhere.${f#$tmp/cclaim.}"; done | tr '\n' ' ')"
  for f in "$tmp"/busy.*; do
    [ -e "$f" ] || continue
    m=${f#$tmp/busy.}
    [ -e "$tmp/where.$m" ] || return 1
    w=$(cat "$tmp/where.$m")
    case $hs in *" $w "*) return 1 ;; esac
  done
}
# end_tree <pid>: the process and every process under it ended at once, the tree stopped first so that none starts another.
end_tree() {
  local all=$1 new=$1 q
  while [ -n "$new" ]; do
    kill -STOP $new 2> /dev/null
    new=$(for q in $new; do pgrep -P "$q"; done | tr '\n' ' ')
    all="$all $new"
  done
  kill -TERM $all 2> /dev/null
  kill -CONT $all 2> /dev/null
}
# end_extra <ready>: the machine taken once the projects ended (extra_machine), where the deal found it not waiting to
# measure, ended in whatever state it is, never waited for: only its claim still in flight is awaited (claim.sh bounds
# itself), then its process here (end_tree), its job there (end_job) and its claim; each said.
end_extra() {
  local f host h why code i file=$out/compare.results s=$(now)
  [ -e "$tmp/extra.pid" ] || return 0
  for f in "$tmp"/extra.*; do
    host=${f#$tmp/extra.}
    case $host in asked | pid | claiming) continue ;; esac
    case " $1 " in *" $host "*) return 0 ;; esac
  done
  for i in $(seq 1 300); do [ -e "$tmp/extra.claiming" ] || break; sleep 1; done
  end_tree "$(cat "$tmp/extra.pid")"
  for f in "$tmp"/xclaim.*; do
    [ -e "$f" ] || continue
    host=${f#$tmp/xclaim.}
    read -r h _ < "$f"
    [ ! -e "$tmp/released.$(mark "$h")" ] || continue
    mkdir -p "$tmp/compare-$host"
    why=$(end_job "$h" "$tmp/compare-$host")
    code=$?
    if release "$h"; then
      result compare "$host" $(($(now) - s)) $code "not dealt, not ready at the deal: $why; released" "$file"
    else
      result compare "$host" $(($(now) - s)) 1 "not dealt, not ready at the deal: $why; $h not released: $(tail -1 "$tmp/release.$(mark "$h")")" "$file"
    fi
  done
}
# machine_start: what a machine prints at its start, `pressure <file> <its first line>`, the machine's own CPU pressure
# where it has one (its cgroup's, /sys/fs/cgroup/cpu.pressure in a container), else the system's (/proc/pressure/cpu,
# a container's host's), `pressure ` alone where neither gives a line (GATE_PRESSURE, set, a stand-in's planted
# reading), and `memory <MemAvailable in kB>`; start_line <file>: the two as a line of the gate's log, the file read
# named, and an unread pressure said so (--record keeps a named kind's floor there).
machine_start='p=; for f in /sys/fs/cgroup/cpu.pressure /proc/pressure/cpu; do l=$(head -1 "$f" 2> /dev/null); [ -z "$l" ] || { p="$f $l"; break; }; done; echo "pressure ${GATE_PRESSURE-$p}"; echo "memory $(sed -n "s/^MemAvailable: *\([0-9]*\) kB$/\1/p" /proc/meminfo 2> /dev/null)"'
start_line() {
  local p m mill
  p=$(sed -n 's/^pressure //p' "$1" | tail -1)
  m=$(sed -n 's/^memory \([0-9][0-9]*\)$/\1/p' "$1" | tail -1)
  mill=$(sed -n 's/^mill //p' "$1" | tail -1)
  echo "cpu pressure $([ -n "$p" ] && echo "${p#* } (${p%% *})" || echo "unread (no pressure file gave a line)"); $([ -n "$m" ] && echo "$((m / 1024)) MB free" || echo "free memory unread")$([ -z "$mill" ] || echo "; Mill held: $mill")"
}
# compare_on <handle> <lines>: that machine prepared for the lines and measuring those the comparison deals it, its
# logs under $out/compare-<machine>/.
compare_on() {
  local handle=$1 lines=" $2" host=${1%%/*} file=$out/compare.results t=$tmp/compare-${1%%/*} from seen=0 answered=0
  local refdir= reftree=../teq-master tree i job envs deadline left name code secs last s=$(now) logs=$out/compare-${1%%/*} measured=0 here
  local n moved asked=0 answer gone= stall=${GATE_COMPARE_STALL:-300}
  mkdir -p "$t"
  # master's sources and the reference's, the comparison's one clone of each (compare_half), mirrored as projects
  if [ ! -e "$tmp/compare-trees/ready" ]; then
    result compare "$host" 0 1 "sync: $(cat "$tmp/compare-trees/failed" 2> /dev/null || echo "no clone of master at $crev")" "$file"
    release "$handle"
    return
  fi
  if [ -d "$tmp/compare-trees/teq-reference" ]; then
    refdir=$tmp/compare-trees/teq-reference
    reftree=../teq-reference
  fi
  i=$(now)
  for tree in "$wt" "$tmp/compare-trees/teq-master" $refdir; do
    "$ra/sync.sh" "$handle" "$tree" >> "$t/sync" 2>&1 || { result compare "$host" $(($(now) - i)) 1 "sync: $(tail -1 "$t/sync")" "$file"; release "$handle"; return; }
  done
  result compare "$host" $(($(now) - i)) 0 "sync: the head, master ($crev) and the reference ($refrev) mirrored for$lines" "$file"
  # the machine at its start, a line of the gate's log: its CPUs' pressure (its host's: /proc/pressure/cpu) and its
  # free memory
  "$ra/run.sh" "$handle" teq -t 30 "$machine_start" > "$t/start" 2> /dev/null
  echo "$(clock) $host (comparison): $(start_line "$t/start")"
  # the head's origin is decided once the shards' first claim is over
  for i in $(seq 1 120); do [ -e "$tmp/shards.asked" ] && break; sleep 5; done
  from=
  [ -e "$tmp/shards.none" ] && from=here
  [ -e "$tmp/shards.asked" ] && [ ! -e "$tmp/shards.claimed" ] && from=here
  job=$(base64 < tests/gate-compare.sh | tr -d '\n')
  envs="GATE_HEAD=$head GATE_HEAD_REVISION=${kept_revision:-$head} GATE_HEAD_SOURCE=$head_source GATE_MASTER=$crev GATE_MASTER_SOURCE=$master_source GATE_MASTER_TREE=../teq-master"
  envs="$envs GATE_REFERENCE=$refrev GATE_REFERENCE_SOURCE=$reference_source GATE_REFERENCE_TREE=$reftree GATE_LINES=$(printf %q "$lines")"
  envs="$envs GATE_MEASURE_AFTER=1"
  [ -z "$from" ] || envs="$envs GATE_HEAD_FROM=here"
  "$ra/run.sh" "$handle" teq -t 60 "$earlier_job; rm -rf out/compare ../teq-head && mkdir -p out/compare && echo $job | base64 -d > out/compare/gate-compare.sh && { $envs nohup bash out/compare/gate-compare.sh > out/compare/job.out 2>&1 < /dev/null & }" > "$t/launch" 2>&1 ||
    { result compare "$host" 0 1 "the job did not start: $(tail -1 "$t/launch"); $(end_job "$handle" "$t")" "$file"; release "$handle"; return; }
  grep -h "^an earlier gate's job ended" "$t/launch" | sed "s/^/$(clock) $host (comparison): /"
  # Polled every 15 s (half of GATE_POLL_SECONDS) until GATE_COMPARE_SECONDS (default 3600) have passed since the
  # job started, or until the job is dead: its status has not grown for GATE_COMPARE_STALL seconds (300) and the
  # process out/compare/pid names is gone (a status alone says nothing: its measure-wanted wait is long and alive).
  deadline=$(($(now) + ${GATE_COMPARE_SECONDS:-3600}))
  touch "$t/status"
  moved=$(now)
  for i in $(seq 1 100000); do
    left=$((deadline - $(now)))
    [ $left -gt 0 ] || break
    if timeout $left "$ra/run.sh" "$handle" teq -t $((left < 60 ? left : 60)) 'cat out/compare/status 2> /dev/null' > "$t/status.new" 2> /dev/null; then
      tail -n +$((seen + 1)) "$t/status.new" | while read -r name code secs last; do
        [ "$name" = done ] || printf '%s %-8s %-18s [%s] %5ss  %s\n' "$(clock)" "$host" "$name" "$code" "$secs" "$(echo "$last" | cut -c1-100)"
      done
      n=$(wc -l < "$t/status.new")
      [ "$n" -gt "$seen" ] && moved=$(now)
      seen=$n
      mv "$t/status.new" "$t/status"
      [ "$(tail -1 "$t/status")" = done ] && break
      # a status still for the stall bound: whether the job lives, asked once a bound
      if [ $(($(now) - moved)) -ge $stall ] && [ $(($(now) - asked)) -ge $stall ]; then
        asked=$(now)
        answer=$("$ra/run.sh" "$handle" teq -t 30 'p=$(cat out/compare/pid 2> /dev/null); if [ -n "$p" ] && kill -0 "$p" 2> /dev/null; then echo alive "$p"; elif [ "$(tail -1 out/compare/status 2> /dev/null)" = done ]; then echo done; else echo gone "${p:-none}"; fi' 2> /dev/null | tail -1)
        case $answer in gone*) gone=$answer; break ;; esac
      fi
      if [ $answered = 0 ] && grep -q '^head-wanted ' "$t/status"; then
        if [ -e "$tmp/head.ready" ]; then
          "$ra/sync.sh" "$handle" "$tmp/teq-head" > "$t/head" 2>&1 &&
            "$ra/run.sh" "$handle" teq -t 60 "echo $(cat "$tmp/head.from") $(cat "$tmp/head.digest") > out/compare/head-ready" >> "$t/head" 2>&1 && answered=1
        elif [ -e "$tmp/head.failed" ] || [ -e "$tmp/shards.none" ]; then
          "$ra/run.sh" "$handle" teq -t 60 "echo no shard built the head > out/compare/build-head" > "$t/head" 2>&1 && answered=1
        fi
      fi
      # the lines this machine measures, once the comparison has dealt them (compare_half), or none
      if [ $measured = 0 ] && grep -q '^measure-wanted ' "$t/status" && [ -e "$tmp/compare.assign" ]; then
        here=$(awk -v h="$host" '$1 == h {$1 = ""; sub(/^ /, ""); print}' "$tmp/compare.assign")
        "$ra/run.sh" "$handle" teq -t 60 "echo ${here:-none} > out/compare/measure" > "$t/measure" 2>&1 && measured=1
      fi
    fi
    left=$((deadline - $(now)))
    [ $left -gt 0 ] && sleep $((left < cpoll ? left : cpoll))
  done
  mkdir -p "$logs"
  "$ra/get.sh" "$handle" teq out/compare/logs "$logs" > "$t/get" 2>&1 || result compare "$host" 0 1 "collect: the comparison's logs did not come back: $(tail -1 "$t/get")" "$file"
  # a job without its done line (out of time, or gone) is ended before the machine is released
  local stopped=
  [ "$(tail -1 "$t/status")" = done ] || stopped=$(end_job "$handle" "$t")
  release "$handle" || result compare "$host" 0 1 "release: $handle not released: $(tail -1 "$tmp/release.$(mark "$handle")")" "$file"
  cp "$t/status" "$logs/status"
  while read -r name code secs last; do
    case $name in
      done | head-wanted | measure-wanted) ;;
      master | reference | head | quiet) result compare "$host" "$secs" "$code" "$name: $last" "$file" ;;
      *) result "$name" "$host" "$secs" "$code" "$last" "$file" ;;
    esac
  done < "$t/status"
  if [ -n "$gone" ]; then
    result compare "$host" $(($(now) - s)) 1 "the job on $host ended without its done line: its process is gone (pid ${gone#gone }); its last status line, unchanged for $(($(now) - moved)) s: $(tail -1 "$t/status" | cut -c1-160); $stopped" "$file"
  elif [ "$(tail -1 "$t/status")" != done ]; then
    result compare "$host" $(($(now) - s)) 1 "the job did not end within GATE_COMPARE_SECONDS; $stopped" "$file"
  fi
}
# The head's kept build: a build of the head's sources kept on this machine under GATE_KEPT_DIR (default the landing's
# out/kept), in <source hash>-<toolchain key>/ (this machine's toolchain key, the pool's being the same), taken as the
# builder's where tests/support/build-manifest.sh's kept_proof proves it a build of the head's sources: its manifest's
# source the head's, its binary running here as a plain build of the revision its manifest names, that revision's
# compiler inputs in the landing's repository the head's. Then no machine builds the head: every shard has it with its
# first sync, the comparison's and the projects' machines from $tmp as before, and the shards are dealt with no wait for
# it. Otherwise the builder builds it as before, and its build is kept there for the next gate of the same sources (a
# gate run again, a stack without compiler source), where its toolchain is this machine's.
kept_dir=${GATE_KEPT_DIR:-$wt/out/kept}
kept_revision=
kept_key=
if [ $remote_selected = 1 ]; then
  kept_key=$head_source-$(toolchain_key "$wt")
  if [ ! -d "$kept_dir/$kept_key" ]; then
    echo "gate: no kept build of the head's sources (none kept as $kept_key): the builder builds it"
  elif ! kept_why=$(kept_proof "$kept_dir/$kept_key" "$head_source" "$wt"); then
    echo "gate: the kept build $kept_key refused: $kept_why; the builder builds the head"
  else
    kept_revision=$kept_why
    mkdir -p "$tmp/teq-head" && git -C "$tmp/teq-head" init -q && cp "$kept_dir/$kept_key/teq" "$kept_dir/$kept_key/manifest" "$tmp/teq-head/" &&
      chmod +x "$tmp/teq-head/teq" && sha256 "$tmp/teq-head/teq" > "$tmp/head.digest" && echo kept > "$tmp/head.from" &&
      echo "$kept_revision" > "$tmp/head.revision" && touch "$tmp/head.ready" ||
      { echo "gate: the kept build $kept_key could not be taken into $tmp/teq-head: the builder builds the head"; kept_revision=; rm -f "$tmp/head.ready"; }
    [ -z "$kept_revision" ] ||
      echo "gate: the head's binary: kept, built from $kept_revision$([ "$(git -C "$wt" rev-parse "$kept_revision^{commit}")" = "$full" ] || echo " of the same sources") ($kept_key)"
  fi
fi
compare_started=$(now)
if [ $compare_selected = 1 ]; then
  { compare_half; rc=$?; echo "$rc" > "$out/compare.exit"; exit "$rc"; } &
  compare_pid=$!
fi

# The projects' half, in the background beside the shards. A project's lines are a chain, its verbs one after another
# (export, compile, test, run), each bounded at 3600 s and without the want-of rule (a test run's summary counts its
# skipped cases), over the head's binary the shards hand it as they hand the comparison's. The chains are dealt to the
# free machines holding their checkouts (deal_projects): the fewest that hold every project wanted, and more of them
# while the projects would end after the shards by the recorded times; each machine dealt chains is claimed, the tree
# synced there and its chains run as one list by tests/gate-shard.sh, polled, its logs collected (and with --record
# the records its verbs stepped) and released, on its own (project_machine). A project no free machine holds is asked
# for again at each poll, until GATE_CLAIM_WAIT seconds (default 1200), then each of its lines fails as not run,
# saying whether no machine of the pool holds it or those that hold it were busy. Each machine's results go to a file
# of their own.
# project_entries <project>: the runner's lines of its chain, `<line> <command>`: its directory of logs and caches
# outside the repository and fresh at its export; with --record the records its verbs stepped copied for the gate.
project_entries() {
  local p=$1 P name verb entry
  P=$(echo "$p" | tr a-z A-Z)
  for name in $(project_lines_of "$p"); do
    verb=${name#$p-}
    entry="d=\$(dirname \"\$PWD\")/gate-projects/$p; c=\${GATE_${P}_CHECKOUT:-}; [ -n \"\$c\" ] || { echo \"FAIL $p: needs GATE_${P}_CHECKOUT, the checkout at bench/$p/pin.json's commit, on \$(hostname)\"; exit 1; }"
    [ $verb != export ] || entry="$entry; rm -rf \"\$d\""
    entry="$entry; mkdir -p \"\$d\" out/gate/$p && $(project_preflight $p $verb)env -u TEQ_PLUGIN_VERSION $(project_env $p)timeout 3600 \"\$TEQ\" interp $(project_script $p) $verb \"\$c\" \"\$d\" --teq \"\$TEQ\"$(project_record $verb); code=\$?; find \"\$d\" -maxdepth 2 -name '*.log' -exec cp {} out/gate/$p/ \;"
    [ -z "$(project_record $verb)" ] || entry="$entry; mkdir -p out/gate/$p/records && for f in errors.txt deviations.json run.json; do [ ! -e bench/$p/\$f ] || cp bench/$p/\$f out/gate/$p/records/; done"
    echo "$name $entry; exit \$code"
  done
}
# deal_projects <pool> <project>:<line>,... ...: the chains dealt over the free machines holding them, a line each
# "assign <machine> <projects>", then "absent <project>" for a project no machine of the pool holds and "busy
# <project> <machine>(<state>)..." for one whose holders are not free, and "# <the decision>". A chain's time is its
# lines' recorded times (300 s for a line without a row). The machines: the fewest free ones that hold every project
# held by a free one (the one holding the most of those left first, in the pool's order), then, while the projects'
# end by the times is later than the shards' (the suites to run dealt longest first over the free machines the
# projects and the comparison leave them), the free holder whose addition ends them soonest; each chain dealt
# longest first to the least loaded machine that holds it.
deal_projects() {
  python3 - tests/gate-times.txt "$tmp/want" "$1" "$2" "${GATE_LILA_MACHINE:-}" "$3" <<'PY'
import sys
times = {}
for l in open(sys.argv[1]):
    if l.strip() and not l.startswith("#"):
        name, secs = l.split()
        times[name] = int(secs)
want = [l.split()[0] for l in open(sys.argv[2]) if l.strip()]
pool = [l.split() for l in sys.argv[3].splitlines() if len(l.split()) >= 2]
chains = {}
for spec in sys.argv[4].split():
    p, _, lines = spec.partition(":")
    chains[p] = sum(times.get(n, 300) for n in lines.split(",") if n)
named, others = sys.argv[5], int(sys.argv[6])
order = [w[0] for w in pool]
state = {w[0]: w[1] for w in pool}
holds = {}
for w in pool:
    has = set()
    for x in w[2:]:
        if x.startswith("holds="):
            has |= set(x[6:].split(","))
    holds[w[0]] = (set(chains) if w[0] == named else set()) if named else has
free = [h for h in order if state[h] == "free" and holds[h] & set(chains)]
assignable = [p for p in chains if any(p in holds[h] for h in free)]
def lpt(items, k):
    loads = [0] * max(k, 1)
    for t in sorted(items, reverse=True):
        loads[loads.index(min(loads))] += t
    return max(loads, default=0)
def assign(hosts):
    load, dealt = {h: 0 for h in hosts}, {h: [] for h in hosts}
    for p in sorted(assignable, key=lambda p: (-chains[p], list(chains).index(p))):
        h = min((h for h in hosts if p in holds[h]), key=lambda h: (load[h], hosts.index(h)))
        load[h] += chains[p]
        dealt[h].append(p)
    return dealt, max(load.values(), default=0)
chosen, left = [], set(assignable)
while left:
    h = max((h for h in free if h not in chosen), key=lambda h: (len(holds[h] & left), -order.index(h)))
    chosen.append(h)
    left -= holds[h]
free_count = sum(1 for h in order if state[h] == "free")
def shards():
    return lpt([times.get(n, 120) for n in want], free_count - len(chosen) - others) if want else 0
dealt, end = assign(chosen) if chosen else ({}, 0)
while chosen and want and end > shards():
    better = None
    for h in free:
        if h not in chosen:
            d2, e2 = assign(chosen + [h])
            if e2 < end and (better is None or e2 < better[2]):
                better = (h, d2, e2)
    if better is None:
        break
    chosen.append(better[0])
    dealt, end = better[1], better[2]
for h in chosen:
    print("assign", h, " ".join(p for p in chains if p in dealt[h]))
for p in chains:
    if p not in assignable:
        holders = [h for h in order if p in holds[h]]
        print("absent" if not holders else "busy", p, " ".join(f"{h}({state[h]})" for h in holders))
if chosen:
    print(f"# projects: {'; '.join(h + ' ' + ' '.join(p for p in chains if p in dealt[h]) for h in chosen)}: by the recorded times "
          f"{end} s, beside the shards' {shards()} s")
PY
}
# project_machine <machine> <handle> <projects>: the machine's chains run, polled and collected, the machine released.
# project_on <host> <handle> <projects>: the projects' machine's host read (its look; a look that does not run leaves it
# unread, so that it counts as on every comparison host), its chains run (project_machine), and its busy mark removed
# at their end.
project_on() {
  "$ra/run.sh" "$2" teq -t 30 'echo "kind ${GATE_KIND:-}"; echo "host ${GATE_HOST:-}"' > "$tmp/look.$1" 2> /dev/null &&
    where_of "$tmp/look.$1" "$tmp/where.$1"
  project_machine "$@"
  rm -f "$tmp/busy.$1"
}
project_machine() {
  local host=$1 handle=$2 ps=$3 file=$out/projects-$1.results p list= i seen=0 answered=0 deadline left envs runner name code secs last
  for p in $ps; do list="$list$(project_entries "$p")"$'\n'; done
  i=$(now)
  "$ra/sync.sh" "$handle" "$wt" > "$tmp/projects.$host.sync" 2>&1 || {
    while read -r name _; do [ -z "$name" ] || result "$name" "$host" 0 1 "not run: the tree did not reach $host: $(tail -1 "$tmp/projects.$host.sync")" "$file"; done <<< "$list"
    release "$handle"; return; }
  result projects "$host" $(($(now) - i)) 0 "sync: the head mirrored" "$file"
  # the head's origin is decided once the shards' first claim is over: theirs, or built here
  for i in $(seq 1 120); do [ -e "$tmp/shards.asked" ] && break; sleep 5; done
  envs="GATE_REVISION=$head GATE_SOURCE=$head_source GATE_SUITE_SECONDS=3700"
  if [ -n "$kept_revision" ] || { [ -e "$tmp/shards.claimed" ] && [ ! -e "$tmp/shards.none" ]; }; then
    envs="$envs GATE_HEAD_DIR=../teq-head GATE_HEAD_REVISION=${kept_revision:-$head}"
  else
    answered=1
  fi
  runner=$(base64 < tests/gate-shard.sh | tr -d '\n')
  "$ra/run.sh" "$handle" teq -t 60 "rm -rf out/gate ../teq-head && mkdir -p out/gate && echo $runner | base64 -d > out/gate/shard.sh && echo $(printf '%s' "$list" | base64 | tr -d '\n') | base64 -d > out/gate/suites && { $envs nohup bash out/gate/shard.sh out/gate/suites > out/gate/shard.out 2>&1 < /dev/null & }" > "$tmp/projects.$host.launch" 2>&1 ||
    { result projects "$host" 0 1 "the job did not start: $(tail -1 "$tmp/projects.$host.launch")" "$file"; release "$handle"; return; }
  echo "$(clock) $host: $(printf '%s' "$list" | awk '{printf "%s%s", sep, $1; sep = " "}')"
  # Polled every GATE_POLL_SECONDS until GATE_MACHINE_SECONDS (default 2700) have passed since the job started.
  deadline=$(($(now) + ${GATE_MACHINE_SECONDS:-2700}))
  touch "$tmp/projects.$host.status"
  for i in $(seq 1 100000); do
    left=$((deadline - $(now)))
    [ $left -gt 0 ] || break
    if timeout $left "$ra/run.sh" "$handle" teq -t $((left < 60 ? left : 60)) 'cat out/gate/status 2> /dev/null' > "$tmp/projects.$host.status.new" 2> /dev/null; then
      tail -n +$((seen + 1)) "$tmp/projects.$host.status.new" | while read -r name code secs last; do
        [ "$name" = done ] || printf '%s %-8s %-18s [%s] %5ss  %s\n' "$(clock)" "$host" "$name" "$code" "$secs" "$(echo "$last" | cut -c1-100)"
      done
      seen=$(wc -l < "$tmp/projects.$host.status.new")
      mv "$tmp/projects.$host.status.new" "$tmp/projects.$host.status"
      [ "$(tail -1 "$tmp/projects.$host.status")" = done ] && break
    fi
    # the head's binary, once the builder's build ends (the job writes no status before it has one)
    if [ $answered = 0 ]; then
      if [ -e "$tmp/head.ready" ]; then
        ship "$handle" "$tmp/projects.$host.head" && answered=1
      elif [ -e "$tmp/head.failed" ]; then
        "$ra/run.sh" "$handle" teq -t 60 "mkdir -p ../teq-head && echo the builder did not build the head > ../teq-head/build-here" > "$tmp/projects.$host.head" 2>&1 && answered=1
      fi
    fi
    left=$((deadline - $(now)))
    [ $left -gt 0 ] && sleep $((left < poll ? left : poll))
  done
  mkdir -p "$out/projects-$host"
  "$ra/get.sh" "$handle" teq out/gate "$out/projects-$host" > "$tmp/projects.$host.get" 2>&1 || result projects "$host" 0 1 "collect: the logs did not come back: $(tail -1 "$tmp/projects.$host.get")" "$file"
  release "$handle" || result projects "$host" 0 1 "release: $handle not released: $(tail -1 "$tmp/release.$(mark "$handle")")" "$file"
  while read -r name code secs last; do
    [ "$name" = done ] || result "$name" "$host" "$secs" "$code" "$last" "$file"
  done < "$tmp/projects.$host.status"
  while read -r name _; do
    [ -z "$name" ] || grep -q "^$name " "$tmp/projects.$host.status" || result "$name" "$host" 0 1 "not finished" "$file"
  done <<< "$list"
}
projects_half() {
  local s i left deadline pool= answer deal kind host ps p q np pending=$projects spec handle name why lines pids=()
  local others=0
  for name in $compare; do selected $name && others=$((others + 1)); done
  s=$(now)
  deadline=$((s + ${GATE_CLAIM_WAIT:-1200}))
  : > "$tmp/projects.reserved"
  for i in $(seq 1 100000); do
    left=$((deadline - $(now)))
    answer=$(timeout $((left > 30 ? left : 30)) "$ra/pool.sh" 2>&1) && pool=$answer
    spec=
    for p in $pending; do spec="$spec $p:$(project_lines_of "$p" | paste -sd, -)"; done
    deal=$(deal_projects "$pool" "$spec" "$others")
    echo "$deal" | awk '$1 == "assign" {print $2}' >> "$tmp/projects.reserved"
    while read -r kind host ps; do
      [ "$kind" = assign ] || continue
      touch "$tmp/projects.claiming"
      [ ! -e "$tmp/stop" ] || { rm -f "$tmp/projects.claiming"; break 2; }
      handle=$("$ra/claim.sh" "gate-$head" "$host" 2> "$tmp/claim-err.projects.$host") && echo "$handle $(($(now) - s))" > "$tmp/pclaim.$host"
      rm -f "$tmp/projects.claiming"
      # a machine taken meanwhile: its projects are dealt again at the next ask
      [ -n "$handle" ] || continue
      result projects "$host" $(($(now) - s)) 0 "claim: waited $(($(now) - s))s for $host, holding $ps: $handle" "$out/projects-$host.results"
      # busy from its claim on, its host read before its chains: until then it counts as on every comparison host
      touch "$tmp/busy.$host"
      project_on "$host" "$handle" "$ps" &
      pids+=($!)
      np=
      for q in $pending; do [[ " $ps " == *" $q "* ]] || np="$np $q"; done
      pending=$np
      handle=
    done <<< "$deal"
    echo "$deal" | sed -n "s/^# /$(clock) /p"
    echo "$pending" > "$tmp/projects.pending"
    touch "$tmp/projects.asked"
    [ -n "${pending// /}" ] || break
    left=$((deadline - $(now)))
    [ $left -gt 0 ] || break
    sleep $((left < poll ? left : poll))
  done
  pool=$(echo "$pool" | awk '{printf "%s%s", sep, $0; sep = "; "}' | tr -s ' ')
  for p in $pending; do
    why=$(echo "$deal" | awk -v p="$p" '$2 == p && ($1 == "absent" || $1 == "busy")')
    case $why in
      busy*) why="the machines holding it were busy ($(echo "$why" | cut -d' ' -f3-))" ;;
      *) why="no machine of the pool holds it (a pool line's holds=, or GATE_LILA_MACHINE)" ;;
    esac
    for name in $(project_lines_of "$p"); do
      result "$name" - $(($(now) - s)) 1 "not run: no free machine holds $p: $why, after $(($(now) - s))s; the pool at the last ask: $pool" "$out/projects-none.results"
    done
  done
  touch "$tmp/projects.settled"
  for p in "${pids[@]}"; do wait "$p"; done
  cat "$out"/projects-*.results > "$out/projects.results" 2> /dev/null
  now > "$out/projects.ended"
}
projects_started=$(now)
if [ -n "$projects" ]; then
  { projects_half; rc=$?; echo "$rc" > "$out/projects.exit"; exit "$rc"; } &
  projects_pid=$!
fi

# The machines' half.
# collect <i>: shard i's logs into $out, its machine released, its lines into the results.
collect() {
  local i=$1 f b name code secs last
  if "$ra/get.sh" "${handles[$i]}" teq out/gate "$tmp/fetch.$i" > "$tmp/get.$i" 2>&1; then
    for f in "$tmp/fetch.$i"/*; do
      b=$(basename "$f")
      case $b in
        shard.sh | suites) ;;
        build.log | ref.build.log | cargo-test.build.log | shard.out | status | build.manifest) cp "$f" "$out/${b%%.*}-${hosts[$i]}.${b#*.}" ;;
        *) cp -R "$f" "$out/$b" ;;
      esac
    done
    cp "$tmp/fetch.$i/status" "$tmp/status.$i" 2> /dev/null
  else
    # the status polled so far is still shown, but without the logs nothing of this shard counts as passed
    result collect "${hosts[$i]}" 0 1 "the logs did not come back: $(tail -1 "$tmp/get.$i")"
  fi
  release "${handles[$i]}" || result release "${hosts[$i]}" 0 1 "${handles[$i]} not released: $(tail -1 "$tmp/release.$(mark "${handles[$i]}")")"
  touch "$tmp/status.$i"
  while read -r name code secs last; do
    [ "$name" = done ] || result "$name" "${hosts[$i]}" "$secs" "$code" "$last"
  done < "$tmp/status.$i"
  while read -r name _; do
    awk -v n="$name" '$1 == n {f = 1} END {exit !f}' "$tmp/status.$i" || result "$name" "${hosts[$i]}" 0 1 "not finished"
  done < "$tmp/list.$i"
  result shard "${hosts[$i]}" "$(awk '$1 != "done" {s += $3} END {print s + 0}' "$tmp/status.$i")" 0 \
    "the build, then $(awk '{printf "%s%s", sep, $1; sep = " "}' "$tmp/list.$i"); ended $(($(now) - machines_started))s into the machines' half"
}
# take_head <i>: the builder's binary and manifest into $tmp/teq-head, once, its digest the manifest's: then
# $tmp/head.ready for the other machines, else $tmp/head.failed.
take_head() {
  local i=$1 digest
  rm -rf "$tmp/teq-head" && mkdir -p "$tmp/teq-head" && git -C "$tmp/teq-head" init -q &&
    "$ra/get.sh" "${handles[$i]}" teq target/release/teq "$tmp/teq-head/teq" > "$tmp/head.get" 2>&1 &&
    "$ra/get.sh" "${handles[$i]}" teq out/gate/build.manifest "$tmp/teq-head/manifest" >> "$tmp/head.get" 2>&1 &&
    digest=$(sed -n 's/^sha256 //p' "$tmp/teq-head/manifest") && [ -n "$digest" ] &&
    [ "$(sha256 "$tmp/teq-head/teq")" = "$digest" ] || { echo "the builder's binary is not its manifest's" >> "$tmp/head.get"; touch "$tmp/head.failed"; return 1; }
  chmod +x "$tmp/teq-head/teq"
  echo "$digest" > "$tmp/head.digest"
  echo "${hosts[$i]}" > "$tmp/head.from"
  echo "$head" > "$tmp/head.revision"
  touch "$tmp/head.ready"
  keep_head
}
# keep_head: the builder's build of the head kept under GATE_KEPT_DIR, <source>-<toolchain key>/, where none is and its
# manifest's toolchain lines are this machine's (toolchain_lines); the four newest kept, the older removed.
keep_head() {
  local d=$kept_dir/$kept_key n=0 k
  [ -n "$kept_key" ] && [ ! -e "$d" ] || return 0
  if [ "$(grep -E '^(rustc|cargo|target|config) ' "$tmp/teq-head/manifest")" != "$(toolchain_lines "$wt")" ]; then
    echo "gate: the head's build not kept: its toolchain is not this machine's"
    return 0
  fi
  mkdir -p "$kept_dir" && rm -rf "$d.new" && mkdir "$d.new" && cp "$tmp/teq-head/teq" "$tmp/teq-head/manifest" "$d.new/" && mv "$d.new" "$d" &&
    echo "gate: the head's build kept as $kept_key" || { echo "gate: the head's build could not be kept in $kept_dir"; return 0; }
  for k in $(ls -t "$kept_dir"); do
    n=$((n + 1))
    [ $n -le 4 ] || rm -rf "${kept_dir:?}/$k"
  done
}
machines_started=$(now)
synced=
hosts=()
handles=()
if [ ${#want[@]} -gt 0 ]; then
  # The comparison machines are claimed first: the shards ask once the comparison's first ask is over, and leave it
  # the first free machine of every ask until it holds one; neither takes the machine holding the projects'
  # checkouts while a project line is to run there.
  if [ $compare_selected = 1 ]; then
    for i in $(seq 1 200); do [ -e "$tmp/compare.asked" ] && break; kill -0 "$compare_pid" 2> /dev/null || break; sleep 2; done
  fi
  # and once the projects' half has dealt its chains, so that the machines it reserved are left to it
  if [ -n "$projects" ]; then
    for i in $(seq 1 200); do [ -e "$tmp/projects.asked" ] && break; kill -0 "$projects_pid" 2> /dev/null || break; sleep 2; done
  fi
  # The machines the pool shows free are claimed at once, as many as there are suites or GATE_MACHINES; with none
  # free, the pool is asked again every 30 s until GATE_CLAIM_SECONDS (default 1200) have passed since the first
  # ask. A claim's wait runs from the first ask to its handle. A claim once started runs to its end (claim.sh
  # bounds itself), since one stopped halfway could leave a machine held under a handle the gate never learns.
  pool=
  deadline=$((machines_started + ${GATE_CLAIM_SECONDS:-1200}))
  for i in $(seq 1 100000); do
    left=$((deadline - $(now)))
    answer=$(timeout $((left > 30 ? left : 30)) "$ra/pool.sh" 2>&1) && pool=$answer
    claimers=()
    free=$(free_hosts "$pool")
    # until the comparison holds its machine, the first free one is left to it
    if [ $compare_selected = 1 ] && ! ls "$tmp"/cclaim.* > /dev/null 2>&1 && kill -0 "$compare_pid" 2> /dev/null; then
      free=$(echo "$free" | tail -n +2)
    fi
    for h in $(echo "$free" | head -n "${GATE_MACHINES:-${#want[@]}}"); do
      (handle=$("$ra/claim.sh" "gate-$head" "$h" 2> "$tmp/claim-err.$h") && echo "$handle $(($(now) - machines_started))" > "$tmp/claim.$h") &
      claimers+=($!)
    done
    [ ${#claimers[@]} = 0 ] || wait "${claimers[@]}"
    claimers=()
    ls "$tmp"/claim.* > /dev/null 2>&1 && touch "$tmp/shards.claimed"
    touch "$tmp/shards.asked"
    [ -e "$tmp/shards.claimed" ] && break
    left=$((deadline - $(now)))
    [ $left -gt 0 ] || break
    sleep $((left < poll ? left : poll))
  done
  for f in "$tmp"/claim.*; do
    [ -e "$f" ] || continue
    read -r handle waited < "$f"
    hosts+=("${handle%%/*}")
    handles+=("$handle")
    result claim "${handle%%/*}" "$waited" 0 "waited ${waited}s for the machine: $handle"
  done
  busy=$(echo "$pool" | awk '$2 != "free" {printf "%s%s", sep, $0; sep = "; "}' | tr -s ' ')
  result pool - 0 0 "${#handles[@]} machines claimed${busy:+; not free at the last ask: $busy}"
  echo "$(clock) machines: ${hosts[*]:-none}${busy:+ (not free: $busy)}"
fi
n=${#handles[@]}
if [ ${#want[@]} -gt 0 ] && [ $n = 0 ]; then
  for entry in "${want[@]}"; do result "${entry%% *}" - 0 1 "not run: no machine was free"; done
fi
good=()
if [ $n -gt 0 ]; then
  # The tree to every machine at once, and a look at what the suites need there (a skip would read as a pass): a
  # machine whose sync fails or that lacks one of them is released and left out.
  ready='. tests/support/jars.sh; missing=; for name in $(sed -n "s/^ *\([A-Za-z0-9._-]*\)) echo \"\$M2\/.*/\1/p" tests/support/jars.sh); do [ -e "$(jar_of $name)" ] || missing="$missing $name"; done
    [ -z "$missing" ] || { echo "not in the coursier cache:$missing"; exit 1; }
    [ -d "$SCALA3/tests" ] || { echo "no scala3 checkout at $SCALA3"; exit 1; }
    for c in cargo java javap node scala-cli python3; do command -v $c > /dev/null || { echo "no $c"; exit 1; }; done
    echo "cpus ${GATE_CPUS:-$(nproc)}"
    '"$machine_start"'
    echo "kind ${GATE_KIND:-}"
    echo "host ${GATE_HOST:-}"
    m=$(python3 tests/mill-export/held.py --line 2> /dev/null); echo "mill ${m:-unread}"'
  pids=()
  # with the head kept, its binary goes with each machine's first sync (ship), so that no shard waits for it
  for i in "${!handles[@]}"; do
    ("$ra/sync.sh" "${handles[$i]}" "$wt" > "$tmp/sync.$i" 2>&1 && "$ra/run.sh" "${handles[$i]}" teq -t 60 "$ready" >> "$tmp/sync.$i" 2>&1
      echo $? > "$tmp/sync-exit.$i"
      [ -z "$kept_revision" ] || { ship "${handles[$i]}" "$tmp/ship.$i"; echo $? > "$tmp/kept-ship.$i"; }) &
    pids+=($!)
  done
  wait "${pids[@]}"
  for i in "${!handles[@]}"; do
    if [ "$(cat "$tmp/sync-exit.$i")" = 0 ]; then
      good+=("$i")
    else
      result sync "${hosts[$i]}" 0 1 "$(tail -1 "$tmp/sync.$i")"
      release "${handles[$i]}" || result release "${hosts[$i]}" 0 1 "${handles[$i]} not released: $(tail -1 "$tmp/release.$(mark "${handles[$i]}")")"
    fi
  done
  echo "$(clock) synced to ${#good[@]} of $n machines"
  # the machines' start, said again beside the gate's length: a slow sync is read at once
  synced="$(($(now) - machines_started))s from the machines' first claim to \"synced to ${#good[@]} of $n machines\""
  n=${#good[@]}
  # A machine whose look names a kind (GATE_KIND in its own login environment: machines of another host, whose rows
  # are `<line>@<kind>`) is never the builder while a machine of no named kind took the tree: those come first.
  named=() plain=()
  for i in "${good[@]}"; do
    if [ -n "$(sed -n 's/^kind \([A-Za-z0-9_-][A-Za-z0-9_-]*\)$/\1/p' "$tmp/sync.$i" | tail -1)" ]; then named+=("$i"); else plain+=("$i"); fi
  done
  good=("${plain[@]}" "${named[@]}")
  # each shard's machine's CPUs, as its look said them (8 where it said none), and its kind's word (none where it
  # named none), in the shards' order; and each host's kind for --record: its word, else its CPUs
  : > "$tmp/cpus"
  : > "$tmp/kinds"
  for i in "${good[@]}"; do
    c=$(sed -n 's/^cpus \([0-9][0-9]*\)$/\1/p' "$tmp/sync.$i" | tail -1)
    k=$(sed -n 's/^kind \([A-Za-z0-9_-][A-Za-z0-9_-]*\)$/\1/p' "$tmp/sync.$i" | tail -1)
    echo "${c:-8}" >> "$tmp/cpus"
    echo "${k:--}" >> "$tmp/kinds"
    echo "${hosts[$i]} ${k:-${c:-8}}" >> "$tmp/host-cpus"
    # its start's CPU pressure, some avg60, for --record's floor (nothing where unread)
    echo "${hosts[$i]} $(sed -n 's/^pressure [^ ]* .*avg60=\([0-9.]*\).*/\1/p' "$tmp/sync.$i" | tail -1)" >> "$tmp/host-pressure"
    # the machine at its start, a line of the gate's log
    echo "$(clock) ${hosts[$i]} (${k:+$k, }${c:-8} CPUs): $(start_line "$tmp/sync.$i")"
  done
  if [ $n = 0 ]; then
    for entry in "${want[@]}"; do result "${entry%% *}" - 0 1 "not run: no machine took the tree"; done
  fi
fi
[ $n -gt 0 ] || touch "$tmp/shards.none" "$tmp/shards.asked"
if [ $n -gt 0 ]; then
  # The suites dealt out by their recorded times, longest first, each to the shard where it would end soonest, at its
  # seconds on that shard's kind of machine (tests/gate-times.txt: a row `<line>` its seconds on eight CPUs, `<line>@<n>`
  # on n, the row of eight where a kind has none); the shards past the first, whose machine builds the head (the
  # builder), start from the file's head-wait, the seconds they wait for its binary beyond its own build, so that the
  # shards end together.
  # A shard whose machine names a kind is charged that kind's row, `<line>@<kind>`, else the row of eight over the
  # kind's `speed@<kind>` (its speed in percent of an eight-CPU machine's), never 120; it starts from
  # `head-wait@<kind>`, else head-wait. A line stays off a machine whose kind's row for it is -1 (its row to be
  # measured there first); the gate says so, a line a machine, and a line no shard can take is dealt to none
  # (`- <line>`), which fails it.
  # A named kind's machines are another host's, which the comparison does not share: it measures once the pool's
  # shards have ended (compare_half), the named kinds' going on. So their shards start that many seconds before the
  # pool's: the comparison's lines by their rows dealt over every machine it holds (none without a comparison), and
  # may end as late as the comparison does; the gate says so.
  allow=0
  # off the gate host, the comparison measures beside the shards and no shard is charged for it
  if [ $compare_selected = 1 ] && ls "$tmp"/cclaim.* > /dev/null 2>&1 && ! off_host; then
    allow=$(python3 - "$tmp/times" "$(ls "$tmp"/cclaim.* | wc -l)" $(for name in $compare; do selected $name && echo $name; done) <<'PY'
import sys
times = {l.split()[0]: int(l.split()[1]) for l in open(sys.argv[1]) if l.strip() and not l.startswith("#")}
load = [0] * int(sys.argv[2])
for name in sorted(sys.argv[3:], key=lambda n: -times.get(n, 120)):
    load[load.index(min(load))] += times.get(name, 120)
print(max(load, default=0))
PY
)
    allow=${allow:-0}
  fi
  python3 - "$tmp/want" "$tmp/times" "$n" "$tmp/cpus" "$tmp/kinds" "$allow" "${kept_revision:+kept}" > "$tmp/deal" 2> "$tmp/deal.off" <<'PY'
import sys
want = [l.rstrip("\n") for l in open(sys.argv[1]) if l.strip()]
times = {}
for l in open(sys.argv[2]):
    if l.strip() and not l.startswith("#"):
        name, secs = l.split()
        times[name] = int(secs)
n = int(sys.argv[3])
cpus = [int(l) for l in open(sys.argv[4]) if l.strip()]
cpus += [8] * (n - len(cpus))
kinds = [l.strip() for l in open(sys.argv[5])]
kinds = [k if k != "-" else "" for k in kinds] + [""] * (n - len(kinds))
def secs(name, s):
    k = kinds[s]
    if k:
        if f"{name}@{k}" in times:
            return times[f"{name}@{k}"]
        return round(times.get(name, 120) * 100 / max(times.get(f"speed@{k}", 100), 1))
    return times.get(f"{name}@{cpus[s]}", times.get(name, 120)) if cpus[s] != 8 else times.get(name, 120)
def off(name, s):
    base = name.split(".")[0] if "/" in name else name
    if kinds[s] and -1 in (times.get(f"{name}@{kinds[s]}"), times.get(f"{base}@{kinds[s]}")):
        return f"marked -1 for the kind {kinds[s]}, its row there to be measured first"
    return None
allow = int(sys.argv[6])
kept = len(sys.argv) > 7 and sys.argv[7] == "kept"
def start(s):
    if kept:
        return -allow if kinds[s] else 0
    if s == 0:
        return 0
    return times.get(f"head-wait@{kinds[s]}", times.get("head-wait", 0)) - allow if kinds[s] else times.get("head-wait", 0)
load = [start(s) for s in range(n)]
for entry in sorted(want, key=lambda e: -times.get(e.split()[0], 120)):
    name = entry.split()[0]
    can = [s for s in range(n) if not off(name, s)]
    for s in range(n):
        if off(name, s):
            print(s, name, off(name, s), sep="\t", file=sys.stderr)
    if not can:
        print("-", entry)
        continue
    shard = min(can, key=lambda s: load[s] + secs(name, s))
    load[shard] += secs(name, shard)
    print(shard, entry)
PY
  if [ "$allow" -gt 0 ] && grep -q -v '^-$' "$tmp/kinds"; then
    echo "gate: the named kinds' shards charged from ${allow}s before the pool's: the comparison's lines by their rows, measured once the pool's shards have ended"
  fi
  # what each machine was kept from, one line a machine, and a line no machine of the pool can run failed with why
  hostkind() { echo "${hosts[${good[$1]}]} ($(sed -n "$(($1 + 1))p" "$tmp/kinds" | sed 's/^-$/no named kind/'))"; }
  for s in $(cut -f1 "$tmp/deal.off" | sort -un); do
    echo "gate: $(hostkind "$s"): kept off $(awk -F'\t' -v s="$s" '$1 == s {printf "%s%s: %s", sep, $2, $3; sep = "; "}' "$tmp/deal.off")"
  done
  while read -r dash entry; do
    [ "$dash" = - ] || continue
    name=${entry%% *}
    why=$(sep=; while IFS=$'\t' read -r s line reason; do if [ "$line" = "$name" ]; then printf '%s%s: %s' "$sep" "$(hostkind "$s")" "$reason"; sep="; "; fi; done < "$tmp/deal.off")
    result "$name" - 0 1 "not run: no machine of the pool can run it; $why"
  done < "$tmp/deal"
  ref=
  ref_shard=
  if [ -n "$mfull" ] && [ "$mfull" != "$full" ] && [ -z "$manifest" ] && grep -q '^[0-9][0-9]* split-determinism ' "$tmp/deal"; then
    # master's sources for REF: this gate's own clone at master's revision, mirrored as a project of its own
    refdir=$tmp/teq-master
    git clone -q --shared --no-checkout "$(git -C "$wt" rev-parse --path-format=absolute --git-common-dir)" "$refdir"
    ref_shard=$(awk '$2 == "split-determinism" {print $1}' "$tmp/deal")
    i=${good[$ref_shard]}
    if git -C "$refdir" checkout -q -f --detach "$mfull" && "$ra/sync.sh" "${handles[$i]}" "$refdir" > "$tmp/sync-ref" 2>&1; then
      ref=../teq-master
    else
      grep -v ' split-determinism ' "$tmp/deal" > "$tmp/deal.kept"
      mv "$tmp/deal.kept" "$tmp/deal"
      result split-determinism "${hosts[$i]}" 0 1 "not run: master's sources for REF did not reach the machine: $(tail -1 "$tmp/sync-ref")"
    fi
  fi
  # The first shard's machine builds the head (the builder); the others wait for its binary. With the head kept, none
  # builds: each takes the kept build, shipped to it as soon as its shard starts.
  builder=${good[0]}
  [ -z "$kept_revision" ] || builder=
  runner=$(base64 < tests/gate-shard.sh | tr -d '\n')
  for s in $(seq 0 $((n - 1))); do
    i=${good[$s]}
    awk -v s=$s '$1 == s {$1 = ""; sub(/^ /, ""); print}' "$tmp/deal" > "$tmp/list.$i"
    list=$(base64 < "$tmp/list.$i" | tr -d '\n')
    envs="GATE_SKIPS=$(printf %q "$skips") GATE_ALLOWED=$(printf %q "$allowed") GATE_REVISION=$head GATE_SOURCE=$head_source"
    keep=
    if [ "$i" = "$builder" ]; then
      envs="$envs GATE_BUILD=1"
    elif [ -n "$kept_revision" ] && [ "$(cat "$tmp/kept-ship.$i" 2> /dev/null)" != 0 ]; then
      # the kept build did not reach it at its sync: it builds the head itself, and says so
      envs="$envs GATE_BUILD=1"
      echo "gate: the kept head did not reach ${hosts[$i]} at its sync ($(tail -1 "$tmp/ship.$i" 2> /dev/null)): it builds the head"
    else
      envs="$envs GATE_HEAD_DIR=../teq-head GATE_HEAD_REVISION=${kept_revision:-$head}"
      [ -z "$kept_revision" ] || keep=1
    fi
    # the settings of the suites and their bound, as the gate was given them
    [ -z "$JOBS" ] || envs="$envs JOBS=$(printf %q "$JOBS")"
    [ -z "$GATE_SUITE_SECONDS" ] || envs="$envs GATE_SUITE_SECONDS=$(printf %q "$GATE_SUITE_SECONDS")"
    [ -z "$ref" ] || [ "$s" != "$ref_shard" ] || envs="$envs GATE_REF=$ref"
    where_of "$tmp/sync.$i" "$tmp/where.${hosts[$i]}" || :
    touch "$tmp/busy.${hosts[$i]}"
    "$ra/run.sh" "${handles[$i]}" teq -t 60 "rm -rf out/gate$([ -n "$keep" ] || echo " ../teq-head") && mkdir -p out/gate && echo $runner | base64 -d > out/gate/shard.sh && echo $list | base64 -d > out/gate/suites && { $envs nohup bash out/gate/shard.sh out/gate/suites > out/gate/shard.out 2>&1 < /dev/null & }" > "$tmp/launch.$i" 2>&1 ||
      echo "gate: the shard on ${hosts[$i]} did not start: $(tail -1 "$tmp/launch.$i")"
    echo "$(clock) ${hosts[$i]}: $([ "$i" = "$builder" ] && echo "the head's build, then ")$(awk '{printf "%s%s", sep, $1; sep = " "}' "$tmp/list.$i")"
  done
  touch "$tmp/shards.launched"
  [ -z "$kept_revision" ] ||
    result ship kept 0 0 "the kept head's binary ($(cut -c1-12 "$tmp/head.digest"), built from $kept_revision) to $(cat "$tmp"/kept-ship.* 2> /dev/null | grep -c -x 0) machines at their sync"
  # Polled every 30 s (GATE_POLL_SECONDS) until GATE_MACHINE_SECONDS (default 2700) have passed since the shards
  # started, every call and wait bounded by what is left; a shard's machine is released as soon as it ends, the rest
  # at the deadline.
  # The builder's build, once it ends, goes to every other shard (the comparison's and the projects' machines take
  # it from $tmp themselves), or its failure has them build the head themselves.
  running=" ${good[*]} "
  # pool_check: once no shard of the pool (a machine whose look named no kind) runs, $tmp/pool.ended: the comparison
  # measures, the named kinds' shards going on
  pool_check() {
    local j
    [ ! -e "$tmp/pool.ended" ] || return 0
    for j in $running; do grep -q '^kind [A-Za-z0-9_-]' "$tmp/sync.$j" || return 0; done
    touch "$tmp/pool.ended"
    [ -z "${running// /}" ] || echo "$(clock) the pool's shards done after $(($(now) - machines_started))s: the comparison measures, the named kinds' shards going on"
  }
  pool_check
  deadline=$(($(now) + ${GATE_MACHINE_SECONDS:-2700}))
  for round in $(seq 1 100000); do
    for i in $running; do
      left=$((deadline - $(now)))
      [ $left -gt 0 ] || break 2
      timeout $left "$ra/run.sh" "${handles[$i]}" teq -t $((left < 60 ? left : 60)) 'cat out/gate/status 2> /dev/null' > "$tmp/status.$i.new" 2> /dev/null || continue
      touch "$tmp/status.$i"
      tail -n +$(($(wc -l < "$tmp/status.$i") + 1)) "$tmp/status.$i.new" | while read -r name code secs last; do
        [ "$name" = done ] || printf '%s %-8s %-18s [%s] %5ss  %s\n' "$(clock)" "${hosts[$i]}" "$name" "$code" "$secs" "$(echo "$last" | cut -c1-100)"
      done
      if [ "$i" = "$builder" ] && ! grep -q '^build ' "$tmp/status.$i" && grep -q '^build ' "$tmp/status.$i.new"; then
        s=$(now)
        pids=()
        if grep -q '^build 0 ' "$tmp/status.$i.new" && take_head "$i"; then
          for j in $running; do
            [ "$j" = "$i" ] && continue
            { ship "${handles[$j]}" "$tmp/ship.$j" || echo "gate: the head did not reach ${hosts[$j]}: $(tail -1 "$tmp/ship.$j")"; } &
            pids+=($!)
          done
          [ ${#pids[@]} = 0 ] || wait "${pids[@]}"
          result ship "${hosts[$i]}" $(($(now) - s)) 0 "the head's binary ($(cat "$tmp/head.digest" | cut -c1-12)) from ${hosts[$i]} to $((n - 1)) shards"
        else
          touch "$tmp/head.failed"
          for j in $running; do
            [ "$j" = "$i" ] && continue
            "$ra/run.sh" "${handles[$j]}" teq -t 60 "mkdir -p ../teq-head && echo the builder ${hosts[$i]} did not build the head > ../teq-head/build-here" > "$tmp/ship.$j" 2>&1 &
            pids+=($!)
          done
          [ ${#pids[@]} = 0 ] || wait "${pids[@]}"
          result ship "${hosts[$i]}" $(($(now) - s)) 1 "no head's binary from the builder: $(tail -1 "$tmp/head.get" 2> /dev/null)"
        fi
      fi
      mv "$tmp/status.$i.new" "$tmp/status.$i"
      if [ "$(tail -1 "$tmp/status.$i")" = done ]; then
        running=${running/ $i / }
        echo "$(clock) ${hosts[$i]}: shard done after $(($(now) - machines_started))s"
        collect "$i"
        # quiet only once its logs are fetched and its claim released (collect)
        rm -f "$tmp/busy.${hosts[$i]}"
        pool_check
      fi
    done
    [ -n "${running// /}" ] || break
    left=$((deadline - $(now)))
    [ $left -gt 0 ] || break
    sleep $((left < poll ? left : poll))
  done
  for i in $running; do collect "$i"; rm -f "$tmp/busy.${hosts[$i]}"; done
fi
[ -e "$tmp/head.ready" ] || touch "$tmp/head.failed"
touch "$tmp/pool.ended" "$tmp/shards.ended"
machines_ended=$(now)
for half in local compare projects; do
  pid_var=${half}_pid
  [ -n "${!pid_var}" ] || continue
  # A half that ended long before this point may be gone from bash's table of finished children
  # (`wait` then answers 127): its own exit file is the status then.
  wait "${!pid_var}"
  code=$?
  [ $code != 127 ] || code=$(cat "$out/$half.exit" 2> /dev/null || echo 1)
  eval "$pid_var="
  cat "$out/$half.results" >> "$results" 2> /dev/null
  [ $code = 0 ] || result $half-half $half 0 1 "the $half half ended with exit $code"
  case $half in
    local) lines_of="$local_lines $here_lines" ;;
    compare) lines_of=$compare ;;
    projects) lines_of=$project_lines ;;
  esac
  for name in $lines_of; do
    selected "$name" || continue
    [ $half != projects ] || [[ " $projects " == *" ${name%%-*} "* ]] || continue
    cut -f1 "$results" | grep -q -x -- "$name" || result "$name" $half 0 1 "no result: the $half half ended before it"
  done
done
gate_ended=$(now)
local_ended=$(cat "$out/local.ended" 2> /dev/null || echo "$local_started")
compare_ended=$(cat "$out/compare.ended" 2> /dev/null || echo "$compare_started")
projects_ended=$(cat "$out/projects.ended" 2> /dev/null || echo "$projects_started")

# A suite run as pieces gets its row from theirs: its verdict and counts merged from their rows and the summaries
# their logs end with, its seconds theirs added up, which is no wall time.
for spec in $pieced; do
  name=${spec%%:*}
  pn=${spec#*:}
  grep -q "^$name\.1/$pn " "$tmp/want" || continue
  IFS=$'\t' read -r code secs line < <(python3 tests/support/pieces.py merge "$name" "$pn" --results "$results" \
    $(for k in $(seq 1 "$pn"); do echo "$out/$name.${k}of$pn.log"; done))
  result "$name" "$pn pieces" "${secs:-0}" "${code:-1}" "${line:-no merge of the pieces}; total piece time ${secs:-0}s, not wall time"
done

# Every selected line ends once: a line with two results fails (one with none has failed above, as not finished or
# without a result of its half).
for name in $names; do
  selected "$name" || continue
  ends=$(cut -f1 "$results" | grep -c -x -F -- "$name")
  [ "$ends" -le 1 ] || result "$name" - 0 1 "$ends results: a line ends once"
done

# The table: the claims and builds, the suites in tests/all.sh's order, each run as pieces with its pieces under it,
# the comparison, the projects' lines, the reference machine's lines.
status=0
recordable=1
refused_lines=
notrun_lines=
printf '\n%-18s %-9s %6s  %-5s %s\n' line where secs exit result
# shard_steps: the steps a shard writes beside its suites (tests/gate-shard.sh's `step <name>` lines): its build of
# the head and the native suites' zig. A step it writes under another name is a result of no line the gate declares.
shard_steps="build zig"
order="pool claim sync collect release shard $shard_steps ship"
for entry in "${machine[@]}"; do
  order="$order ${entry%% *}"
  pn=$(pieces_of "${entry%% *}")
  [ -z "$pn" ] || for k in $(seq 1 "$pn"); do order="$order ${entry%% *}.$k/$pn"; done
done
order="$order compare-half compare $compare projects-half projects $project_lines local-half $local_lines"
for name in $order; do
  while IFS=$'\t' read -r row where secs code line; do
    [ "$row" = "$name" ] || continue
    case $code in
      0) mark=ok ;;
      skip) mark=skip ;;
      # a build refused exactly as listed, and the lines that need its build: neither passed, neither red
      refused) mark=REFUSED; refused_lines="$refused_lines $name" ;;
      notrun) mark=NOT-RUN; notrun_lines="$notrun_lines $name" ;;
      3) mark="INCONCLUSIVE"; status=1; [[ " $compare " == *" $name "* ]] || recordable=0 ;;
      *) mark="FAIL"; status=1; recordable=0 ;;
    esac
    printf '%-18s %-9s %6s  %-5s %s\n' "$name" "$where" "$secs" "$mark" "$(echo "$line" | cut -c1-150)"
  done < "$results"
done
# A result of no line the gate declares (a project's verb it does not have) fails the gate, printed: the gate runs the
# lines it declares, never another.
for name in $(cut -f1 "$results" | sort -u); do
  [[ " $order " != *" $name "* ]] || continue
  status=1
  recordable=0
  while IFS=$'\t' read -r row where secs code line; do
    [ "$row" = "$name" ] && printf '%-18s %-9s %6s  %-5s %s\n' "$name" "$where" "$secs" FAIL "not a line of the gate's: $(echo "$line" | cut -c1-120)"
  done < "$results"
done
# The times of the suites, of the pieces of those run as pieces (never the merged rows) and of the comparison's lines
# are recorded from a run whose every line passed, or whose only lines not passed are timing lines inconclusive (none
# over), whose durations do not depend on their verdicts, or the reference machine's lines refused as listed or not
# run for that (app-export and the two that need its build), which are never recorded; from no other run. A piece's
# row under another number of pieces of its suite goes. They are written into the landing worktree's
# tests/gate-times.txt, the tree the caller holds, as the project lines' records are: the driver's own tree is a
# snapshot under a branch's driver, removed after the run.
if [ $record = 1 ] && [ $recordable = 1 ]; then
  python3 - "$results" "$wt/tests/gate-times.txt" "$(cut -d' ' -f1 "$tmp/want") $compare $(for p in $projects; do project_lines_of "$p"; done)" "$compare" "$tmp/host-cpus" "$tmp/host-pressure" <<'PY'
import os, re, sys
recorded, timing = set(sys.argv[3].split()), set(sys.argv[4].split())
# a line measured on a machine of other than eight CPUs is that kind's row, `<line>@<n>`, and on a machine whose look
# named a kind, `<line>@<kind>`: there the row is its run, as the pool's are, but where that machine's host was busy at
# its start, its CPU pressure (some avg60) over FLOOR_PRESSURE or unread: there the row kept is the larger of the run
# and nine tenths of the row it replaces, so that a busy day's seconds do not set a shard to end last; the gate says
# each row so kept. FLOOR_PRESSURE 40 is over every guest's start in the four gates of 25 Nov that preceded it
# (0.97 to 25.44 on their host's file, the pool's 0.00).
FLOOR_PRESSURE = 40.0
kinds = dict(l.split() for l in open(sys.argv[5]) if l.strip()) if os.path.exists(sys.argv[5]) else {}
pressure = {}
for l in open(sys.argv[6]) if os.path.exists(sys.argv[6]) else []:
    host, _, value = l.strip().partition(" ")
    if host:
        pressure[host] = float(value) if re.fullmatch(r"[0-9]+(\.[0-9]+)?", value) else None
measured, where_of = {}, {}
for l in open(sys.argv[1]):
    name, where, secs, code, _ = l.rstrip("\n").split("\t", 4)
    if name in recorded and where not in ("-", "local") and (code == "0" or (code == "3" and name in timing)):
        row = name if kinds.get(where, "8") == "8" else f"{name}@{kinds[where]}"
        measured[row], where_of[row] = secs, where
previous = {l.split()[0]: l.split()[1] for l in open(sys.argv[2]).read().splitlines() if l.strip() and not l.startswith("#")}
for name, secs in list(measured.items()):
    kind = name.rpartition("@")[2] if "@" in name else ""
    if kind and not kind.isdigit() and name in previous and int(previous[name]) > 0:
        read = pressure.get(where_of[name])
        if read is None or read > FLOOR_PRESSURE:
            kept = max(int(secs), round(int(previous[name]) * 0.9))
            measured[name] = str(kept)
            said = "unread" if read is None else f"{read:g}, over {FLOOR_PRESSURE:g}"
            print(f"gate: {name} kept at {kept}, its floor of nine tenths of {previous[name]} against its run of {secs}: {where_of[name]}'s start pressure {said}")
pieces = {m.group(1): m.group(2) for m in (re.fullmatch(r"(.+)\.\d+/(\d+)(?:@[A-Za-z0-9_-]+)?", name) for name in measured) if m}
def stale(name):
    m = re.fullmatch(r"(.+)\.\d+/(\d+)(?:@[A-Za-z0-9_-]+)?", name)
    return m is not None and m.group(1) in pieces and m.group(2) != pieces[m.group(1)]
lines = [l for l in open(sys.argv[2]).read().splitlines() if l.startswith("#") or not l.strip() or not stale(l.split()[0])]
out = [l if l.startswith("#") or not l.strip() or l.split()[0] not in measured else f"{l.split()[0]} {measured.pop(l.split()[0])}" for l in lines]
out += [f"{name} {secs}" for name, secs in measured.items()]
open(sys.argv[2], "w").write("\n".join(out) + "\n")
PY
  echo "gate: the times recorded in $wt/tests/gate-times.txt"
  # The records the project lines' verbs stepped from their passing runs, each installed in the worktree once
  # admitted against the one it replaces (bench/reference/ratchet.scala install), for the landing to commit.
  ratchet_bin=$bin
  [ -x "$ratchet_bin" ] || ratchet_bin=$tmp/teq-head/teq
  for f in "$out"/projects-*/*/records/*; do
    [ -e "$f" ] || continue
    p=$(basename "$(dirname "$(dirname "$f")")")
    cmp -s "$f" "$wt/bench/$p/$(basename "$f")" && continue
    if (cd "$wt" && timeout 300 "$ratchet_bin" interp bench/reference/ratchet.scala -- install "bench/$p" "$(basename "$f")" "$f") >> "$out/records-install.log" 2>&1; then
      echo "gate: recorded bench/$p/$(basename "$f"): $(tail -1 "$out/records-install.log")"
    else
      echo "gate: FAIL: bench/$p/$(basename "$f") not recorded: $(tail -1 "$out/records-install.log")"
      status=1
    fi
  done
elif [ $record = 1 ]; then
  echo "gate: no times recorded, and no records: a line failed, or one other than a timing line was inconclusive"
fi
printf "machines' half %dm%02ds on %d machines, the comparison %dm%02ds, the projects %dm%02ds, the reference machine's half %dm%02ds; logs in %s\n" \
  $(((machines_ended - machines_started) / 60)) $(((machines_ended - machines_started) % 60)) "$n" \
  $(((compare_ended - compare_started) / 60)) $(((compare_ended - compare_started) % 60)) \
  $(((projects_ended - projects_started) / 60)) $(((projects_ended - projects_started) % 60)) \
  $(((local_ended - local_started) / 60)) $(((local_ended - local_started) % 60)) "${out#$root/}"
total=$((gate_ended - gate_started))
[ -z "$synced" ] || echo "gate: $synced"
# Lines refused as listed or not run are said in words of their own: the gate is not red for them, and not all passed.
if [ -n "$refused_lines$notrun_lines" ]; then
  echo "gate: NOT ALL PASSED: REFUSED AS LISTED:${refused_lines:- none}; NOT RUN:${notrun_lines:- none}; the gate is not red for them, and none of them passed"
fi
if [ $total -gt 1800 ]; then
  printf "gate: %dm%02ds from its first command to its last: FLAG, over the thirty minutes the owner's rule allows\n" $((total / 60)) $((total % 60))
else
  printf "gate: %dm%02ds from its first command to its last, within thirty minutes\n" $((total / 60)) $((total % 60))
fi
exit $status
