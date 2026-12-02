#!/usr/bin/env bash
# tests/constraint/census/counters.sh <probe teq> <out dir>: the constraint census's counts. The probe is master with
# tests/constraint/census/counters.patch applied (tests/constraint/census/probe.sh builds it); each input is checked once at
# one worker with TEQ_CONSTRAINT_COUNTERS=1, its counters line and its call sites written to <out dir>/<input>.txt, and
# tests/constraint/census/sites.py classes the sites by tests/constraint/ledger/state-calls.tsv.
# The inputs: the gate's five instruction programs (tests/gate.sh, bench/programs.sh) and the five stress inputs.
set -u
cd "$(dirname "$0")/../../.." || exit 2
probe=${1:?usage: counters.sh <probe teq> <out dir>} out=${2:?usage: counters.sh <probe teq> <out dir>}
mkdir -p "$out" || exit 2
work=out/budget
. bench/programs.sh || { echo "counters: the programs could not be generated"; exit 1; }
inputs="depth_1 gview_1 core-only realistic-api realistic-frontend giv_4 gcx_64 lam_16 given_open_variable_joins singleton_union_wide"
status=0
for p in $inputs; do
  case $p in
    given_open_variable_joins|singleton_union_wide) args="tests/cases/$p.scala" ;;
    *) args=$(program_args "$p") ;;
  esac
  s=$(date +%s)
  # shellcheck disable=SC2086
  TEQ_THREADS=1 TEQ_CONSTRAINT_COUNTERS=1 timeout 900 "$probe" compiler check $args > /dev/null 2> "$out/$p.stderr"
  code=$?
  { echo "input $p exit $code seconds $(( $(date +%s) - s ))"; grep '^teq constraint ' "$out/$p.stderr"; } > "$out/$p.txt"
  grep -q '^teq constraint counters:' "$out/$p.txt" || { echo "counters: $p printed no counters"; status=1; }
  echo "$(head -1 "$out/$p.txt")"
done
python3 tests/constraint/census/sites.py "${COUNTERS_PATCH:-tests/constraint/census/counters.patch}" "$out" $inputs || status=1
exit $status
