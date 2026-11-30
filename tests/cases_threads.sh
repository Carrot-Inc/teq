#!/usr/bin/env bash
# Check the planted worker-merge fault, then sweep each two-worker merge and hold the run to the cases suite's list and the two-worker failures.
cd "$(dirname "$0")/.." || exit 1
TEQ=${TEQ:-./target/release/teq}
out=${TEQ_TEST_OUT:-out/cases-threads}
mkdir -p "$out" || exit 1
src=tests/cases/for_map_inline_merge.scala
plant=pass
actual="$out/plant-sweep.actual"
if TEQ_PLANT_FOR_MAP_MARK=1 TEQ_MERGE_SWEEP=1 timeout 20 "$TEQ" compiler build "$src" --source 3.8 --threads 2 -o "$out/plant-sweep.js" > "$actual" 2>&1 ||
    ! grep -Fq 'PendingCall::for_map' "$actual"; then
  echo "FAIL planted check at --threads 2: sweep did not refuse PendingCall::for_map"
  plant=fail
fi

TEQ_MERGE_SWEEP=1 TEQ="$TEQ" TEQ_CASES= TEQ_TEST_PENDING= TEQ_TEST_OUT="$out" tests/run.sh --threads=2 --known=tests/cases-threads/known.txt
code=$?
cases=pass
[ "$code" = 0 ] || cases=fail
echo "cases-threads: planted check $plant, cases at two workers $cases"
[ "$plant" = pass ] && [ "$code" = 0 ]
