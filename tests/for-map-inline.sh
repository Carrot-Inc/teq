#!/usr/bin/env bash
# The trailing inline map's table: each program of tests/for-map-inline (cells.txt names them) is run by teq's
# interpreter at 1, 2, 4 and 8 workers, a test a cell and count (`<cell>@<k>`), its output lines joined by `|` against
# scalac 3.8.4's record (scalac.tsv, made by `--record` with tests/support/scalac_cells.scala --whole). The run is
# held to tests/pending/for-map-inline.txt, the work order for the port of the inline body's bindings.
# It fails closed. Before any cell is judged, a record line that is missing for a cell, malformed, duplicated, of a
# cell cells.txt does not name, or scalac's failure (an `err:` line: every cell runs on scalac, so a refusal, a crash
# or a failed run is the oracle's) fails the run. teq's own end on a cell (timed out at the one bound, BOUND seconds,
# a signal, a panic, another exit) is that cell's result, a listed wrong cell like a wrong value. The self-test plants
# each of those five records, teq timing out, and a wrong value, and fails the run when one passes. A listed test that
# fails must fail as its list line says (tests/support/pending.py's note: its kind, scalac's record, the observation):
# a panic, a signal, a timeout or a changed record in a listed cell's place is red. teq's refusal is its exit status,
# never equal to scalac's run. The self-test plants those two and a leg's count dropped (a teq failing only at 8).
set -eu
cd "$(dirname "$0")/.."
cells=tests/for-map-inline
out=out/for-map-inline
record=$cells/scalac.tsv
BOUND=60
TEQ=${TEQ:-./target/release/teq}
mkdir -p "$out"
case "$*" in
  --record)
    . tests/support/jars.sh
    library=$(jar_of scala-library)
    [ -f "$library" ] || { echo "for-map-inline: scala-library is not in the coursier cache"; exit 1; }
    rm -f "$record"
    exec scala-cli run tests/support/scalac_cells.scala --workspace "$out/scala-cli" --server=false -q -- "$cells" "$out/scalac" "$library" --whole ;;
  ''|--add) ;;
  *) echo "usage: $0 [--record|--add]" >&2; exit 2 ;;
esac
[ -x "$TEQ" ] || { echo "for-map-inline: no binary $TEQ" >&2; exit 2; }

# check_record <table>: the table's expectations, a cell a line (`<cell>\t<output>`), into $out/expected.tsv, or a
# failure naming the first bad record.
check_record() {
  python3 - "$cells/cells.txt" "$1" "$out/expected.tsv" <<'PY'
import re, sys
names = [l.strip() for l in open(sys.argv[1]) if l.strip()]
seen = {}
for n, line in enumerate(open(sys.argv[2]).read().splitlines(), 1):
    m = re.fullmatch(r"([A-Za-z0-9_]+)\twhole\trun\t(ok|err):(.*)", line)
    if not m:
        sys.exit(f"malformed record line {n}: {line[:80]}")
    cell, kind, text = m.groups()
    if cell not in names:
        sys.exit(f"record of an unknown cell: {cell}")
    if cell in seen:
        sys.exit(f"duplicated record: {cell}")
    if kind == "err":
        sys.exit(f"scalac's record of {cell} is a failure: {text[:80]}")
    seen[cell] = text
missing = [c for c in names if c not in seen]
if missing:
    sys.exit(f"no record for {missing[0]} ({len(missing)} cells)")
with open(sys.argv[3], "w") as f:
    for c in names:
        f.write(f"{c}\t{seen[c]}\n")
PY
}

# judge <cell> <k> <bound>: one test's results line.
judge() {
  local cell=$1 k=$2 bound=$3 name="$1@$2" actual="$out/$1@$2.out" expected joined code=0
  expected=$(awk -F '\t' -v cell="$cell" '$1 == cell {print $2}' "$out/expected.tsv")
  timeout -k 5 "$bound" "$TEQ" interp "$cells/$cell/use/Main.scala" --source 3.8 --threads "$k" > "$actual" 2>&1 || code=$?
  case $code in
    0)
      joined=$(paste -sd '|' "$actual")
      if [ "$joined" = "$expected" ]; then printf 'pass %s\n' "$name"
      else printf 'fail %s\texpected %s, got %s\n' "$name" "$expected" "$joined"; fi ;;
    124|137) printf 'fail %s\ttimed out at %s s\n' "$name" "$bound" ;;
    101) printf 'fail %s\tpanic: %s\n' "$name" "$(grep -m1 panicked "$actual" | cut -c1-120)" ;;
    *) if [ "$code" -gt 128 ]; then printf 'fail %s\tsignal %s\n' "$name" $((code - 128))
       else printf 'fail %s\tinterp exited %s: %s\n' "$name" "$code" "$(head -1 "$actual" | cut -c1-120)"; fi ;;
  esac
}

