#!/usr/bin/env bash
# tests/extension-members/plant.sh [<teq>]: run.py's plants, each on a fresh copy of the table holding three cells and
# their kept records (a run of run.py first: out/extension-members): p1_01_abstract_overload with its twin (scalac
# accepts it), p1_03_abstract_plain_impl (scalac refuses it) and design_own_05_plain_overload with its twin (scalac
# accepts it, teq refuses it), with expected.tsv cut to them, and prs_ov_same_override with its twin (a `descriptors`
# cell: its JVM classes' descriptors against scalac's, right on master). With PLANT_REMAKE=1 the copy's records are made again by
# the harness under test first (`--redo-stale`), so that the plants can run against another harness's run.py and gen.py
# (their own control: the harness before a fix must fail the fix's plant).
#   control:    0 unchanged: green (exit 0)
#   binding:    1 a cell's source changed under its kept records (B's `f` on an Int returns 11): red, the stale record
#                 named
#               5 a stale record of a cell teq refuses (its JavaScript record's `src` changed): red, the stale named
#               8 the cell's scalac flags changed in cells.tsv (`-Werror` appended), its records kept: red, stale named
#              11 the oracle changed (scalac/Multi.scala), the records kept: red, stale named
#   oracle:     2 a twin's oracle removed (its scalac line and digest gone): red, VOID counted
#   judging:    3 a wrong value (the kept JavaScript record's output changed, its digests kept): red, the deviation
#               4 a wrong acceptance (the refused cell's JavaScript build made to succeed, digests kept): red, named
#               6 a changed result of a cell teq refuses (its JavaScript build made to succeed, printing 123456789):
#                 red, not "refused"
#   tool:       7 a teq that cannot start (a launcher exiting 127), the teq records made again: red, VOID, no refusal
#              12 a bare `java` launch planted in run.py: tests/support/jvm.py's check red (its unplanted copy green), the
#                 line named
#              13 a shell line launching scala-cli planted in special.py (`["bash", "-c", "scala-cli ..."]`): the check
#                 red, the line named
#   membership: 9 a new cell, on no list, whose one entry was not found: red, VOID, the cell named
#              10 a program whose comment names a decoy entry, made into cells by gen.py: it has its one entry
#   descriptors: 14 a descriptor changed in the kept descriptors record: red, a wrong value other than the listed one
#               15 run.py's bytes changed (a comment appended), the records kept: red, the descriptors record stale
#                  named (it reads javap's text by run.py's own functions)
#               16 a javap that cannot start (a launcher exiting 1 first on PATH), the descriptors record removed: red,
#                  VOID, no record kept
#               17 the JVM name under a target name renamed in teq's jar (prs_ov_target_name_override: C's `g` made `h`,
#                  the code review's mutate-target-jar.py), the descriptors record removed: red, a wrong value
#               18 a setter's JVM name renamed in teq's jar (prs_ovr_11_setter: C's `x_$eq` made `y_$eq`): red
#               19 an operator's encoded name renamed in teq's jar (prs_ov_operator_name_override: C's `$plus` made
#                  `$plvs`): red
# The last line counts the plants of each kind that went as they must: "plants: control 1 green; binding 4 red; oracle
# 1 red; judging 3 red; tool 3 red; membership 2 red; descriptors 6 red"; exits 1 when any went otherwise.
cd "$(dirname "$0")/../.." || exit 2
ROOT=$PWD T=$PWD/tests/extension-members O=$PWD/out/extension-members
M=${1:-${TEQ:-$PWD/target/release/teq}}
a=p1_01_abstract_overload; n=p1_03_abstract_plain_impl; r=design_own_05_plain_overload; d=prs_ov_same_override
tn=prs_ov_target_name_override; st=prs_ovr_11_setter; op=prs_ov_operator_name_override
for c in $a $n $r $d $tn $st $op; do [ -d "$O/work-tree/$c" ] || { echo "plant: no records of $c in $O (run tests/extension-members/run.sh first)"; exit 1; }; done
BASE=$(mktemp -d)
mkdir -p $BASE/tests/extension-members/scalac $BASE/out/extension-members/cells $BASE/out/extension-members/work-tree $BASE/out/extension-members/scalac
mkdir -p $BASE/tests/support && cp tests/support/jvm.py tests/support/jvm-log.opts tests/support/jvm.sh $BASE/tests/support/
cp $T/run.py $T/gen.py $T/special.py $BASE/tests/extension-members/ && cp $T/scalac/Multi.scala $BASE/tests/extension-members/scalac/
for c in $a ${a}__twin $n $r ${r}__twin $d ${d}__twin $tn ${tn}__twin $st ${st}__twin $op ${op}__twin; do cp -r $O/cells/$c $BASE/out/extension-members/cells/ && cp -r $O/work-tree/$c $BASE/out/extension-members/work-tree/; done
python3 - "$O" "$T" "$BASE" "$a" "$n" "$r" "$d" "$tn" "$st" "$op" <<'PY'
import json, sys
from pathlib import Path
O, T, W, a, n, r, d = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4], sys.argv[5], sys.argv[6], sys.argv[7]
more = sys.argv[8:]
keep = (a, a + "__twin", n, r, r + "__twin", d, d + "__twin") + tuple(x + t for x in more for t in ("", "__twin"))
WO = W / "out" / "extension-members"
m = json.loads((O / "cells" / "manifest.json").read_text())
(WO / "cells" / "manifest.json").write_text(json.dumps({c: m[c] for c in (a, n, r, d, *more)}))
(WO / "cells" / "cells.tsv").write_text("".join(l.replace(str(O / "cells"), str(WO / "cells")) + "\n"
                                               for l in (O / "cells" / "cells.tsv").read_text().splitlines() if l.split("\t")[0] in keep))
