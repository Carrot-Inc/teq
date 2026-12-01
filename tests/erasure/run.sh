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
cd "$(dirname "$0")/../.." || exit 1
. tests/support/jars.sh
export SL=${SL:-$(jar_of scala-library)}
exec python3 tests/erasure/run.py "$@"
