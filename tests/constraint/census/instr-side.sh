#!/usr/bin/env bash
# tests/constraint/census/instr-side.sh <binary> <program> <log>: one side of bench/instr-compare.sh's measurement of one
# of its programs, as its `one` does it (TEQ_THREADS=1, a jar cache of the binary's own per program under
# out/instr-cache, cachegrind's instruction references), the cache warmed by one plain run first. Prints
# "<program> <version> <I refs> <seconds>". A side a command: the whole comparison does not fit six minutes.
cd "$(dirname "$0")/../../.." || exit 2
bin=$1 prog=$2 log=$3
work=out/budget
. bench/programs.sh || { echo "the programs could not be generated"; exit 1; }
[[ " $programs " == *" $prog "* ]] || { echo "$prog: not among the programs here"; exit 1; }
version=$("$bin" --version 2> /dev/null | tr -c 'A-Za-z0-9.\n' '-' | tr -d '\n')
args=$(program_args "$prog")
cache=out/instr-cache/$version/$prog
mkdir -p "$cache"
s=$(date +%s)
# shellcheck disable=SC2086
TEQ_THREADS=1 TEQ_CACHE_DIR=$cache "$bin" compiler check $args > /dev/null 2>&1 || { echo "$prog $version: the warming check failed"; exit 1; }
# shellcheck disable=SC2086
TEQ_THREADS=1 TEQ_CACHE_DIR=$cache valgrind --tool=cachegrind --cache-sim=no --cachegrind-out-file=/dev/null --log-file="$log" "$bin" compiler check $args > /dev/null 2>&1 || { echo "$prog $version: the counted check failed"; exit 1; }
echo "$prog $version $(awk '/I +refs:/ {gsub(",", "", $NF); print $NF}' "$log") $(( $(date +%s) - s ))"