# bound <results>: the listed tests that fail otherwise than their list line says, named; exit 1 if any.
bound() {
  python3 - "$1" tests/pending/for-map-inline.txt <<'PY'
import sys; sys.path.insert(0, "tests/support"); from pending import clean
row = lambda l: (l.rstrip("\n").split("\t", 1) + [""])[:2]
listed = dict(row(l) for l in open(sys.argv[2]) if l.strip())
bad = [f"{n}: listed as '{listed[n]}', now '{clean(d)}'" for n, d in (row(l[5:]) for l in open(sys.argv[1]) if l.startswith("fail "))
       if n in listed and clean(d) != listed[n]]
print("\n".join(bad)); sys.exit(1 if bad else 0)
PY
}

# The self-test: each planted record must fail the record's check, the planted timeout and the planted wrong value
# must judge the cell failing.
plant=int_call_this_member plant_listed=int_call_implicit_member
outcomes=()
planted() {  # planted <kind> <awk program over the record>
  awk -F '\t' -v OFS='\t' -v cell="$plant" "$2" "$record" > "$out/planted-$1.tsv"
  if check_record "$out/planted-$1.tsv" 2> /dev/null; then echo "planted $1 record passed"; exit 1; fi
  outcomes+=("$1 FAILS")
}
planted missing '$1 != cell'
planted malformed '$1 == cell {$2 = "hole"} {print}'
planted duplicated '{print} $1 == cell {print}'
planted unknown-cell '{print} END {print "no_such_cell", "whole", "run", "ok:2"}'
planted failed-process '$1 == cell {$4 = "err:-:-:-: scalac crashed: planted"} {print}'
check_record "$record" || { echo "for-map-inline: scalac's record is refused" >&2; exit 1; }
verdict=$(judge "$plant" 1 0.01)
[[ $verdict == "fail $plant@1"$'\t'"timed out"* ]] || { echo "planted timeout judged: $verdict"; exit 1; }
outcomes+=("timed-out FAILS")
cp "$out/expected.tsv" "$out/expected-good.tsv"
awk -F '\t' -v OFS='\t' -v cell="$plant" '$1 == cell {$2 = $2 "|planted"} {print}' "$out/expected-good.tsv" > "$out/expected.tsv"
verdict=$(judge "$plant" 1 "$BOUND")
mv "$out/expected-good.tsv" "$out/expected.tsv"
[[ $verdict == "fail $plant@1"$'\t'* ]] || { echo "planted wrong value judged: $verdict"; exit 1; }
outcomes+=("wrong-value FAILS")
printf '#!/usr/bin/env bash\ncase " $* " in *"$PLANT_MATCH"*) echo "thread '"'"'main'"'"' panicked at planted" >&2; exit 101 ;; esac\nexec "%s" "$@"\n' "$TEQ" > "$out/plant-teq"; chmod +x "$out/plant-teq"
TEQ="$out/plant-teq" PLANT_MATCH="$plant_listed/use/Main.scala --source 3.8 --threads 1 " judge "$plant_listed" 1 "$BOUND" > "$out/plant-results.txt"
! bound "$out/plant-results.txt" > /dev/null || { echo "planted panic on a listed cell passed"; exit 1; }
outcomes+=("listed-panic FAILS")
cp "$out/expected.tsv" "$out/expected-good.tsv"
awk -F '\t' -v OFS='\t' -v cell="$plant_listed" '$1 == cell {$2 = $2 "|planted"} {print}' "$out/expected-good.tsv" > "$out/expected.tsv"
judge "$plant_listed" 1 "$BOUND" > "$out/plant-results.txt"; mv "$out/expected-good.tsv" "$out/expected.tsv"
! bound "$out/plant-results.txt" > /dev/null || { echo "planted record change on a listed cell passed"; exit 1; }
outcomes+=("listed-record-changed FAILS")
verdict=$(TEQ="$out/plant-teq" PLANT_MATCH="--threads 8 " judge int_stable_implicit_member 8 "$BOUND")
[[ $verdict == "fail int_stable_implicit_member@8"$'\t'* ]] && ! grep -q '^int_stable_implicit_member@8' tests/pending/for-map-inline.txt ||
  { echo "planted failure under --threads 8 judged: $verdict"; exit 1; }
outcomes+=("threads-8 FAILS")
echo "for-map-inline: plants: ${outcomes[*]}"

while IFS= read -r cell; do
  for k in 1 2 4 8; do
    judge "$cell" "$k" "$BOUND"
  done
done < "$cells/cells.txt" > "$out/results.txt"
bound "$out/results.txt" || { echo "for-map-inline: listed tests failing otherwise than listed (above)"; exit 1; }
exec python3 tests/support/pending.py for-map-inline "$out/results.txt" "$@"
