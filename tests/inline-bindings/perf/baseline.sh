#!/usr/bin/env bash
# tests/inline-bindings/perf/baseline.sh <probe teq> <out dir>: the cost programs of perf/gen.py (15), each built to
# JavaScript by a probe binary with the expansion's counters (TEQ_TEST_INLINE_COUNTERS: the counters patch of the
# inline expansion's bindings, built apart; it is not in the tree) at 1 and 8 workers, by the substitution walk and by
# the copy measurement (TEQ_INLINE_MEASURE=copy): its counters, its seconds (the best of three), the output's bytes
# and the run's line, into <out dir>/table.tsv. perf/BASELINE.md is master's.
set -u
mkdir -p "$2"; T=$(readlink -f "$1"); O=$(readlink -f "$2")
cd "$(dirname "$0")/../../.." || exit 2
G=$O/gen; python3 -I -B tests/inline-bindings/perf/gen.py generate "$G" > "$O/gen.log" 2>&1 || { cat "$O/gen.log"; exit 2; }
progs=$(python3 -I -B tests/inline-bindings/perf/gen.py --list | cut -f1)
echo -e "program\tmode\tthreads\tseconds\tjs_bytes\trun\tcounters" > "$O/table.tsv"
for p in $progs; do
  for mode in walk copy; do
    for k in 1 8; do
      d=$O/runs/$p-$mode-$k; mkdir -p "$d"
      best=
      for i in 1 2 3; do
        rm -f "$d/counters.txt" "$d/x.js"
        s=$(date +%s.%N)
        if [ $mode = copy ]; then
          TEQ_INLINE_MEASURE=copy TEQ_TEST_INLINE_COUNTERS="$d/counters.txt" timeout 300 "$T" compiler build "$G/src/$p" --threads $k -o "$d/x.js" > "$d/build.log" 2>&1; rc=$?
        else
          TEQ_TEST_INLINE_COUNTERS="$d/counters.txt" timeout 300 "$T" compiler build "$G/src/$p" --threads $k -o "$d/x.js" > "$d/build.log" 2>&1; rc=$?
        fi
        e=$(date +%s.%N)
        t=$(python3 -c "print(round($e-$s,3))")
        if [ -z "$best" ] || python3 -c "import sys; sys.exit(0 if $t < $best else 1)"; then best=$t; fi
      done
      run=$( [ $rc = 0 ] && timeout 60 node "$d/x.js" 2>&1 | paste -sd '|' || echo "build exit $rc: $(head -1 "$d/build.log")")
      bytes=$( [ -f "$d/x.js" ] && wc -c < "$d/x.js" || echo -)
      ctr=$( [ -f "$d/counters.txt" ] && tr ' ' '=' < "$d/counters.txt" | paste -sd ' ' || echo none)
      echo -e "$p\t$mode\t$k\t$best\t$bytes\t$run\t$ctr" >> "$O/table.tsv"
    done
  done
done
echo "load $(cut -d' ' -f1-3 /proc/loadavg)" >> "$O/table.tsv"
