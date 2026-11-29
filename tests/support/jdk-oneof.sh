#!/usr/bin/env bash
# jdk-oneof.sh <base teq> <out dir> [<head teq>]
# Use a separate output directory for JDK_ONEOF_KIND=static (default) or instance.
# Resume in the same directory. JDK_ONEOF_FROM and JDK_ONEOF_TO select an inclusive,
# one-based slice. After slices, run jdk_oneof.py judge <out dir> on the whole table.
set -eu
base=$(realpath "${1:?base teq}") out=$(realpath -m "${2:?out dir}") head=
if [[ $# == 3 ]]; then head=$(realpath "$3"); fi
cd "$(dirname "$0")/../.."
helper=$PWD/tests/support/jdk_oneof.py
kind=${JDK_ONEOF_KIND:-static}
case $kind in
  static) generator=gen ;;
  instance) generator=gen-instance ;;
  *) echo "jdk-oneof: unknown kind $kind" >&2; exit 2 ;;
esac
mkdir -p "$out"/{build/scalac,runs,tmp}
export TMPDIR="$out/tmp" TEQ_CACHE_DIR="$out/teq-cache"
. tests/support/jars.sh
sl=$(scala_library_jar)
[[ ${sl##*/} == scala-library-3.8.4.jar && -f $sl ]] || { echo "jdk-oneof: missing scala-library 3.8.4" >&2; exit 2; }
boot=$HOME/.sbt/boot/scala-3.8.4
sbt=("$boot"/org.scala-sbt/sbt/*/)
lib=$sl
if [[ -d ${sbt[0]} && -f $boot/lib/scala-library.jar ]]; then
  lib=$boot/lib/scala-library.jar:$boot/lib/scala3-library_3-3.8.4.jar
  scalac=(java -cp "$boot/lib/*:${sbt[0]}*" dotty.tools.dotc.Main -classpath "$lib" -color:never)
else
  scalac=(scala-cli compile -S 3.8.4 --server=false --jvm system --scalac-option -color:never)
fi

timeout 120 python3 -I "$helper" "$generator" "$out" --resume
for side in base ${head:+head}; do
  hash=$(sha256sum < "${!side}")
  if [[ -f $out/$side.sha256 && $(<"$out/$side.sha256") != "$hash" ]]; then
    echo "jdk-oneof: $side binary changed in $out" >&2; exit 2
  fi
  echo "$hash" > "$out/$side.sha256"
done
mapfile -t cells < <(cut -f1 "$out/cells.tsv")
first=${JDK_ONEOF_FROM:-1} last=${JDK_ONEOF_TO:-${#cells[@]}}
(( first >= 1 && first <= last && last <= ${#cells[@]} ))
selected=("${cells[@]:first-1:last-first+1}")

complete() { [[ -s $1.exit && -f $1.out && -f $1.err ]]; }
record() {
  local prefix=$1 seconds=$2 rc=0
  shift 2
  rm -f "$prefix.exit"
  LC_MESSAGES=C timeout -v -k 5 "$seconds" "$@" > "$prefix.out" 2> "$prefix.err" || rc=$?
  echo "$rc" > "$prefix.exit.tmp"
  mv "$prefix.exit.tmp" "$prefix.exit"
}

batch() {
  local names=("$@") sources=() retry=() cell record_dir log rc
  log=$(mktemp -d "$out/build/batch.XXXXXX")/build
  for cell in "${names[@]}"; do sources+=("$out/$cell.scala"); done
  record "$log" 120 "${scalac[@]}" -d "$out/build/scalac" "${sources[@]}"
  rc=$(<"$log.exit")
  local expired=0
  if [[ $rc == 124 ]] || { [[ $rc == 137 ]] && grep -q '^timeout: sending signal' "$log.err"; }; then expired=1; fi
  if (( expired && ${#names[@]} > 1 )); then
    local half=$((${#names[@]} / 2))
    batch "${names[@]:0:half}"
    batch "${names[@]:half}"
    return
  fi
  for cell in "${names[@]}"; do
    record_dir=$out/runs/scalac/$cell
    if (( rc && !expired )) && ! grep -Eq "^-- .*Error: .*/?$cell\.scala:[0-9]+:" "$log.err" "$log.out"; then
      retry+=("$cell")
      continue
    fi
    mkdir -p "$record_dir"
    rm -f "$record_dir/build.exit"
    for ext in out err exit; do ln -f "$log.$ext" "$record_dir/build.$ext"; done
  done
  if (( ${#retry[@]} == ${#names[@]} )); then
    echo "jdk-oneof: unattributed scalac failure, see $log.err" >&2; exit 2
  fi
  if (( ${#retry[@]} )); then batch "${retry[@]}"; fi
}

pending=()
for cell in "${selected[@]}"; do
  if ! complete "$out/runs/scalac/$cell/build"; then pending+=("$cell"); fi
done
if (( ${#pending[@]} )); then batch "${pending[@]}"; fi

disassemble() (
  local prefix=$1 dir=$2
  if complete "$prefix" && [[ $(<"$prefix.exit") == 0 ]]; then return; fi
  shopt -s globstar nullglob
  local classes=("$dir"/**/*.class)
  record "$prefix" 30 javap -c -p "${classes[@]}"
)

run_cell() {
  local cell=$1 r=$out/runs/scalac/$1 side target dir dest src=$out/$1.scala
  if [[ $(<"$r/build.exit") == 0 ]]; then
    disassemble "$r/javap" "$out/build/scalac/$cell"
    for n in 1 2; do
      complete "$r/run$n" || record "$r/run$n" 20 java -Djava.io.tmpdir="$TMPDIR" -cp "$out/build/scalac:$lib" "$cell.Main"
    done
  fi
  for side in base ${head:+head}; do
    for target in jvm js interp; do
      r=$out/runs/$side/$target/$cell
      mkdir -p "$r"
      if [[ $target == interp ]]; then
        complete "$r/run" || record "$r/run" 30 "${!side}" interp "$src"
        continue
      fi
      dir=$out/build/$side/$cell
      mkdir -p "$dir"
      if [[ $target == jvm ]]; then
        dest=$dir/jvm
        complete "$r/build" || record "$r/build" 30 "${!side}" compiler build "$src" --target jvm --classpath "$sl" -o "$dest"
        if [[ $(<"$r/build.exit") == 0 ]]; then
          disassemble "$r/javap" "$dest"
          complete "$r/run" || record "$r/run" 20 java -Djava.io.tmpdir="$TMPDIR" -cp "$dest:$sl" TeqMain
        fi
      else
        dest=$dir/x.js
        complete "$r/build" || record "$r/build" 30 "${!side}" compiler build "$src" -o "$dest"
        if [[ $(<"$r/build.exit") == 0 ]] && ! complete "$r/run"; then
          record "$r/run" 20 node "$dest"
        fi
      fi
    done
  done
}

export -f run_cell complete record disassemble
export out base head sl lib
printf '%s\n' "${selected[@]}" | xargs -P 4 -n 1 bash -eu -c 'run_cell "$1"' _
if (( first == 1 && last == ${#cells[@]} )); then
  exec timeout 60 python3 -I "$helper" judge "$out"
fi
echo "jdk-oneof: recorded cells $first through $last of ${#cells[@]}"
