# tests/match-reducer: dotty's match type reduction, the first commit of its port

What this directory holds, none of it a change to the compiler:

- `LEDGER.md` and `ledger/`: the reduction's functions row by row (dotty's at the tag 3.8.4, teq's at master
  db20974a83, the disposition, the cells), the callers of teq's `normalize` and `reduce_head` with their dotty
  counterparts, row 9's `is_concrete` audit, and the owners computed against the constraint programme's map;
  `SCALA3=<scala3 checkout> python3 tests/match-reducer/ledger/ledger.py --check`.
- `BASELINE.md` and `probe/`: master's measurements, the counters' patch and the stack's number.
- The suite: `cases/`, `expected/`, `pending.tsv`, `inventory.tsv`, `reasons.tsv`, `mutations.tsv` and the runner.

## The suite

    tests/match-reducer.sh [--self-test] [--only CASE ...] [--jobs N]          # TEQ=<binary>, default target/release/teq
    tests/match-reducer.sh --update [--reason CASE/CELL=TEXT ...] [--retire CASE/CELL ...]  # pending.tsv, inventory.tsv
    tests/match-reducer.sh --mutation legacy|trace                             # two of the three mutation checks
    TEQ=<probe> tests/match-reducer.sh --mutation disjoint                     # the third, on the probe (below)
    python3 tests/match-reducer/record.py <teq> [CASE ...]                     # the generator: scalac's expected outputs

Each case is a directory of `cases/`, a row of `cases.tsv` (its group, asker, shape, whether scalac records it in a
batch of its own, its origin and the ledger rows it bears on):

- the design read's 175 programs, whole, by the read's ids: its six askers (`classof`, `classtag`, `pattern`,
  `inferred`, `comparison`, `pickle`) over its twenty-one shapes (`<shape>-<asker>`, `more-<shape>-<asker>`), its own
  probes (`own/`: `abstract_co`, `gadt`, `inference`, `legacy33`, `nested_550`, `recursive`, ...), its further probes
  (`extra/`: `ctor_field`, `product_selector`, `deep_disjoint`, `param_chain`, `down_40`, `down_520`,
  `no_cases_warn`, `match_compare`, ...) and its witnesses of the design's cells (`brief/`: `i15155`, `i15155-33`,
  `defs-*`, `exact-*`). A program the read ran at `-source:3.3` carries the header `//> using options -source:3.3`.
  The two pickle probes whose method the read moved out of a block (`more-param_singleton-pickle`,
  `more-param_invariant-pickle`) are two cases each: the block's program and the exported method's
  (`...-pickle-product`), which the client reads;
- the read's runtime probes (`rt-*`, run on the interpreter, the JVM and JavaScript) and its separately compiled
  programs: `sep-library-33` (a library built at `-source:3.3`, read by a client at 3.3 and one at the default source:
  the caller's source decides, Feature.scala 183-189) and `sep-java-generic` (a Java class compiled by javac);
- the design's section 2 cells the read did not hold: `s2-seed-werror` (E184's `seed` under `-Werror`),
  `s2-seed-repeated` (one failing reduction asked at three sites). dotty's test `match-precise-type-unchecked` (the
  board's line) is out of the suite: it is on scala3's main and not at the tag 3.8.4, which refuses it, and it enters
  when the tag holds it;
- the trace's cells (`tr-*`): a stuck case with remaining cases, a selector no case matches, a capture's computed
  bounds, an empty selector, a successful inner reduction rolled back, a nested failure, a failure recorded after the
  same reduction failed outside a message;
- the disjointness controls (`dj-*`), green at master, for the disjointness mutation;
- the plants (`g-*`, below).

A case's files: its `.scala` and `.java` sources (compiled together); `javac/`, Java sources compiled by javac first
and put on both compilers' class path; `clients/`, client programs compiled separately against the case's product. Its
headers are read (rule 3), each program's own: `//> using options` (`-source`, `-language`, `-Wconf`, `-Werror`: teq's
`--source`, `--language`, `--wconf`, `--werror`) and `// targets: <interp|jvm|js>...`, the targets a program with a
main is run on (default: the interpreter). A client is compiled with its own headers alone: one without a header at the
default source, whatever its case's (the caller's source decides, Feature.scala 183-189; `sep-library-33`'s
`ConsumerDefault`).

