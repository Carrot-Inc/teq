# The reporter's executable contract

The first step of the reporter's part (which errors a run presents): a contract and an evidence ledger, with no
production path changed. It holds this compiler to what scalac 3.8.4 PRINTS, in the order it prints it, on the 69
programs of the reporter design's outside read, and it plants the three wrong implementations that read named, each
of which the cells must turn red. dotty's lines below are `compiler/src/dotty/tools/dotc/<file>` at the tag 3.8.4.

    TEQ=<teq> tests/support/reporter-contract.sh --check      # also --record, --update

## The cells

`cases/<name>/` holds each program's files; `cases.tsv` gives each case its target, scalac's flags, this compiler's
flags, whether it builds over the separate library, its source (eight cases are programs of `tests/errors`, named by
path and not copied) and its shape. `library/M.scala` is the separate library (a macro reporting a warning, two infos
and an error at one place; a macro reporting two errors; a macro that aborts; a deprecated definition; an inline
error), compiled by scalac 3.8.4 before its clients, as the read compiled it: tests/support/jars.sh builds it into a jar
(`reportercontract-lib`), which the gate's jars job builds and hands on, so that --check runs no scalac.

## The record and its key (tests/support/reporter_contract.py)

Every command's standard output and standard error are merged where the process is made, so a record holds the
order of emission (scalac's console reporter prints infos on standard output and the rest on standard error,
ConsoleReporter.scala 15-19, 41-43). A record is what a reader of the build sees, in order: every diagnostic printed (its level, file, line, column and
message lines; `info` included; a diagnostic of no place as `unplaced` with its text, scalac's console printing it
with no level, and with no boundary between two such lines, so each bare line is taken as one), the count lines, the exit, and the errors issued (scalac's `N errors found`; this compiler's
`--diagnostics` outcome record, 0 where it writes none), and the STREAM: each diagnostic's head and each count line
in the order printed, so that where the count lines stand among the diagnostics is bound too. This compiler's console
stream must name the diagnostics its `--diagnostics` file lists, at the same places, in the same order: a
disagreement (a reporter that keeps the file and prints nothing) is red by that name. Legs: `scalac` and `scalac-suppressed`
(`-Yshow-suppressed-errors`: what scalac's reporter hid, shown) are scalac's records, never written by hand; `teq-1`
and `teq-8` are this compiler's at one worker and at eight forced workers, judged against `scalac`. A scalac record names the
digest of its whole REFERENCE INVOCATION (scalac's version, the mode, every option, the sources, the separate
library's identity): --check refuses a record whose invocation changed. Before any record is published, --record
requires the separate library's classes and pickle in its jar, records two CONTROL programs (one scalac must
refuse, one it must warn of) and reads each back as such, requires a record for every case whose claim
(`cases.tsv`) expects diagnostics to hold some, holds the RECORDER's control (case 29 with
-Yshow-suppressed-errors: warning, info, error, info, as captures made another way show it), and runs the mutation
controls on the new records. A difference is a
listed line in `pending.txt` binding the whole observation; its reason is recomputed from the observation and the
record whenever the list is read (`validate_pending`), so that its words cannot say another difference than the one it
binds. Whether an eight-worker build was typed again by one worker (`TEQ_SERIAL_TRACE=1`) is reported on the run's
last lines and NOT bound: it follows the workers' schedule (one case fell back in some runs and not others).

## Mutation controls (the self-test)

Each is a wrong implementation of the reporter, applied to scalac's own record of every case; scalac's record fed as an
observation must be equal on every case, and each mutant must be red on its named cases for its named cause:

| wrong implementation | how it is made | named cases | cause |
|---|---|---|---|
| a later group's old sort kept | the warnings, then the errors, re-sorted by place among their own positions | 21_phase_mix (unused against unchecked across groups), 36_class_spans (a reversed pair of one group) | the order printed |
| hiding applied to a sorted list, not the report order | BY HAND from the read's text on cases 29 and 40 (the error sorted first hides the warning and both infos; the duplicate argument's span over both mismatches hides them); mechanical when the oracle's events (raw spans, hidden diagnostics) are taken in | 29_macro_sequence, 40_named_spans | a diagnostic of scalac's not printed |
| the right stream printed, raw records counted | the count lines and the errors issued taken from every error that arrived (the suppressed record), a diagnostic of no place counted as no record | 30_macro_duplicate (two reports, one issued), 18_summary_werror (the `-Werror` error record) | the count lines, the errors issued |

