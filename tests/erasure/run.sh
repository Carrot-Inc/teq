#!/usr/bin/env bash
# The gate runs `run.sh --tenth`: a sample fixed by the cells' names (one position of each type form and array
# depth by the cell's own numbers, every tenth source probe in order, no random draw), the self-test's plants but
# those of its WHOLE_ONLY (the three of scalac's reader of pickles; the waiting plants but one; the plants of the
# recorded stream's forms), and the first option drop of each leg. The probes whose pickles that
# reader reads (`// observe fromtasty`) and its plants compile the reader, so they run in the whole form and not in
# the gate's line. The whole is `tests/all.sh erasure` (every cell, every plant, every option drop): run it before a
# change to this suite's tools or to the helpers it reads under tests/support is handed over. `run.sh --self-test`
# runs every plant alone, `--self-test --tenth` the line's.
# A row of scalac.jsonl holds the fields compared and `stages`: what the compiler and the JVM (or node) did for that
# one program, as tests/support/program_observation.py reads them. A line of known.tsv carries the digest of
# scalac's row and of this compiler's: a line whose digest a run does not observe is stale. After a change that
# moves what this compiler does for a listed cell the list is written again and its difference read:
#   run.sh --whole --measure FILE && run.sh --whole --check FILE --write-known tests/erasure/known.tsv
# scalac's side is recorded again only for a change to the cells or to how they are observed:
#   run.sh --oracle --whole --measure FILE && run.sh --oracle --whole --check FILE --write-oracle tests/erasure/scalac.jsonl
# `run.sh --oracle` (add --tenth for the sample) compiles with scalac and compares with the record, row by row.
# named.tsv names the cells that other documents of the erasure port name; port-cells.tsv names the member slots at
# which the port's own answer was measured not to be scalac's, with dotty's rule for each family. Both are read
# closed against the inventory and the record (tests/erasure/named.py), their cells are in every sample, and a run
# ends with how many read as scalac's today. A probe written for a named cell is rows/named-*.scala.
# A probe `// observe fromtasty <package>` is read by scalac from its pickles (-from-tasty, the tree's one reader:
# tests/support/gate-reader.sh): the observation is `read`, or the lines of scalac's refusal.
# An observation is a function of its cell and the compiler, never of which cells share a build. Every hand-written
# row (rows/*.scala, every mode) is built alone, into a products directory of its own, on scalac's side and on this
# compiler's (row_cases.built_alone, JOBS at once): what reads or runs it has that directory, the library and its
# fixture jar on its class path, nothing of another row. The generated matrix is built in batches of 240: every
# program opens the package its cell names and declares only inside it (generate.cases checks it over every source).
# The whole form judging this compiler observes the matrix's first batch (batch-0) again in two halves and compares
# each cell's observation: `FAIL erasure: <cell>: its observation depends on its batch`.
# scalac.jsonl's header holds the digest of every input of its programs and of its rows (tests/support/record_inputs.py,
# reading this table's declaration, record-inputs.json, itself an input: the generator, the rows, the fixtures, the
# modules that write and run the programs, the reader's script and source, the scala-library jar, the shared modules
# that read scalac's run into a row, its `recording`: tests/support/program_observation.py, recorded_stderr.py,
# refusals.py, compiler_failure.py, classdiff.py, matrix_records.py and tests/scala3-typing/harness.py, and what the
# recording runs or reads besides, its `recorded with`: run.py, named.py, census.tsv, named.tsv, port-cells.tsv,
# tests/support/normaliser_census.py and record_inputs.py). The set is typed and checked: the run that records scalac's
# side is its own witness (record_inputs.Witness: every file of the tree it opens, every file of the tree an argument of
# a process it starts names, every module of the tree in which a function ran, and every module from which a function
# that ran names a name it imported), and the stamp (`--write-oracle`, and `--measure` before it) is refused by name
# while one of them is not digested: `FAIL erasure: the stamp of tests/erasure/scalac.jsonl is refused: the recording
# read <file> (<how>), which its header does not digest`. The witness does not see what a child reads by itself (a
# script another script sources, what scalac or the reader of pickles loads from its class path): for those the static
# walk stays a required check, by the paths the strings name, over-approximating. Two files stay undigested, the
# declaration's `launcher`: this script and tests/support/jars.sh, which it sources; their one effect on a record is
# which library jar SL names (the jar is digested by its bytes), and they set nothing else a recording reads but the
# directory it runs in. So a change to a digested file makes the record stale; making it
# current again is a stamping run; a stamping run observes its own inputs. scalac's side is recorded whole:
# `--oracle --measure` refuses `--tenth`. Every run verifies the header first: after an edit of any of them the line and the whole
# end `FAIL erasure: tests/erasure/scalac.jsonl is stale: <file> changed since it was recorded; record it again:
# <command>`. That command records scalac's side whole (six minutes on a build machine of twenty threads at a load of
# ten, nineteen at a load of twenty to seventy, each hand-written row and each fixture's cell a build of its own); a record whose rows are the kept ones but for its header proves the edit moved no row (compare them row by
# row), then the list is written again. `run.sh --verify-record` verifies the header alone. A run that measures also
# counts its streams' lines of an engine's form outside an engine's trace (tests/support/normaliser_census.py): one is
# red unless census.tsv lists its cell with a reason.
cd "$(dirname "$0")/../.." || exit 1
. tests/support/jars.sh
export SL=${SL:-$(jar_of scala-library)}
exec python3 tests/erasure/run.py "$@"
