#!/usr/bin/env bash
# The gate runs `run.sh --tenth`: a sample fixed by the cells' names (every tenth of each maker and family set in
# sorted order, no random draw), the self-test's plants but those of its WHOLE_ONLY (the hybrid's two, which need
# scalac's own product: the line launches no scalac; the waiting plants but one; the plants of the recorded
# stream's forms), and the first option drop of each leg. The whole is `tests/all.sh array-classes` (every
# cell, every plant, every option drop): run it before a change to this suite's tools or to the helpers it reads
# under tests/support is handed over. `run.sh --self-test` runs every plant alone, `--self-test --tenth` the line's.
# scalac.jsonl's header holds the digest of every input of its programs and of its rows (tests/support/record_inputs.py,
# reading this table's declaration, record-inputs.json, itself an input: the generator, the modules that write and run
# the programs, the scala-library jar, the shared modules that read scalac's run into a row, its `recording`:
# tests/support/program_observation.py, recorded_stderr.py, refusals.py, compiler_failure.py, matrix_records.py and
# tests/scala3-typing/harness.py, and what the recording runs or reads besides, its `recorded with`). Every run verifies
# it first: after an edit of any of them the line and the whole end `FAIL array-classes:
# tests/array-classes/scalac.jsonl is stale: <file> changed since it was recorded; record it again: <command>`. That
# command records scalac's side whole (four and a half minutes on a build machine of twenty threads at a load of ten,
# three scalac at once); a record whose rows are the kept ones but for its header proves the edit moved no row (compare
# them row by row), then the list is written again. `run.sh --verify-record` verifies the header alone. A run that
# measures also counts its streams' lines of an engine's form outside an engine's trace
# (tests/support/normaliser_census.py): one is red unless census.tsv lists its cell with a reason.
cd "$(dirname "$0")/../.." || exit 1
. tests/support/jars.sh
export SL=${SL:-$(jar_of scala-library)}
driver=run
for opt do
  case "$opt" in
    --self-test) driver=run; break ;;
    --oracle) driver=capture ;;
  esac
done
exec python3 "tests/array-classes/$driver.py" "$@"