lines, digests = [], {}
for root in [O / "scalac"] + sorted(O.glob("scalac-redo-*")):
    d = json.loads((root / "digests.json").read_text()) if (root / "digests.json").exists() else {}
    for l in (root / "scalac.tsv").read_text().splitlines():
        if l.split("\t")[0] in keep:
            lines.append(l)
            digests[l.split("\t")[0]] = d.get(l.split("\t")[0])
(WO / "scalac" / "scalac.tsv").write_text("".join(l + "\n" for l in lines))
(WO / "scalac" / "digests.json").write_text(json.dumps(digests))
(W / "tests" / "extension-members" / "expected.tsv").write_text(
    "".join(l + "\n" for l in (T / "expected.tsv").read_text().splitlines() if l.split("\t")[0] in keep))
PY
if [ "${PLANT_REMAKE:-}" = 1 ]; then
  (cd $BASE && python3 tests/extension-members/run.py $M tree --redo-stale > remake.txt 2>&1)
  echo "records made again by this harness: $(grep -E 'deviations|^  VOID' $BASE/remake.txt | tr -s ' ' | tr '\n' ' ')"
fi
copy() { W=$(mktemp -d); cp -r $BASE/. $W/; rm -f $W/remake.txt; }
run() { (cd $W && python3 tests/extension-members/run.py ${1:-$M} tree > out.txt 2>&1; echo $? > rc); }
# a copy is removed by its mktemp name, under any TMPDIR
done_copy() { case "$W" in */tmp.??????????) rm -rf -- "$W" ;; esac; }
rec() { echo "$W/out/extension-members/work-tree/$1/$2.json"; }
declare -A good
good[control]=0; good[binding]=0; good[oracle]=0; good[judging]=0; good[tool]=0; good[membership]=0; good[descriptors]=0
tally() { if [ "$2" = 1 ]; then good[$1]=$((good[$1] + 1)); else bad=1; echo "  ^ plant went otherwise"; fi; }
bad=0
copy; run; x=$(cat $W/rc); echo "0 control: exit $x: $(grep -E 'deviations|^  VOID|stale' $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 0 ] && tally control 1 || tally control 0; done_copy
copy; sed -i 's/extension (x: Int) def f: Int = 10/extension (x: Int) def f: Int = 11/' $W/out/extension-members/cells/$a/Main.scala; run; x=$(cat $W/rc)
echo "1 source changed, records kept: exit $x: $(grep -E 'stale' $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q "stale.*$a" $W/out.txt && tally binding 1 || tally binding 0; done_copy
copy; python3 - "$(rec $r js)" <<'PY'
import json, sys
from pathlib import Path
f = Path(sys.argv[1]); j = json.loads(f.read_text()); j["src"] = "planted-stale-record"; f.write_text(json.dumps(j))
PY
run; x=$(cat $W/rc); echo "5 a stale record of a cell teq refuses: exit $x: $(grep -E 'stale' $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q "stale.*$r js" $W/out.txt && tally binding 1 || tally binding 0; done_copy
copy; python3 - "$W/out/extension-members/cells/cells.tsv" "$a" <<'PY'
import sys
from pathlib import Path
p, a = Path(sys.argv[1]), sys.argv[2]
out = []
for l in p.read_text().splitlines():
    f = l.split("\t")
    if f[0] in (a, a + "__twin"):
        f[3] = (f[3] + " -Werror").strip()
    out.append("\t".join(f))