### What is observed (the cells), each held to scalac 3.8.4's

- `exit`: the compiler's exit status.
- `diagnostics`: every diagnostic whole: its severity, file, the span start's line and column (1-based), and its
  message's lines, a match type's trace with them (dotty's `MatchTypeTrace.record` puts the whole ordered trace in the
  message: messages.scala 63-65, ErrorReporting.scala 65-73). scalac's closing count (`1 error found`, or its two
  lines where it found warnings and errors) is left out on both sides, as teq prints its own summary line.
- `codes`: the diagnostics' message codes in order (`E007`, `E184`, ...), a cell of its own: teq prints none (each of
  its diagnostics `""`), so the cell is red wherever scalac's diagnostics carry one.
- `type:<owner>.<member>`: THE EXACT NORMALISED INFERRED TYPE IN THE PICKLE, for every member whose type scalac's
  pickle records as inferred, read and normalised by the constraint suite's readers (tests/constraint/README.md): binders
  renamed `X1`, `X2`, ...; a name the product's own name table marks as a compiler's numbered one (`unique`) has its
  number dropped, by that fact, never by a spelling; compared as text; `<unread>` on either side is red.
- `client:<client>:teq` and `client:<client>:scalac`: the product READ BY THE OTHER COMPILER: the case's client
  compiled by teq against scalac's product and by scalac against teq's, each held to scalac's client against scalac's
  product (the exit, the diagnostics, the client's own inferred types).
- A HELD CLIENT (held.tsv, each with its why): where scalac reading its own product does not reach the front end's
  decision, the client is held to scalac's front end reading teq's product instead, recorded by record.py as the
  client's held.json; scalac's own record stays, read by no cell. Its cells are `client:<client>:teq` (teq against
  scalac's product), `client:<client>:scalac` (scalac against teq's) and `client:<client>:teq-own` (teq against teq's
  product), each held to held.json. One today: sep-library-33's ConsumerDefault at
  the default source is E191 (the legacy case `Aux[a]`, TC 3955-3957; the caller's source decides, Feature 183-189),
  which scalac's front end reports reading teq's product; reading its own, scalac fails in its back end ("an
  unexpected type representation reached the compiler backend"), its own failure. The two products' pickles differ
  there (scalac writes the match alias's right side as its written type tree, teq as a type): the pickle writer's
  finding, not this suite's.
- `run:<target>`: a program with a main: what it prints on each target of its header, held to what scalac's build
  printed.

### The six rules

1. A pending entry binds teq's WHOLE normalised observation of its cell by digest (`teq_digest`) beside scalac's
   (`scalac_digest`). A pending cell whose observation moves is red (`MOVED`), as is one that now agrees
   (`NOW AGREES`) and an entry no cell produced (`STALE`). `--update` refuses a listed cell whose observation moved
   unless `--reason CASE/CELL=TEXT` names it: an old reason never passes onto a new observation. `inventory.tsv` lists
   EVERY cell of every case: a cell whose record or product is gone is red by name (`MISSING`), an extra one is red
   (`UNLISTED`), and `--update` refuses to drop a cell unless `--retire` names it. A `--only` naming an unknown case,
   or selecting nothing, is refused.
2. The kinds are computed from scalac's record: `refused`, `warned`, `accepted`; `codes`, `type`, `client`, `run` from
   the diagnostics, the pickle's inferred members, the clients present and the main scalac ran. A red cell's
   `difference` class (pending.tsv) is computed from the two observations, and `reasons.tsv` gives the reason by it.
3. The headers are read (above), the same for both compilers.
4. Every option the runner passes is proved needed by dropping it once (`--self-test`): `--target jvm` (no classes:
   scalac cannot read teq's product), `--products` (no TASTy), `--classpath` (`sep-java-generic` cannot see the
   classfile), `--source` (`g-source`'s given changes), `--werror` (`g-werror` is no longer refused).
5. A green plant (`g-plant`: exit, diagnostics, codes, an inferred type, a client on both sides and a run on each
   target, every cell agreeing) runs each time in `--self-test`, beside the red plants: teq through `plant-teq.sh` (the
   constraint suite's plants, and a type's `scala.Int` read as `scala.Nothing`, the green plant's types being Int's)
   with a planted exit, a planted diagnostic (which turns `codes` red too) and a planted type, a
   client compiled without its class path, and a planted output; and the judge's own: a `--only` of an unknown case
   and of nothing (refused), the green case's product and clients removed (its cells `MISSING`), a user's `A$1`
   against `A$2` (kept apart, a generated name folded), an unread signature on both sides (red), and a moved
   observation without `--reason` (refused).
6. `--self-test`'s last line counts each plant kind (`plants: green 1, exit 1, ...`), each above zero.

`pending.tsv` names each cell master gets wrong, with scalac's observation, the difference class, the mutation it
belongs to (below) and the reason. The suite is red at master only by those; `--update` refuses an entry without a
reason. AGREEING CONTROLS ARE KEPT: a case master already agrees with stays, as regression protection for the port.

### The three mutation checks (the design read's table)

Each turns its named cells red on teq's side, never on the expected files, and prints its count; it exits 0 when the
cells it names turned red for the reason it names, 1 otherwise. `mutations.tsv` names the cases of each.

- `--mutation legacy`, legacy matching kept for covariance and contravariance: master IS this mutant. The pending
  entries tagged `legacy` must be exactly the red cells of the cases `mutations.tsv` names, but those whose difference
  class is the codes', the printer's or an alias identity's (no matching decides them)
  (the wildcard shapes' class askers, inferred and comparison askers, the pickle's clients, the contravariant runtime
  pattern), each category with at least one red cell.
- `--mutation disjoint`, disjointness always false: an env switch in master's reducer, `provably_disjoint` answering
  false (`TEQ_MATCH_DISJOINT_FALSE=1`), in the probe patch (`probe/counters.patch`; `probe/probe.sh <new dir>` builds
  the probe, `TEQ=<its binary>`). The named controls are run twice on the probe, the switch off then on: each named
  category must have cells green without the switch that turn red with it, and the switch must have answered (the
  probe's count, taken out of stderr before the comparison).
- `--mutation trace`, a trace borrowed from another case: in teq's recorded output, before the comparison, a
  diagnostic's match type trace takes one element of another case's trace: the failed case, the remaining cases, the
  cases none of which matches, the capture bounds, a reduction a successful branch rolled back (another case's
  `trying to reduce` entry left in), the reductions' order, or the other case's whole trace. Every mutant must turn its
  cell red with the message's first line unchanged (a judge of the first line alone, the design read's finding, would
  pass it), and every element must be met; it counts the mutants of cells that agreed at the binary (turned `FAIL`)
  apart from those of pending cells (turned `MOVED`). At master no trace cell agrees (teq's printer words a name
  without its prefix), so every mutant turns a pending cell `MOVED`; a cell red by the printer alone (difference
  `printer only`: its trace agreeing but for the printer) must in addition have its difference class move to `trace`
  under each mutant, the judge seeing the borrowed trace past the printer's forms.

### The expected outputs

`expected/<case>/` is written by `record.py` from scalac 3.8.4's runs, never by hand: `scalac.json` (the exit, every
diagnostic with its code, the main's class and output), `product/` (scalac's TASTy files), and per client
`clients/<client>/` (its `scalac.json` and `product/`). scalac runs through the constraint suite's driver
(`tests/constraint/Recorder.scala`, scala-cli, offline unless `CONSTRAINT_ONLINE=1`, no Bloop server; every JVM with
`-XX:-UsePerfData -Xlog:disable -Xlog:all=warning:stderr`, scala-cli's own `java -version` probe excepted: it takes no
flag), one compiler JVM per batch. The cases `cases.tsv` marks `own` (a deep or recursive reduction, whose record the
JVM's stack or time could decide: `down_520`, `recursive`, `nested_550`, the `deep_520` matrix and `rt-deep_520`) are
recorded each in a batch of its own, twice, and refused where the two records differ but for the recurring operations a
RecursionOverflow lists after its heading (TypeErrors.scala 88-127: where the JVM's stack gave out, which moves by a
frame or two between runs; the first run's is kept and the generator says so). One that does not finish within
`record.py`'s OWN_SECONDS is recorded as unobserved: no verdict, so each of its cells (`exit`, `diagnostics`) is red by
name, never a pass: scalac's side `<unobserved: ...>`, teq's its exit and diagnostics as observed, which the pending
entry binds by digest.

The readers are the constraint suite's, one copy (`reducer.py` imports `tests/constraint/suite.py` and
`tests/constraint/run.py`), but scalac's closing count: the constraint suite's reader drops it only when it is one line.

### Limits, named

- A member whose type is inferred inside a method body is observed through its enclosing member's inferred type, or
  not at all.
- `codes` is red wherever scalac reports a code: teq's reporter prints none.
- scalac's RecursionOverflow message lists the recurring operations where its stack gave out; that list is part of the
  recorded text and moves between two recordings (above), so it is no oracle. THE CUT: a diagnostics cell compares each
  message up to that heading (`A recurring operation is (inner to outer):`, reducer.RECURRING), on scalac's side and
  teq's alike: the cell binds the failure's kind and its place, never the window. The records it applies to are the
  nine whose message holds the heading: down_520, more-deep_520-classof, more-deep_520-classtag,
  more-deep_520-comparison, more-deep_520-inferred, more-deep_520-pattern, more-deep_520-pickle, recursive and
  rt-deep_520.
- The read's teq-on-teq legs of the separately compiled library are not cells (each product is read by the OTHER
  compiler), but for a held client's `teq-own` (above).
- Options the runner passes that no drop proves (rule 4): the run legs' `-o` (the JVM and JavaScript builds), the JVM
  run's `-Xss512m` (the constraint suite's), and the generator's `-color:never` (the constraint suite's driver reads
  scalac's messages from its reporter).
- A red cell's difference class (pending.tsv's `difference`, which selects its reason) reads the printer's forms by
  their spelling (`printer_folded`: a name's qualifying prefix, a term shown with its type): it never decides a cell's
  equality, but it decides which reason a red cell gets and which red cells the legacy mutation leaves aside. The
  closing count scalac prints (`1 error found`) and the recurring operations a RecursionOverflow lists are read by their
  text too.

## Where it runs

`tests/all.sh match-reducer`: the hosted gate's group of its own (`.github/workflows/gate.yml`, scala-cli fetching
scala3-compiler where the jars' cache lacks it, `CONSTRAINT_ONLINE`). It stays out of the landing gate (`tests/gate.sh`'s
`# excluded:` line), as the constraint suite does: its plain run took 12 to 23 seconds on an eight with scala-cli's
caches warm (the scalac JVM reading teq's products), its `--self-test` 44, and it is a required pre-check at a stack's
head that carries compiler source.

## The probe (never landed)

`probe/counters.patch` is a `git diff` against master: process-wide atomics in a module of their own
(`src/typer/mcount.rs`; the reduction's nesting a thread-local), the allocator's count of what a reduction allocates,
and three switches, each read from the environment once (unset, a hook costs one relaxed load): the counters
(`TEQ_MATCH_COUNTERS=1`, printed on stderr at exit), the disjointness mutation (`TEQ_MATCH_DISJOINT_FALSE=1`) and the
raised caps of the stack's number (`TEQ_MATCH_MAX_DEPTH=<n>`, `TEQ_MATCH_DISJOINT_CAPS=off`). `probe/probe.sh <dir>`
makes a worktree of HEAD at a new directory, applies the patch (failing aloud with git's own message where it no longer
applies: the patch is made again, never forced) and builds the probe, printing its path; `probe/counters.sh <probe>
<out dir>` and `probe/stack.sh <probe> <out dir>` run it (BASELINE.md).
