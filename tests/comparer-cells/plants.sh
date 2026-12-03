#!/usr/bin/env bash
# tests/comparer-cells/plants.sh <probe teq>: the comparer's restore operations held red by their programs. The probe is
# this checkout's HEAD with tests/comparer-cells/plants.patch applied (tests/comparer-cells/probe.sh builds it): a plant
# removes one state operation when TEQ_PLANT_RESTORE names it, and with none named the probe is the head. Each row of
# tests/comparer-cells/plants.tsv pairs a plant with a program that holds it, a case of tests/cases or (errors/<name>)
# of tests/errors, judged by its suite's own runner (tests/run.sh, tests/run_errors.sh) at one worker and at eight: the
# program passes with no plant named and fails under its plant. A plant under which its program passes, or a program
# that fails with none, fails the run by name.
set -u
cd "$(dirname "$0")/../.." || exit 2
probe=${1:?usage: plants.sh <probe teq>}
[ -x "$probe" ] || { echo "plants: $probe is no executable" >&2; exit 2; }
probe=$(cd "$(dirname "$probe")" && pwd)/$(basename "$probe")
out=$(mktemp -d -p "${TMPDIR:-/tmp}" plants.XXXXXX) || exit 2
status=0
# The plants the patch names (its PLANTS list): a row naming another is refused before anything runs, as the probe
# would refuse it, which would read as a red.
known=$(sed -n '/^+pub const PLANTS/,/^+\];/p' tests/comparer-cells/plants.patch | grep -o '"[a-z_]*"' | tr -d '"')
[ -n "$known" ] || { echo "plants: no PLANTS list in tests/comparer-cells/plants.patch" >&2; exit 2; }
while IFS=$'\t' read -r plant program _; do
  case $plant in '#'*|'') continue ;; esac
  grep -qx "$plant" <<< "$known" || { echo "plants: $plant is no plant of the patch" >&2; exit 2; }
done < tests/comparer-cells/plants.tsv
# judge <plant or -> <program> <workers>: pass or fail, the runner's own line for the program; anything else (no line,
# a refused run) is neither and fails the run
judge() {
  local plant=$1 program=$2 workers=$3 env=(env -u TEQ_PLANT_RESTORE)
  [ "$plant" = - ] || env=(env TEQ_PLANT_RESTORE="$plant")
  case $program in
    errors/*)
      "${env[@]}" TEQ="$probe" TEQ_THREADS="$workers" TEQ_ERRORS="${program#errors/}" tests/run_errors.sh > "$out/run.log" 2>&1
      verdict out/errors-tests/results.txt "${program#errors/}" ;;
    *)
      "${env[@]}" TEQ="$probe" TEQ_TEST_OUT="$out/cases" TEQ_CASES="$program" tests/run.sh --threads="$workers" > "$out/run.log" 2>&1
      verdict "$out/cases/results.txt" "$program" ;;
  esac
}
verdict() { # <results.txt> <name>
  if grep -qs "^pass $2$" "$1"; then echo pass
  elif grep -qs "^fail $2"$'\t' "$1"; then echo fail
  else echo none
  fi
}
mkdir -p "$out/cases"
while IFS=$'\t' read -r plant program _; do
  case $plant in '#'*|'') continue ;; esac
  for workers in 1 8; do
    v=$(judge - "$program" $workers)
    if [ "$v" != pass ]; then
      echo "FAIL $program at $workers: $v with no plant named"
      status=1
    fi
    v=$(judge "$plant" "$program" $workers)
    case $v in
      fail) echo "red $plant: $program at $workers" ;;
      pass) echo "FAIL $plant: $program passes at $workers with the operation removed"; status=1 ;;
      *) echo "FAIL $plant: $program at $workers gave no verdict (see $out/run.log)"; status=1 ;;
    esac
  done
done < tests/comparer-cells/plants.tsv
[ $status = 0 ] && echo "comparer plants: every plant red, every program green with none" || echo "comparer plants: FAILED"
exit $status