p.write_text("\n".join(out) + "\n")
PY
run; x=$(cat $W/rc); echo "8 scalac flags changed, records kept: exit $x: $(grep -E 'stale' $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q "stale.*$a" $W/out.txt && tally binding 1 || tally binding 0; done_copy
copy; echo "// planted" >> $W/tests/extension-members/scalac/Multi.scala; run; x=$(cat $W/rc)
echo "11 the oracle changed (scalac/Multi.scala), records kept: exit $x: $(grep -E 'stale' $W/out.txt | tr -s ' ' | tr '\n' ' ' | cut -c1-160)"
[ "$x" = 1 ] && grep -q "stale.*$a" $W/out.txt && tally binding 1 || tally binding 0; done_copy
copy; python3 - "$W" "$a" <<'PY'
import json, sys
from pathlib import Path
WO, a = Path(sys.argv[1]) / "out" / "extension-members", sys.argv[2]
tw = a + "__twin"
for root in [WO / "scalac"] + sorted(WO.glob("scalac-redo-*")):
    p = root / "scalac.tsv"; p.write_text("".join(l + "\n" for l in p.read_text().splitlines() if l.split("\t")[0] != tw))
    d = root / "digests.json"
    if d.exists():
        j = json.loads(d.read_text()); j.pop(tw, None); d.write_text(json.dumps(j))
