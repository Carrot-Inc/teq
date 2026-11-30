#!/usr/bin/env bash
# inferred-override.sh <base teq> <out dir> [<head teq>]
# INFERRED_FROM and INFERRED_TO select an inclusive, one-based slice. Resume in the
# same directory. Exit 75 means the time slice ended. After all slices, run
# python3 -I tests/support/inferred_override.py judge <out dir> (1 for differences; 2 where a record is invalid:
# missing, malformed, duplicate, of an unknown cell, or the oracle's or the harness's failure).
set -eu
base=$(realpath "${1:?base teq}") out=$(realpath -m "${2:?out dir}") head=
if [[ $# == 3 ]]; then head=$(realpath "$3"); fi
cd "$(dirname "$0")/../.."
helper=$PWD/tests/support/inferred_override.py
mkdir -p "$out/tmp"
exec 9>"$out/runner.lock"
flock -n 9 || { echo "inferred-override: runner active in $out" >&2; exit 2; }
export TMPDIR=$out/tmp TEQ_CACHE_DIR=$out/cache
timeout 30 python3 -I "$helper" selftest "$out/tmp"
timeout 30 python3 -I "$helper" gen "$out"
. tests/support/jars.sh
sl=$(scala_library_jar)
[[ ${sl##*/} == scala-library-3.8.4.jar && -f $sl ]] || { echo "missing scala-library 3.8.4" >&2; exit 2; }
boot=$HOME/.sbt/boot/scala-3.8.4
sbt=("$boot"/org.scala-sbt/sbt/*/)
bootcp='' lib=$sl
if [[ -d ${sbt[0]} && -f $boot/lib/scala3-compiler_3-3.8.4.jar && -f $boot/lib/scala-library.jar && -f $boot/lib/scala3-library_3-3.8.4.jar ]]; then
  bootcp="$boot/lib/*:${sbt[0]}*"
  lib="$boot/lib/scala-library.jar:$boot/lib/scala3-library_3-3.8.4.jar"
fi
for side in base ${head:+head}; do
  hash=$(sha256sum < "${!side}")
  if [[ -f $out/$side.sha256 && $(<"$out/$side.sha256") != "$hash" ]]; then
    echo "$side binary changed, use a fresh directory" >&2; exit 2
  fi
  echo "$hash" > "$out/$side.sha256"
done
mapfile -t names < <(cut -f1 "$out/cells.tsv")
first=${INFERRED_FROM:-1} last=${INFERRED_TO:-${#names[@]}}
(( first >= 1 && first <= last && last <= ${#names[@]} ))

record() {
  local step=$1 rc=0
  shift
  if [[ -s $step.exit && -f $step.out && -f $step.err ]]; then return 0; fi
  rm -f "$step.exit"
  LC_ALL=C timeout --foreground -v -k 2 45 "$@" > "$step.out" 2> "$step.err" || rc=$?
  echo "$rc" > "$step.exit.tmp"
  mv "$step.exit.tmp" "$step.exit"
}

teq_leg() {
  local binary=$1 src=$2 leg=$3 r=$4 d=$5
  if [[ $leg == jvm ]]; then
    record "$r/build" "$binary" compiler build "$src" --target jvm --std=scala-library --classpath "$sl" -o "$d/x.jar" --diagnostics "$r/build.diag.jsonl"
    if [[ $(<"$r/build.exit") == 0 ]]; then record "$r/run" java -Xverify:all -cp "$d/x.jar:$sl" TeqMain; fi
  elif [[ $leg == js ]]; then
    record "$r/build" "$binary" compiler build "$src" -o "$d/x.js" --diagnostics "$r/build.diag.jsonl"
    if [[ $(<"$r/build.exit") == 0 ]]; then record "$r/run" node "$d/x.js"; fi
  else
    record "$r/run" "$binary" interp "$src" --diagnostics "$r/run.diag.jsonl"
  fi
}

run_cell() {
  local cell=$1 src=$out/$1.scala side leg d r
  for side in scalac base ${head:+head}; do
    for leg in jvm js interp; do
      [[ $side != scalac || $leg == jvm ]] || continue
      r=$out/runs/$side/$leg/$cell d=$out/build/$side/$leg/$cell
      mkdir -p "$r" "$d"
      if [[ $side == scalac ]]; then
        if [[ -n $bootcp ]]; then
          record "$r/build" java -XX:TieredStopAtLevel=1 -XX:ActiveProcessorCount=2 -cp "$bootcp" dotty.tools.dotc.Main -color:never -classpath "$lib" -d "$d" "$src"
        else
          record "$r/build" scala-cli --power compile -S 3.8.4 --server=false --jvm system --workspace "$d/work" --scalac-option -color:never -d "$d/classes" "$src"
          d=$d/classes
        fi
        if [[ $(<"$r/build.exit") == 0 ]]; then record "$r/run" java -Xverify:all -cp "$d:$lib" "$cell.run"; fi
      else
        teq_leg "${!side}" "$src" "$leg" "$r" "$d"
      fi
    done
  done
}

wrappers=$(timeout 30 python3 -I "$helper" wrappers "$out" "$base")
while IFS= read -r wrapper; do
  for leg in jvm js interp; do
    r=${wrapper%/*}/$leg
    mkdir -p "$r"
    teq_leg "$wrapper" "$out/${names[0]}.scala" "$leg" "$r" "$r"
  done
done <<< "$wrappers"

export -f record teq_leg run_cell
export base head out sl lib bootcp
rc=0
printf '%s\n' "${names[@]:first-1:last-first+1}" | timeout -k 3 310 xargs -P 4 -n 1 bash -eu -c 'run_cell "$1"' _ || rc=$?
if [[ $rc == 124 || $rc == 137 ]]; then echo "inferred-override: slice timed out, resume in $out"; exit 75; fi
if (( rc )); then exit "$rc"; fi
echo "inferred-override: recorded cells $first through $last of ${#names[@]}"
if (( first == 1 && last == ${#names[@]} )); then exec timeout 30 python3 -I "$helper" judge "$out"; fi
