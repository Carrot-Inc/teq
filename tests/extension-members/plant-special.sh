#!/usr/bin/env bash
# tests/extension-members/plant-special.sh [<teq>]: special.py's plants, each on a copy holding one cell and, where it
# says so, its kept records (a run of special.py first).
#   control:  0 the exported extension cell (special/sjs/export_extension) and its records, unchanged: green
#             2c the watch cell export_added and its records, unchanged: green (plant 2's own control: a red after the
#                edit counts only where the unchanged copy was green)
#             4.0 export_added with no records, made again: green
#   binding:  1 export_extension's source changed (x+y becomes x+y+1), its records kept: red, stale
#             7 the oracle changed (scalac/Multi.scala), export_extension's records kept: red, stale
#             2 export_added's edit (b.after) changed, its records kept: red, stale
#   digest:   3 a wrong watch row holds its digest: export_added made wrong in the copy alone (its special.py appends a
#               line to the fresh build's output before comparing), its row written by a first run, its records made
#               again by a second: green, the same wrong value
#   protocol: 4.1 the watch leg without the empty line after its `build`: red (the build not answered before `quit`)
#   tool:     5 a teq that cannot start (a launcher exiting 127), export_extension's teq records made again: red, VOID,
#               no refusal
#   oracle:   6 a scala-cli that cannot fetch (it exits 1 without a compiler's errors), export_extension with no records:
#               red, VOID (the oracle NOT RUN), no wrong acceptance
# The last line counts the plants of each kind that went as they must: "special plants: control 3 green; binding 3 red;
# digest 1 held; protocol 1 red; tool 1 red; oracle 1 red"; exits 1 when any went otherwise.
cd "$(dirname "$0")/../.." || exit 2
T=$PWD/tests/extension-members O=$PWD/out/extension-members
M=${1:-${TEQ:-$PWD/target/release/teq}}
c=export_extension; wc=export_added
[ -d "$O/work-special-tree/sjs_$c" ] && [ -d "$O/work-special-tree/watch_$wc" ] || { echo "plant-special: no records of a run (run tests/extension-members/run.sh first)"; exit 1; }
declare -A good
good[control]=0; good[binding]=0; good[digest]=0; good[protocol]=0; good[tool]=0; good[oracle]=0
bad=0
tally() { if [ "$2" = 1 ]; then good[$1]=$((good[$1] + 1)); else bad=1; echo "  ^ plant went otherwise"; fi; }
# a copy holding one cell (<kind> <id>) and, with "records", its kept records
copy() {
  W=$(mktemp -d)
  mkdir -p $W/tests/extension-members/special/sjs $W/tests/extension-members/special/mod $W/tests/extension-members/special/watch $W/out/extension-members/work-special-tree
  cp $T/special.py $T/jvm.py $W/tests/extension-members/ && cp -r $T/scalac $W/tests/extension-members/ && cp -r $T/special/$1/$2 $W/tests/extension-members/special/$1/
  local p; p=$([ $1 = sjs ] && echo sjs || echo watch)
  [ "$3" = records ] && cp -r $O/work-special-tree/${p}_$2 $W/out/extension-members/work-special-tree/
  grep "^${p}_$2	" $T/expected-special.tsv > $W/tests/extension-members/expected-special.tsv
}
run() { (cd $W && ${PATH_PREFIX:+env PATH="$PATH_PREFIX:$PATH"} python3 tests/extension-members/special.py ${1:-$M} tree $2 > out.txt 2>&1; echo $? > rc); }
# a copy is removed by its mktemp name, under any TMPDIR
done_copy() { case "$W" in */tmp.??????????) rm -rf -- "$W" ;; esac; }
say() { echo "$1: exit $(cat $W/rc): $(grep -E "${2:-^special}" $W/out.txt | tr -s ' \t' ' ' | tr '\n' ' ' | cut -c1-240)"; }
copy sjs $c records; run; say 0; [ "$(cat $W/rc)" = 0 ] && tally control 1 || tally control 0; done_copy
copy sjs $c records; sed -i 's/= x+y$/= x+y+1/' $W/tests/extension-members/special/sjs/$c/Main.scala
if cmp -s $T/special/sjs/$c/Main.scala $W/tests/extension-members/special/sjs/$c/Main.scala; then echo "plant 1 did not apply"; tally binding 0
else run; say 1; [ "$(cat $W/rc)" = 1 ] && grep -q 'stale [1-9]' $W/out.txt && tally binding 1 || tally binding 0; fi; done_copy
copy sjs $c records; echo "// planted" >> $W/tests/extension-members/scalac/Multi.scala; run; say 7
[ "$(cat $W/rc)" = 1 ] && grep -q 'stale [1-9]' $W/out.txt && tally binding 1 || tally binding 0; done_copy
copy watch $wc records; run; say 2c; c2=$(cat $W/rc); [ "$c2" = 0 ] && tally control 1 || tally control 0
echo "// planted" >> $W/tests/extension-members/special/watch/$wc/b.after; run; say 2
[ "$c2" = 0 ] && [ "$(cat $W/rc)" = 1 ] && grep -q 'stale 1;' $W/out.txt && tally binding 1 || tally binding 0; done_copy
copy watch $wc
python3 - $W/tests/extension-members/special.py <<'PY' || echo "plant 3 did not apply"
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text()
old = '    same = (w / "session.js").read_bytes() == (w / "fresh.js").read_bytes()\n'
assert s.count(old) == 1
p.write_text(s.replace(old, '    (w / "fresh.js").write_text((w / "fresh.js").read_text() + "// planted\\n")\n' + old))
PY
run "" --write-expected; first=$(grep -P "^watch_$wc\t" $W/tests/extension-members/expected-special.tsv | cut -f3)
case "$W" in */tmp.??????????) rm -rf -- "$W/out/extension-members/work-special-tree" ;; esac
[ -e "$W/out/extension-members/work-special-tree" ] && { echo "plant 3: the first run's records were not removed"; first=; }
run; second=$(grep -P "^watch_$wc\t" $W/out.txt | cut -f3); echo "3: exit $(cat $W/rc): first run ${first:-none}; second run ${second:-none}"
case "$first" in "wrong value "?*) [ "$(cat $W/rc)" = 0 ] && [ "$first" = "$second" ] && tally digest 1 || tally digest 0 ;; *) echo "plant 3 did not apply: the row is not wrong"; tally digest 0 ;; esac; done_copy
for k in 0 1; do
  copy watch $wc
  if [ $k = 1 ]; then
    python3 - $W/tests/extension-members/special.py <<'PY' || echo "plant 4 did not apply"
