#!/usr/bin/env bash
# tests/match-reducer/probe/counters.sh <probe teq> <out dir>: the match reducer's baseline counts (BASELINE.md). The
# probe is HEAD with counters.patch applied (probe.sh builds it). Each input is checked once at one worker with
# TEQ_MATCH_COUNTERS=1, its exit, seconds and counters line written to <out dir>/<input>.txt. The inputs: the gate's five
# instruction programs (tests/gate.sh, bench/programs.sh), bench/features.py's `mt` and `mtd` at 1, 4 and 16, the
# board's match-type cases (tests/scala3-typing, $SCALA3's tests) and this suite's probes of reduction and disjointness.
set -u
cd "$(dirname "$0")/../../.." || exit 2
probe=${1:?usage: counters.sh <probe teq> <out dir>} out=${2:?usage: counters.sh <probe teq> <out dir>}
mkdir -p "$out" || exit 2
work=out/budget
. bench/programs.sh || { echo "counters: the programs could not be generated"; exit 1; }
board="pos/match-type-disjoint-transitivity.scala pos/match-type-extract-matchalias.scala
pos/match-type-extract-path-dependent.scala neg/mt-scrutinee-widen.scala neg/mt-scrutinee-widen2.scala
neg/wildcard-match.scala"
probes="param_chain deep_disjoint down_40 recursive nested_550 bound_chain inference gadt member_dependent wild_cov-inferred
dj-long-bound dj-deep-argument"
status=0
one() {
  local name=$1; shift
  local s; s=$(date +%s)
  TEQ_THREADS=1 TEQ_MATCH_COUNTERS=1 timeout 900 "$probe" compiler check "$@" > /dev/null 2> "$out/$name.stderr"
  local code=$?
  { echo "input $name exit $code seconds $(( $(date +%s) - s ))"; grep '^teq match counters:' "$out/$name.stderr"; } > "$out/$name.txt"
  grep -q '^teq match counters:' "$out/$name.txt" || { echo "counters: $name printed no counters"; status=1; }
  head -1 "$out/$name.txt"
}
for p in depth_1 gview_1 core-only realistic-api realistic-frontend mt_1 mt_4 mt_16 mtd_1 mtd_4 mtd_16; do
  # shellcheck disable=SC2086
  one "$p" $(program_args "$p")
done
for t in $board; do
  f=${SCALA3:-../teq-ref/scala3}/tests/$t
  [ -f "$f" ] || { echo "counters: $f: no such file (SCALA3 names the scala3 checkout)"; status=1; continue; }
  one "board-$(basename "$t" .scala)" "$f"
done
for c in $probes; do one "case-$c" tests/match-reducer/cases/"$c"/*.scala; done
exit $status