(WO / "work-tree" / tw / "scalac.run.json").unlink()
PY
run; x=$(cat $W/rc); echo "2 a twin's oracle removed: exit $x: $(grep -E '^  VOID|twins:' $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q '^  VOID [1-9]' $W/out.txt && tally oracle 1 || tally oracle 0; done_copy
copy; python3 - "$(rec $a js)" <<'PY'
import json, sys
from pathlib import Path
f = Path(sys.argv[1]); j = json.loads(f.read_text()); j["out"] = "10\n21\n"; f.write_text(json.dumps(j))
PY
run; x=$(cat $W/rc); echo "3 a wrong value: exit $x: $(grep -E "$a js" $W/out.txt | tr -s ' ')"
[ "$x" = 1 ] && grep -q "$a js: wrong value [0-9a-f]*, the list says wrong value" $W/out.txt && tally judging 1 || tally judging 0; done_copy
copy; python3 - "$(rec $n js)" <<'PY'
import json, sys
from pathlib import Path
f = Path(sys.argv[1]); j = json.loads(f.read_text()); j["build"]["rc"] = 0; j["rc"] = 0; j["out"] = ""; f.write_text(json.dumps(j))
PY
run; x=$(cat $W/rc); echo "4 a wrong acceptance: exit $x: $(grep -E "$n js" $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q "$n js: wrong acceptance, the list says refused as scalac" $W/out.txt && tally judging 1 || tally judging 0; done_copy
copy; python3 - "$(rec $r js)" <<'PY'
import json, sys
from pathlib import Path
f = Path(sys.argv[1]); j = json.loads(f.read_text()); j["build"]["rc"] = 0; j["rc"] = 0; j["out"] = "123456789\n"; f.write_text(json.dumps(j))
PY
run; x=$(cat $W/rc); echo "6 a changed result of a cell teq refuses: exit $x: $(grep -E "$r js" $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q "$r js: wrong value [0-9a-f]*, the list says refused" $W/out.txt && tally judging 1 || tally judging 0; done_copy
copy; printf '#!/bin/sh\necho "planted: compiler cannot start" >&2\nexit 127\n' > $W/teq-cannot-start; chmod +x $W/teq-cannot-start
for c in $n $r ${r}__twin; do for l in interp js jvm check; do rm -f "$(rec $c $l)"; done; done
(cd $W && python3 tests/extension-members/run.py $W/teq-cannot-start tree --redo-stale > out.txt 2>&1; echo $? > rc); x=$(cat $W/rc)
echo "7 a teq that cannot start: exit $x: $(grep -E "^  VOID|$n js|$r js" $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q "$n js: VOID, the list says refused as scalac" $W/out.txt && grep -q "$r js: VOID, the list says refused" $W/out.txt && tally tool 1 || tally tool 0; done_copy
copy; mkdir -p $W/out/extension-members/cells/planted_noentry && printf 'class C:\n  def f: Int = 1\n' > $W/out/extension-members/cells/planted_noentry/Main.scala
python3 - "$W/out/extension-members/cells/manifest.json" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1]); m = json.loads(p.read_text())
m["planted_noentry"] = {"sources": ["planted"], "files": ["Main.scala"], "macro": False, "entry": None}
p.write_text(json.dumps(m))
PY
run; x=$(cat $W/rc); echo "9 a new cell without its one entry, on no list: exit $x: $(grep -E '^  VOID|^table' $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -qP "^planted_noentry\tVOID\t.*no single entry found" $W/out/extension-members/tree.tsv && tally membership 1 || tally membership 0; done_copy
copy; mkdir -p $W/tests/extension-members/programs/planted_decoy && printf 'planted\n' > $W/tests/extension-members/programs/planted_decoy/sources.txt
printf 'class C:\n  extension (x: Int) def f: Int = x + 10\n// @main def decoy0(): Unit = ()\nval s = "@main def decoy1(): Unit = ()"\nobject Main:\n  def main(args: Array[String]): Unit = println(new C().f(1))\n' > $W/tests/extension-members/programs/planted_decoy/Main.scala
(cd $W && python3 tests/extension-members/gen.py $W/gen-out > gen.txt 2>&1)
e=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['planted_decoy']['entry'])" $W/gen-out/manifest.json 2>/dev/null)
echo "10 a program naming a decoy entry in a comment and a string: its entry ${e:-none}"
[ "$e" = Main ] && tally membership 1 || tally membership 0; done_copy
copy; python3 tests/support/jvm.py --check $W/tests/extension-members/run.py $W/tests/extension-members/special.py > $W/l0.txt 2>&1; x0=$?
printf '\nimport subprocess\nsubprocess.run(["java", "-version"])\n' >> $W/tests/extension-members/run.py
python3 tests/support/jvm.py --check $W/tests/extension-members/run.py $W/tests/extension-members/special.py > $W/l1.txt 2>&1; x1=$?
echo "12 a bare java launch planted in run.py: unplanted exit $x0, planted exit $x1: $(grep -E 'does not go through' $W/l1.txt | tr '\n' ' ' | cut -c1-200)"
[ "$x0" = 0 ] && [ "$x1" = 1 ] && grep -q "run.py:[0-9]*: a launch that does not go through" $W/l1.txt && tally tool 1 || tally tool 0; done_copy
copy; printf '\nsh(["bash", "-c", "scala-cli --power compile Main.scala"], HERE, 60)\n' >> $W/tests/extension-members/special.py
python3 tests/support/jvm.py --check $W/tests/extension-members/run.py $W/tests/extension-members/special.py > $W/l1.txt 2>&1; x1=$?
echo "13 a shell scala-cli launch planted in special.py: exit $x1: $(grep -E 'does not go through' $W/l1.txt | tr '\n' ' ' | cut -c1-200)"
[ "$x1" = 1 ] && grep -q "special.py:[0-9]*: a launch that does not go through" $W/l1.txt && tally tool 1 || tally tool 0; done_copy
copy; python3 - "$(rec $d descriptors)" <<'PY'
import json, sys
from pathlib import Path
f = Path(sys.argv[1]); j = json.loads(f.read_text()); o = json.loads(j["out"])
o[0][2] = o[0][2].replace(")", ")[", 1); j["out"] = json.dumps(o); f.write_text(json.dumps(j))
PY
run; x=$(cat $W/rc); echo "14 a descriptor changed in a kept record: exit $x: $(grep -E "$d descriptors" $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q "$d descriptors: wrong value [0-9a-f]*, the list says " $W/out.txt && tally descriptors 1 || tally descriptors 0; done_copy
copy; printf '\n# planted\n' >> $W/tests/extension-members/run.py; run; x=$(cat $W/rc)
echo "15 run.py changed, records kept: exit $x: $(grep -E 'stale' $W/out.txt | tr -s ' ' | tr '\n' ' ' | cut -c1-200)"
[ "$x" = 1 ] && grep -q "stale.*$d descriptors" $W/out.txt && ! grep -q "stale.*$d interp" $W/out.txt && tally descriptors 1 || tally descriptors 0; done_copy
copy; rm -f "$(rec $d descriptors)"; mkdir -p $W/fakebin; printf '#!/bin/sh\necho "planted: javap cannot start" >&2\nexit 1\n' > $W/fakebin/javap; chmod +x $W/fakebin/javap
(cd $W && env PATH="$W/fakebin:$PATH" python3 tests/extension-members/run.py $M tree > out.txt 2>&1; echo $? > rc); x=$(cat $W/rc)
echo "16 a javap that cannot start: exit $x: $(grep -E "$d descriptors|^  descriptors" $W/out.txt | tr -s ' ' | tr '\n' ' ')"
[ "$x" = 1 ] && grep -q "$d descriptors: VOID, the list says " $W/out.txt && [ ! -e "$(rec $d descriptors)" ] && tally descriptors 1 || tally descriptors 0; done_copy
# 17-19: one JVM name of teq's jar renamed (the code review's mutation, as mutate-target-jar.py makes it), the
# descriptors record removed: the leg reads the jar's actual members, so the renamed member is missing and red.
for p in "17 $tn g h" "18 $st x_\$eq y_\$eq" "19 $op \$plus \$plvs"; do
  set -- $p
  copy; python3 - "$W/out/extension-members/work-tree/$2/out.jar" "$3" "$4" <<'PY' || echo "plant $1 did not apply"
