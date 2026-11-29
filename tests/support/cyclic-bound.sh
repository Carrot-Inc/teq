#!/usr/bin/env bash
# cyclic-bound.sh <base teq> <out dir> [<head teq>]
# Repeat the same command after exit 75 (slice complete). Four cells at once, 30 s per
# step. A completed table prints the judge's summary (0 = matches, 1 = differs, 2 = invalid).
# cyclic_bound.py gen|selftest|judge <out dir> can also be run separately.
set -euo pipefail
export LC_ALL=C
deadline=$(( $(date +%s) + 260 ))
base=$(realpath "${1:?base teq}") out=$(realpath -m "${2:?out dir}") head=${3:+$(realpath "$3")}
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
export TMPDIR=$out/tmp TEQ_CACHE_DIR=$out/cache
mkdir -p "$TMPDIR"
exec 9>"$out/runner.lock"
flock -n 9 || { echo "cyclic-bound: output directory is busy" >&2; exit 2; }
ulimit -c 0
py=$here/cyclic_bound.py
timeout 30 python3 -I "$py" selftest "$out"
timeout 30 python3 -I "$py" gen "$out"
for side in base ${head:+head}; do
  bin=${!side}
  [[ -f $bin && -x $bin ]] || { echo "missing binary: $bin" >&2; exit 2; }
  hash=$(sha256sum < "$bin")
  if [[ -f $out/$side.sha256 && $(< "$out/$side.sha256") != "$hash" ]]; then
    echo "$side changed; use a fresh output directory" >&2; exit 2
  fi
  echo "$hash" > "$out/$side.sha256"
done
if [[ -z $head && -f $out/head.sha256 ]]; then echo "supply the head binary to resume" >&2; exit 2; fi
. tests/support/jars.sh
sl=$(jar_of scala-library)
if [[ ! -f $sl ]]; then sl=$(scala_library_jar); fi
[[ -f $sl && $sl == */scala-library-3.8.4.jar ]] || { echo "missing scala-library 3.8.4" >&2; exit 2; }
S=$HOME/.sbt/boot/scala-3.8.4
boots=("$S"/org.scala-sbt/sbt/*/)
scalac_cp=
lib=$sl
if [[ -d ${boots[0]} && -f $S/lib/scala3-compiler_3-3.8.4.jar && -f $S/lib/scala-library.jar &&
      -f $S/lib/scala3-library_3-3.8.4.jar && -f $S/lib/tasty-core_3-3.8.4.jar ]]; then
  scalac_cp=$S/lib/*:${boots[0]}*
  lib=$S/lib/scala-library.jar:$S/lib/scala3-library_3-3.8.4.jar
else
  command -v scala-cli >/dev/null || { echo "missing scala-cli" >&2; exit 2; }
fi

# A ledger row commits the two streams only after the process has exited.
step() {
  local key=$1
  shift
  if [[ -v saved[$key] ]]; then rc=${saved[$key]}; return; fi
  if (( $(date +%s) >= deadline )); then touch "$out/partial"; exit 0; fi
  rc=0
  timeout -vk 1 30 "$@" > "$r/$key.out" 2> "$r/$key.err" || rc=$?
  printf '%s\t%s\n' "$key" "$rc" >> "$r/steps.tsv"
}
cell() {
  set -eu
  local name=$1 side r key rc bin
  local -A saved
  cd "$out/$name"
  for side in scalac base ${head:+head}; do
    r=$out/runs/$side/$name
    mkdir -p "$r"
    saved=()
    if [[ -f $r/steps.tsv ]]; then
      while IFS=$'\t' read -r key rc; do saved[$key]=$rc; done < "$r/steps.tsv"
    fi
    if [[ $side == scalac ]]; then
      mkdir -p "$r/classes"
      if [[ -n $scalac_cp ]]; then
        step build java -XX:-UsePerfData -cp "$scalac_cp" dotty.tools.dotc.Main -color:never -classpath "$lib" -d "$r/classes" Main.scala
      else
        step build scala-cli --power compile -S 3.8.4 --jvm system --server=false -q --scalac-option=-color:never -d "$r/classes" Main.scala
      fi
      if (( rc == 0 )); then step run java -XX:-UsePerfData -Xverify:all -cp "$r/classes:$lib" "$name.Main"; fi
      continue
    fi
    bin=${!side}
    step check "$bin" compiler check Main.scala
    if (( rc != 0 )); then continue; fi
    step jvm-build "$bin" compiler build Main.scala --target jvm --classpath "$sl" -o "$r/x.jar"
    if (( rc == 0 )); then step jvm-run java -XX:-UsePerfData -Xverify:all -cp "$r/x.jar:$sl" TeqMain; fi
    step js-build "$bin" compiler build Main.scala -o "$r/x.js"
    if (( rc == 0 )); then step js-run node "$r/x.js"; fi
    step interp "$bin" interp Main.scala
  done
}
export deadline out base head sl scalac_cp lib
export -f step cell
rm -f "$out/partial"
cut -f1 "$out/cells.tsv" | xargs -P 4 -n 1 bash -c 'cell "$1"' _ || exit 2
if [[ -f $out/partial ]]; then echo "cyclic-bound: slice complete; resume with the same command"; exit 75; fi
exec timeout 30 python3 -I "$py" judge "$out"
