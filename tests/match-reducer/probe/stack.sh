#!/usr/bin/env bash
# tests/match-reducer/probe/stack.sh <probe teq> <out dir> [N ...]: the stack's number (BASELINE.md). The probe
# (probe.sh) checks `Down[N]` (the read's `down_520` with N for 520) at one worker with the reduction's nesting cap
# raised past N (TEQ_MATCH_MAX_DEPTH) and the disjointness caps lifted (TEQ_MATCH_DISJOINT_CAPS=off):
# - on the compiler's own stacks (1 GiB), for each N given (default a doubling ladder), stopping at the first N whose
#   check does not end with an exit of 0 or 1;
# - on stacks set to SMALL bytes (TEQ_MATCH_STACK, default 64 MiB): N doubled from 50000 until a check dies, then
#   halved between the last that passed and the first that died until the two are within 1%;
# - on stacks of four times SMALL: N just below and just above four times those two, to show the depth a level takes
#   is the same at another size (the number for 1 GiB is then the small one's times 1 GiB / SMALL);
# - `Loop[String]` (the read's `recursive`) on the compiler's own stacks, its stderr kept whole as <out dir>/Loop.stderr
#   (BASELINE.md shows it, and the stderr of the first small-stack check that died, <out dir>/Down<N>-<bytes>.stderr).
# Each line: the input, the stack (`own` or its bytes), the exit, the seconds and the last line the check printed on
# stderr. scalac's answer for both is RecursionOverflow, reported (tests/match-reducer/expected).
# Exit 0 with its measurement; 2 where the probe cannot start (its `--version`, or a check exiting 126 or 127: no
# compiler ran, no measurement); 1 where the run ends without one (no check passed on the compiler's own stacks, or
# the small stack's search found no pair of a passing and a dying N).
set -u
cd "$(dirname "$0")/../../.." || exit 2
probe=${1:?usage: stack.sh <probe teq> <out dir> [N ...]} out=${2:?usage: stack.sh <probe teq> <out dir> [N ...]}
shift 2
mkdir -p "$out" || exit 2
timeout 60 "$probe" --version > /dev/null 2>&1 || { echo "stack.sh: the probe $probe cannot start: no measurement" >&2; exit 2; }
ladder=${*:-520 1000 2000 4000 8000 16000 32000 64000 128000 256000 512000}
small=${SMALL:-67108864}
run() {
  local n=$1 stack=${2:-}
  local name="Down$n-${stack:-own}"
  cat > "$out/$name.scala" <<SCALA
import scala.compiletime.ops.int.S
object Probe { type Down[N <: Int] = N match { case 0 => String; case S[n] => Down[n] }; val x: Down[$n] = "ok" }
SCALA
  local s; s=$(date +%s)
  env TEQ_THREADS=1 TEQ_MATCH_MAX_DEPTH=$(( n * 4 + 1024 )) TEQ_MATCH_DISJOINT_CAPS=off ${stack:+TEQ_MATCH_STACK=$stack} \
    timeout 1800 "$probe" compiler check "$out/$name.scala" > "$out/$name.stdout" 2> "$out/$name.stderr"
  local code=$?
  echo "Down$n stack ${stack:-own} exit $code seconds $(( $(date +%s) - s )) last: $(grep -v '^\s*$' "$out/$name.stderr" | tail -1 | cut -c1-160)"
  if [ $code -eq 126 ] || [ $code -eq 127 ]; then
    echo "stack.sh: Down$n's check could not start (exit $code): no measurement" >&2
    exit 2
  fi
  [ $code -eq 0 ] || [ $code -eq 1 ]
}
own=0
for n in $ladder; do run "$n" || break; own=$(( own + 1 )); done
status=0
[ $own -gt 0 ] || { echo "stack.sh: no check passed on the compiler's own stacks: no measurement" >&2; status=1; }
lo= hi= n=50000
while [ -z "$hi" ] && [ $n -le 64000000 ]; do
  if run $n "$small"; then lo=$n; n=$(( n * 2 )); else hi=$n; fi
done
if [ -n "$lo" ] && [ -n "$hi" ]; then
  while [ $(( (hi - lo) * 100 )) -gt "$lo" ]; do
    mid=$(( (lo + hi) / 2 ))
    if run $mid "$small"; then lo=$mid; else hi=$mid; fi
  done
  echo "small stack $small: Down[$lo] passes, Down[$hi] dies"
  run $(( lo * 4 * 97 / 100 )) $(( small * 4 ))
  run $(( hi * 4 * 103 / 100 )) $(( small * 4 ))
else
  echo "stack.sh: the small stack's search found no passing and dying pair (passed ${lo:-none}, died ${hi:-none}): no measurement" >&2
  status=1
fi
cp tests/match-reducer/cases/recursive/Probe.scala "$out/Loop.scala"
s=$(date +%s)
TEQ_THREADS=1 TEQ_MATCH_MAX_DEPTH=100000000 TEQ_MATCH_DISJOINT_CAPS=off timeout 1800 "$probe" compiler check "$out/Loop.scala" > "$out/Loop.stdout" 2> "$out/Loop.stderr"
code=$?
echo "Loop stack own exit $code seconds $(( $(date +%s) - s )) last: $(grep -v '^\s*$' "$out/Loop.stderr" | tail -1 | cut -c1-160)"
if [ $code -eq 126 ] || [ $code -eq 127 ]; then echo "stack.sh: Loop's check could not start (exit $code)" >&2; exit 2; fi
exit $status