import sys, zipfile
jar, old, new = sys.argv[1], sys.argv[2].encode(), sys.argv[3].encode()
with zipfile.ZipFile(jar) as z:
    entries = {e: z.read(e) for e in z.namelist()}
o, n = bytes([1, 0, len(old)]) + old, bytes([1, 0, len(new)]) + new
assert entries["C.class"].count(o) == 1, "the name is not one constant of C.class"
entries["C.class"] = entries["C.class"].replace(o, n)
with zipfile.ZipFile(jar, "w") as z:
    for e, b in entries.items():
        z.writestr(e, b)
PY
  rm -f "$(rec $2 descriptors)"; run; x=$(cat $W/rc)
  echo "$1 a JVM name renamed in teq's jar ($2: $3 to $4): exit $x: $(grep -E "$2 descriptors" $W/out.txt | tr -s ' ' | tr '\n' ' ')"
  [ "$x" = 1 ] && grep -q "$2 descriptors: wrong value [0-9a-f]*, the list says " $W/out.txt && tally descriptors 1 || tally descriptors 0; done_copy
done
case "$BASE" in */tmp.??????????) rm -rf -- "$BASE" ;; esac
echo "plants: control ${good[control]} green; binding ${good[binding]} red; oracle ${good[oracle]} red; judging ${good[judging]} red; tool ${good[tool]} red; membership ${good[membership]} red; descriptors ${good[descriptors]} red"
[ $bad = 0 ] || { echo "plants: FAILED"; exit 1; }