The self-test prints how many cases each mutant turns red and how many escape it, and on which named cases master's
own held line already differs.

## Events: a want, and predictions (ledgers/wants.tsv, ledgers/predictions-events.tsv)

No record this suite makes shows a flush, a transfer or a unit's end (scalac's console does not print them), and an
expectation made by reading dotty's lines is no record: the suite holds this compiler to none. So the seven cases
that discriminate events (43, 44, 45, 62, 63, 65, 69) carry them as a WANT (wants.tsv: pending under "the reporter's
events are the oracle's capture"; red once the oracle's capture is in the tree and lacks the case), and the reading of
which event each printed diagnostic belongs to is kept as PREDICTIONS (predictions-events.tsv, each with the dotty
lines it rests on), to be named confirmed or refuted against the capture when it lands. Nothing is built on a
predicted event. The event boundaries: a report; a fork's flush (at a commit, before the constraint's transfer,
core/TyperState.scala 179; an unapply's flush of a dropped state, typer/Applications.scala 1735-1745); a removal
(counters kept, reporting/StoreReporter.scala 36-38); a rewrite of buffered messages (Applications 1190, 1400, 1423);
an exploring reporter's reset (reporting/ExploringReporter.scala 12-24); a unit's end (its suspended warnings
flushed, Run.scala 81-160, typer/TyperPhase.scala 51); a run's end (Run.scala 142-160, 423-424, 533-540; Driver.scala
53-64); a read (each reader of ledgers/readers.tsv, at its point).

## Ledgers (ledgers/; tests/support/reporter_ledgers.py --check regenerates the generated ones)

- `readers.tsv` (BY HAND, from the design read's table of dotty's readers; not generated, so not closed: the indirect
  closure at the tag is still to be made): dotty's readers of reporter state, by receiver (the run's reporter, a typer
  state's store, the exploring reporter, compiletime.testing's state), what each reads (a historical count, a delta, a
  buffer, the first pending message, an error list, the outer chain), this compiler's counterpart and its contract.
- `deciders.tsv` (generated): every function of src/ calling one of the reporter's deciders or raw readers, keyed by
  file, function and callee (never by line); `roles.tsv` (by hand) gives each callee its role and the step that deletes
  or contracts it; `named.tsv` (by hand, each function checked to exist) the places no callee catches (the answer's and
  the session's sorts, raw count deltas); --check requires every place the reporter's design names to be a row of one
  of the two, and every callee to have its role. The deferred givens' records are NOT adopted until the synthesized members' row lands, so that no
  record has two deciders (`report_at_class`'s row).
- `printer-sites.tsv` (generated): every function calling the type printer, how often, whether it also reports: the
  sites of the message representation.
- `span-sites.tsv` (from the span census of 2 Dec 2026 on master 22077bcd5c, 947 programs; --check verifies each
  function still exists): per producer function, its records, witnessed pairs, pairs whose span equals scalac's raw
  span, pairs whose start or end differs, and errors no witness joins.
- `expectations.tsv` (generated, classified): every tracked expectation file pinning two or more diagnostic headers
  (59 active compiler expectations, 2 pending, 69 fix-lint, 5 captures); each changed one migrates with scalac's ordered
  capture beside it, never regenerated from a new binary. A file new to the census fails --check until classified.
  The tree is listed the same way with or without a repository: in the repository that is the tree, its tracked
  files; in a tree shipped without one (a gate machine's mirror, `git archive`'s extract), a walk that leaves out .git,
  out/, target/ and the directories the root .gitignore ignores by name. In the repository the walk must find every
  tracked expectation; a listing that finds no file, or no expectation, is red (the self-test plants each).

## Intake

The oracle's own suite (the run-presents suite: 139 cells, the population, scalac's events with owners, epochs, raw
spans and outcomes) is taken in when it lands, as a second commit; these cells then move into its one judge, and the
fields this suite compares beyond file, line, severity, column, message, order and exit (every level, unplaced text,
the count lines, the errors issued, the suppressed record) become fields of that judge, each with its plant.
