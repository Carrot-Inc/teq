#!/usr/bin/env bash
# The gate runs `run.sh --tenth`: a sample fixed by the cells' names (every tenth of each maker and family set in
# sorted order, no random draw), the self-test's plants but those of its WHOLE_ONLY (the hybrid's two, which need
# scalac's own product: the line launches no scalac; the waiting plants but one; the plants of the recorded
# stream's forms), and the first option drop of each leg. The whole is `tests/all.sh array-classes` (every
# cell, every plant, every option drop): run it before a change to this suite's tools or to the helpers it reads
# under tests/support is handed over. `run.sh --self-test` runs every plant alone, `--self-test --tenth` the line's.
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