import sys
from pathlib import Path
p = Path(sys.argv[1]); s = p.read_text()
old = 'build = f\'echo "build {src / "b.scala"}"; echo; \''
assert s.count(old) == 1
p.write_text(s.replace(old, 'build = f\'echo "build {src / "b.scala"}"; \''))
PY
  fi
  run; say 4.$k "^watch_$wc|^special"
  if [ $k = 0 ]; then [ "$(cat $W/rc)" = 0 ] && tally control 1 || tally control 0; else [ "$(cat $W/rc)" = 1 ] && grep -qP "^watch_$wc\tsession-vs-fresh\twrong value timeout" $W/out.txt && tally protocol 1 || tally protocol 0; fi
  done_copy
done
copy sjs $c records; rm -f $W/out/extension-members/work-special-tree/sjs_$c/js-*.json
printf '#!/bin/sh\necho "planted: compiler cannot start" >&2\nexit 127\n' > $W/teq-cannot-start; chmod +x $W/teq-cannot-start
run $W/teq-cannot-start --redo-stale; say 5 "^sjs_$c|^special"
[ "$(cat $W/rc)" = 1 ] && grep -qP "^sjs_${c}\tjs-dev\tVOID" $W/out.txt && ! grep -qP "^sjs_${c}\tjs-dev\trefused" $W/out.txt && tally tool 1 || tally tool 0; done_copy
copy sjs $c; mkdir -p $W/fakebin; printf '#!/bin/sh\necho "planted: could not fetch org.scala-js:scalajs-library" >&2\nexit 1\n' > $W/fakebin/scala-cli; chmod +x $W/fakebin/scala-cli
PATH_PREFIX=$W/fakebin run; say 6 "^sjs_$c|^special"
[ "$(cat $W/rc)" = 1 ] && grep -qP "^sjs_${c}\tjs-dev\tVOID" $W/out.txt && ! grep -qP "^sjs_${c}\tjs-dev\twrong acceptance" $W/out.txt && tally oracle 1 || tally oracle 0; done_copy
echo "special plants: control ${good[control]} green; binding ${good[binding]} red; digest ${good[digest]} held; protocol ${good[protocol]} red; tool ${good[tool]} red; oracle ${good[oracle]} red"
[ $bad = 0 ] || { echo "special plants: FAILED"; exit 1; }
