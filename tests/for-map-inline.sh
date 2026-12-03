#!/usr/bin/env bash
# tests/for-map-inline.sh [--full] [--add|--update] | --record: the trailing inline map's table (tests/for-map-inline/
# README.md). Each cell is a program, <cell>/use/Main.scala, held to scalac 3.8.4's run of it (scalac.tsv, made by
# --record). The gate's line, without --full: the 71 cells of both lists on teq's interpreter at five counts, one
# worker (@1), one worker forked (@fork: TEQ_FORK=1 --threads 1), and 2, 4 and 8 workers (@2 @4 @8), a test a cell
# and count, `<cell>@<k>`. With --full, the whole table: those cells and the four of full/cells.txt (the three
# comprehension programs of tests/cases, whose `// teq:` headers are read, and the shapes cell) on four legs, the
# interpreter, JavaScript run by node, JavaScript on scala-library's std (--std=scala-library) run by node, and the
# JVM (--target jvm) run by java with scala-library's jar, at the same five counts: `<cell>@<k>` on the interpreter,
# `<cell>@<k>/<leg>` on the others. Both runs are held to the one list tests/pending/for-map-inline.txt, the work
# order for the port of the inline body's bindings; the gate's line as the interpreter's piece of the table
# (tests/support/pending.py --partial, the table's inventory computed from the cell lists, legs and counts).
# It fails closed. Before any cell is judged, a record line that is missing for a cell, malformed, duplicated, of a
# cell the list does not name, or scalac's failure (an `err:` line: every cell runs on scalac, so a refusal, a crash
# or a failed run is the oracle's) fails the run, and so does a cell of tests/cases whose .expected is not scalac's
# record of it. teq's own end on a cell (timed out at the one bound, BOUND seconds, a signal, a panic, another exit,
# at the build or the run) is that test's result, a listed wrong cell like a wrong value; a build that prints
# anything (a warning) is no pass, its output part of the test's observation. A listed test that fails must fail
# as its list line says (tests/support/pending.py's note: its kind, scalac's record, the observation): a panic, a
# signal, a timeout or a changed record in a listed cell's place is red. The self-test runs first, every time, and
# its last line counts each kind of plant (the README's six rules).
set -eu
cd "$(dirname "$0")/.."
cells=tests/for-map-inline
full=$cells/full
out=out/for-map-inline
BOUND=60
TEQ=${TEQ:-./target/release/teq}
# The runners of the JavaScript and JVM legs, each a variable so that the self-test can plant a broken one.
NODE=${NODE:-node}
JAVA=${JAVA:-java}
# Every JVM the table starts takes these (tests/extension-members/jvm.py's): no hsperfdata file, whose clash between two
# JVMs of one pid HotSpot reports on standard output, and the JVM's own logging off standard output.
JVM_FLAGS=(-XX:-UsePerfData -Xlog:disable -Xlog:all=warning:stderr)
counts=(1 fork 2 4 8)
# The record's first line: scalac's release, the table and the columns, each checked when the record is read.
RECORD_HEADER='# scalac 3.8.4, the for-map-inline record: cell, build, step, outcome'
export RECORD_HEADER
mode=gate record=0 hold=()
for a in "$@"; do
  case $a in
    --full) mode=full ;;
    --record) record=1 ;;
    --add|--update) hold+=("$a") ;;
    *) echo "usage: $0 [--full] [--add|--update] | $0 --record" >&2; exit 2 ;;
  esac
done
if [ "$mode" = full ]; then legs=(interp js js-sl jvm); else legs=(interp); fi
mkdir -p "$out"
# scala-library's jar, read by the record and by the full table's JVM leg alone (the gate's line reads no jar).
SL=
if [ "$record" = 1 ] || [ "$mode" = full ]; then
  . tests/support/jars.sh
  SL=$(jar_of scala-library)
fi
if [ "$record" = 1 ]; then
  [ $# = 1 ] || { echo "usage: $0 --record" >&2; exit 2; }
  [ -f "$SL" ] || { echo "for-map-inline: scala-library is not in the coursier cache"; exit 1; }
  # scalac 3.8.4 over both lists' cells in one JVM a list, offline and without a Bloop server; the program's JVM takes
  # the first two of JVM_FLAGS (scala-cli keeps one -Xlog option, the first: tests/extension-members/jvm.py), and
  # scala-cli's own `java -version` probe takes no option at all.
  for dir in "$cells" "$full"; do
    rm -f "$dir/scalac.tsv"
    scala-cli --power run --offline --server=false -S 3.8.4 --java-opt -XX:-UsePerfData --java-opt -Xlog:disable \
      tests/support/scalac_cells.scala --workspace "$out/scala-cli" -q -- "$dir" "$out/scalac" "$SL" --whole || exit 1
    { echo "$RECORD_HEADER"; cat "$dir/scalac.tsv"; } > "$out/scalac-headed.tsv" && mv "$out/scalac-headed.tsv" "$dir/scalac.tsv"
  done
  exit 0
fi
[ -x "$TEQ" ] || { echo "for-map-inline: no binary $TEQ" >&2; exit 2; }
if [ "$mode" = full ]; then
  [ -f "$SL" ] || { echo "for-map-inline: scala-library is not in the coursier cache (the JVM leg's class path)" >&2; exit 2; }
  command -v "$NODE" > /dev/null && command -v "$JAVA" > /dev/null || { echo "for-map-inline: no node or java" >&2; exit 2; }
fi

# The cells: both lists' 71, on the gate's line as on the full table.
cell_list() {
  cat "$cells/cells.txt" "$full/cells.txt"
}
dir_of() { if [ -d "$cells/$1/use" ]; then echo "$cells/$1"; else echo "$full/$1"; fi; }
# main_of <cell>: the entry scalac's record ran, main.txt's or fd.run, which the JVM leg runs too.
main_of() { if [ -f "$(dir_of "$1")/main.txt" ]; then cat "$(dir_of "$1")/main.txt"; else echo fd.run; fi; }
# flags_of <cell>: its program's `// teq:` header, the worker count left to the test's count (the README).
flags_of() { sed -n 's|^// teq: ||p' "$(dir_of "$1")/use/Main.scala" | head -1 | sed -E 's/--threads [0-9]+//'; }
name_of() { if [ "$3" = interp ]; then echo "$1@$2"; else echo "$1@$2/$3"; fi; }

# check_record <cells.txt> <table>: the table's expectations, a cell a line (`<cell>\t<output>`), appended to
# $out/expected.tsv, or a failure naming the first bad record. A cell whose program is tests/cases/<name>.scala (its
# use/Main.scala a link to it) is held to tests/cases/<name>.expected: scalac's record must be that file, line for line.
check_record() {
  python3 - "$1" "$2" "$out/expected.tsv" <<'PY'
import os, re, sys
names = [l.strip() for l in open(sys.argv[1]) if l.strip()]
seen = {}
lines = open(sys.argv[2]).read().splitlines()
if not lines or lines[0] != os.environ["RECORD_HEADER"]:
    sys.exit(f"the record's header is not {os.environ['RECORD_HEADER']!r}: {(lines or [''])[0][:80]!r}")
for n, line in enumerate(lines[1:], 2):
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
base = os.path.dirname(sys.argv[1])
for c in names:
    src = os.path.join(base, c, "use", "Main.scala")
    if os.path.islink(src):
        expected = os.path.splitext(os.path.realpath(src))[0] + ".expected"
        if "|".join(open(expected, encoding="utf-8").read().splitlines()) != seen[c]:
            sys.exit(f"{c}: scalac's record is not {os.path.relpath(expected)}")
with open(sys.argv[3], "a") as f:
    for c in names:
        f.write(f"{c}\t{seen[c]}\n")
PY
}
# check_records: every record of the run's lists into $out/expected.tsv.
check_records() {
  : > "$out/expected.tsv"
  check_record "$cells/cells.txt" "${1:-$cells/scalac.tsv}" || return 1
  check_record "$full/cells.txt" "${2:-$full/scalac.tsv}"
}

# ended <step> <code> <file>: the note of a step that did not end with 0, a machine's path to the tree dropped. A
# step of teq's (build, interp) that exits otherwise is bound whole, by its output's digest beside its first line; node's
# and java's by the first line alone (their frames name the runtime's own sources, which its version moves).
ended() {
  local step=$1 code=$2 file=$3 at= whole=
  [ "$step" = interp ] || at="$step "
  case $code in
    124|137) printf '%stimed out at %s s' "$at" "$bound" ;;
    101) printf '%spanic: %s' "$at" "$(grep -m1 panicked "$file" | cut -c1-120 | sed "s|$PWD/||g")" ;;
    *) if [ "$code" -gt 128 ]; then printf '%ssignal %s' "$at" $((code - 128))
       else
         case $step in build|interp) whole=" (its whole output's sha256 $(sed "s|$PWD/||g" "$file" | sha256sum | cut -c1-16))" ;; esac
         printf '%s exited %s: %s%s' "$step" "$code" "$(head -1 "$file" | cut -c1-120 | sed "s|$PWD/||g")" "$whole"
       fi ;;
  esac
}
# judge <cell> <k> <leg> <bound>: one test's results line. The observation is the build's exit and output and the
# run's exit and output, a machine's path to the tree dropped from it; the test passes when every step ends with 0,
# the build says nothing and the run prints scalac's record.
judge() {
  local cell=$1 k=$2 leg=$3 bound=$4 name src expected env=() threads d flags code=0 built joined said
  name=$(name_of "$cell" "$k" "$leg")
  src=$(dir_of "$cell")/use/Main.scala
  expected=$(awk -F '\t' -v cell="$cell" '$1 == cell {print $2}' "$out/expected.tsv")
  if [ "$k" = fork ]; then env=(TEQ_FORK=1); threads=1; else threads=$k; fi
  d=$out/legs/$leg/$cell@$k
  mkdir -p "$d"
  flags=$(flags_of "$cell")
  local build=() run=()
  case $leg in
    interp) run=("$TEQ" interp "$src" $flags --threads "$threads") ;;
    js) build=("$TEQ" compiler build "$src" $flags --threads "$threads" -o "$d/x.js"); run=("$NODE" "$d/x.js") ;;
    js-sl) build=("$TEQ" compiler build "$src" $flags --threads "$threads" --std=scala-library -o "$d/x.js")
           run=("$NODE" "$d/x.js") ;;
    jvm) build=("$TEQ" compiler build "$src" $flags --threads "$threads" --target jvm -o "$d/x.jar")
         run=("$JAVA" "${JVM_FLAGS[@]}" -cp "$d/x.jar:$SL" "$(main_of "$cell")") ;;
  esac
  rm -f "$d/x.js" "$d/x.jar"
  : > "$d/build.out"
  if [ ${#build[@]} -gt 0 ]; then
    env "${env[@]}" timeout -k 5 "$bound" "${build[@]}" > "$d/build.out" 2>&1 || code=$?
    if [ $code != 0 ]; then
      printf 'fail %s\t%s\n' "$name" "$(ended build $code "$d/build.out")"; return
    fi
  fi
  if [ "$leg" = interp ]; then
    env "${env[@]}" timeout -k 5 "$bound" "${run[@]}" > "$d/run.out" 2>&1 || code=$?
  else
    timeout -k 5 "$bound" "${run[@]}" > "$d/run.out" 2>&1 || code=$?
  fi
  if [ $code != 0 ]; then
    local step=interp
    case $leg in js|js-sl) step=node ;; jvm) step=java ;; esac
    printf 'fail %s\t%s\n' "$name" "$(ended $step $code "$d/run.out")"; return
  fi
  joined=$(paste -sd '|' "$d/run.out" | sed "s|$PWD/||g")
  said=$(paste -sd '|' "$d/build.out" | sed "s|$PWD/||g")
  if [ "$joined" = "$expected" ] && [ -z "$said" ]; then printf 'pass %s\n' "$name"
  else printf 'fail %s\texpected %s, got %s%s\n' "$name" "$expected" "$joined" "${said:+; the build said: $said}"; fi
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

# zero_tests <results>: a run of no test judged is no evidence that anything ran: a failure, named.
zero_tests() {
  grep -qE '^(pass|fail) ' "$1" || { echo "for-map-inline: no test was judged: a run of zero tests"; return 1; }
}
# refuse_regressions <results> [<board>]: --add writes in the tests the list lacks, never a test the board holds as
# passing that fails now (a regression).
refuse_regressions() {
  local reg
  reg=$(awk -F '\t' 'NR == FNR { if ($2 == "pass") p[$1] = 1; next } /^fail / { n = substr($1, 6); if (n in p) print n }' \
    "${2:-tests/board/suites/for-map-inline.tsv}" "$1")
  [ -z "$reg" ] || { echo "for-map-inline: --add refused: tests the board holds as passing fail now (a regression, never written in): $(echo $reg)"; return 1; }
}

# The table's inventory: every test of the whole table (the cell lists by the four legs and five counts), computed
# from the lists, never from a run; the gate's line is held as its piece.
inventory() {
  local cell k leg
  for cell in $(cat "$cells/cells.txt" "$full/cells.txt"); do
    for k in "${counts[@]}"; do
      for leg in interp js js-sl jvm; do name_of "$cell" "$k" "$leg"; done
    done
  done
}

# RULE THREE: the headers are read. A program's `// teq:` line gives its flags (flags_of); any other header a runner
# reads elsewhere (`//> using`, `// jars:`, `// os:`) is one this table does not, and fails the run, named.
for cell in $(cell_list); do
  if grep -n -E '^(//> using|// jars:|// os:)' "$(dir_of "$cell")/use/Main.scala" > /dev/null; then
    echo "for-map-inline: $cell has a header this table does not read: $(grep -m1 -E '^(//> using|// jars:|// os:)' "$(dir_of "$cell")/use/Main.scala")"
    exit 1
  fi
done

# THE SELF-TEST. A stand-in of teq that panics where PLANT_LEG, PLANT_COUNT and PLANT_CELL (each unset: any) meet
# its command and environment: the leg by the command (interp; --target jvm; --std=scala-library; else js), the count
# by TEQ_FORK=1 (fork), else by --threads.
teq_path=$TEQ
case $TEQ in /*) ;; *) teq_path=$PWD/$TEQ ;; esac
cat > "$out/plant-teq" <<EOF
#!/usr/bin/env bash
case "\$1 \$*" in
  "interp "*) leg=interp ;;
  *" --target jvm "*|*" --target jvm") leg=jvm ;;
  *" --std=scala-library "*|*" --std=scala-library") leg=js-sl ;;
  *) leg=js ;;
esac
if [ "\${TEQ_FORK:-}" = 1 ]; then count=fork; else count=\$(printf ' %s ' "\$*" | sed -nE 's/.* --threads ([0-9]+) .*/\1/p'); fi
if [ "\${PLANT_LEG:-\$leg}" = "\$leg" ] && [ "\${PLANT_COUNT:-\$count}" = "\$count" ] &&
   { [ -z "\${PLANT_CELL:-}" ] || [[ " \$* " == *"/\$PLANT_CELL/use/Main.scala "* ]]; }; then
  # PLANT_EXTRA: another output (a listed cell's other wrong answer); PLANT_STDERR: a line on standard error
  if [ -n "\${PLANT_EXTRA:-}" ]; then "$teq_path" "\$@"; code=\$?; echo planted; exit \$code; fi
  if [ -n "\${PLANT_STDERR:-}" ]; then "$teq_path" "\$@"; code=\$?; echo planted >&2; exit \$code; fi
  echo "thread 'main' panicked at planted" >&2; exit 101
fi
exec "$teq_path" "\$@"
EOF
chmod +x "$out/plant-teq"
# Runners that add a line to what the program printed: a run step that misreports.
printf '#!/usr/bin/env bash\n"%s" "$@"; code=$?; echo planted; exit $code\n' "$(command -v "$NODE" || echo node)" > "$out/plant-node"
printf '#!/usr/bin/env bash\n"%s" "$@"; code=$?; echo planted; exit $code\n' "$(command -v "$JAVA" || echo java)" > "$out/plant-java"
chmod +x "$out/plant-node" "$out/plant-java"
plant=int_call_this_member plant_listed=int_call_implicit_member green=int_stable_implicit_member
declare -A kinds
count_plant() { kinds[$1]=$(( ${kinds[$1]:-0} + 1 )); }
red() {  # red <kind> <what> <verdict>: the planted test must fail
  [[ $3 == "fail "* ]] || { echo "for-map-inline: planted $2 judged: $3"; exit 1; }
  count_plant "$1"
}
# The record's five plants, on each record the run reads.
planted_record() {  # planted_record <kind> <awk program over the record> <which record>
  local main=$cells/scalac.tsv extra=$full/scalac.tsv cell=$plant
  [ "$3" = full ] && cell=for_drop_map_lifted_receiver
  awk -F '\t' -v OFS='\t' -v cell="$cell" "$2" "$( [ "$3" = full ] && echo "$extra" || echo "$main")" > "$out/planted-$1.tsv"
  if [ "$3" = full ]; then extra=$out/planted-$1.tsv; else main=$out/planted-$1.tsv; fi
  if check_records "$main" "$extra" 2> /dev/null; then echo "for-map-inline: planted $1 record ($3) passed"; exit 1; fi
  count_plant record
}
for which in main full; do
  planted_record missing '$1 != cell' "$which"
  planted_record malformed '$1 == cell {$2 = "hole"} {print}' "$which"
  planted_record duplicated '{print} $1 == cell {print}' "$which"
  planted_record unknown-cell '{print} END {print "no_such_cell", "whole", "run", "ok:2"}' "$which"
  planted_record failed-process '$1 == cell {$4 = "err:-:-:-: scalac crashed: planted"} {print}' "$which"
  planted_record header-missing 'NR > 1' "$which"
  planted_record header-release '{ if (NR == 1) sub(/3\.8\.4/, "0.0.0"); print }' "$which"
done
# a tests/cases program's record that is not its .expected
planted_record not-expected '$1 == cell {$4 = $4 "|planted"} {print}' full
check_records || { echo "for-map-inline: scalac's record is refused" >&2; exit 1; }
v=$(judge "$plant" 1 interp 0.01)
[[ $v == "fail $plant@1"$'\t'"timed out"* ]] || { echo "for-map-inline: planted timeout judged: $v"; exit 1; }
count_plant timed-out
# A wrong value on every leg: the cell's expectation planted.
cp "$out/expected.tsv" "$out/expected-good.tsv"
awk -F '\t' -v OFS='\t' -v cell="$plant" '$1 == cell {$2 = $2 "|planted"} {print}' "$out/expected-good.tsv" > "$out/expected.tsv"
for leg in "${legs[@]}"; do red wrong-value "wrong value on $leg" "$(judge "$plant" 1 "$leg" "$BOUND")"; done
mv "$out/expected-good.tsv" "$out/expected.tsv"
# A listed cell's panic and changed record, held by bound.
TEQ="$out/plant-teq" PLANT_CELL=$plant_listed PLANT_LEG=interp PLANT_COUNT=1 judge "$plant_listed" 1 interp "$BOUND" > "$out/plant-results.txt"
! bound "$out/plant-results.txt" > /dev/null || { echo "for-map-inline: planted panic on a listed cell passed"; exit 1; }
count_plant listed-panic
cp "$out/expected.tsv" "$out/expected-good.tsv"
awk -F '\t' -v OFS='\t' -v cell="$plant_listed" '$1 == cell {$2 = $2 "|planted"} {print}' "$out/expected-good.tsv" > "$out/expected.tsv"
judge "$plant_listed" 1 interp "$BOUND" > "$out/plant-results.txt"; mv "$out/expected-good.tsv" "$out/expected.tsv"
! bound "$out/plant-results.txt" > /dev/null || { echo "for-map-inline: planted record change on a listed cell passed"; exit 1; }
count_plant listed-record-changed
# A listed cell's other wrong answer (the review's item 1): its output changed, its verdict word the same: red.
PLANT_EXTRA=1 TEQ="$out/plant-teq" PLANT_CELL=$plant_listed PLANT_LEG=interp PLANT_COUNT=1 judge "$plant_listed" 1 interp "$BOUND" > "$out/plant-results.txt"
! bound "$out/plant-results.txt" > /dev/null || { echo "for-map-inline: a listed cell's other wrong answer passed"; exit 1; }
count_plant listed-other-answer
# A line on standard error of a passing cell's run (item 2): red.
red stderr "a line on stderr" "$(PLANT_STDERR=1 TEQ="$out/plant-teq" PLANT_CELL=$green PLANT_LEG=interp PLANT_COUNT=1 judge "$green" 1 interp "$BOUND")"
# --add refuses a regression of a test the board holds as passing (item 4); a new failure is not refused.
printf 'fail %s\tplanted\n' "$(name_of "$green" 1 interp)" > "$out/plant-add.txt"
printf '# test\tverdict\tthe other ways\tthe first line of the difference\n%s\tpass\t-\t\n' "$(name_of "$green" 1 interp)" > "$out/plant-board.tsv"
! refuse_regressions "$out/plant-add.txt" "$out/plant-board.tsv" > /dev/null || { echo "for-map-inline: --add took a regression"; exit 1; }
printf 'fail no_such_cell@1\tplanted\n' > "$out/plant-add.txt"
refuse_regressions "$out/plant-add.txt" "$out/plant-board.tsv" > /dev/null || { echo "for-map-inline: --add refused a new failure"; exit 1; }
count_plant add-regression
# A run of zero tests (item 5): red.
: > "$out/plant-zero.txt"
! zero_tests "$out/plant-zero.txt" > /dev/null || { echo "for-map-inline: a run of zero tests passed"; exit 1; }
count_plant zero-tests
# THE GREEN PLANT: a cell every leg and count passes, unlisted, judged by the real binary: a runner that fails
# everything fails here.
for leg in "${legs[@]}"; do
  for k in "${counts[@]}"; do
    v=$(judge "$green" "$k" "$leg" "$BOUND")
    [[ $v == "pass "* ]] && ! grep -q "^$(name_of "$green" "$k" "$leg")"$'\t' tests/pending/for-map-inline.txt ||
      { echo "for-map-inline: the green plant failed: $v"; exit 1; }
    count_plant green
  done
done
# EACH LEG AND COUNT's PLANT: teq failing at that leg and count alone is caught there, and the same cell passes at
# the next count of the leg and on the next leg at the count (the plant aimed, not a runner failing all).
for li in "${!legs[@]}"; do
  for ki in "${!counts[@]}"; do
    leg=${legs[$li]} k=${counts[$ki]}
    other_k=${counts[$(( (ki + 1) % ${#counts[@]} ))]} other_leg=${legs[$(( (li + 1) % ${#legs[@]} ))]}
    red "leg-count" "panic at $leg @$k" "$(TEQ="$out/plant-teq" PLANT_LEG=$leg PLANT_COUNT=$k judge "$green" "$k" "$leg" "$BOUND")"
    v=$(TEQ="$out/plant-teq" PLANT_LEG=$leg PLANT_COUNT=$k judge "$green" "$other_k" "$leg" "$BOUND")
    [[ $v == "pass "* ]] || { echo "for-map-inline: a plant aimed at $leg @$k failed @$other_k: $v"; exit 1; }
    if [ ${#legs[@]} -gt 1 ]; then
      v=$(TEQ="$out/plant-teq" PLANT_LEG=$leg PLANT_COUNT=$k judge "$green" "$k" "$other_leg" "$BOUND")
      [[ $v == "pass "* ]] || { echo "for-map-inline: a plant aimed at $leg @$k failed on $other_leg: $v"; exit 1; }
    fi
    count_plant aimed-control
  done
done
# The gate's own aimed plants: a failure at 8 workers alone, and forked alone, on a cell unlisted there.
for k in 8 fork; do
  v=$(TEQ="$out/plant-teq" PLANT_LEG=interp PLANT_COUNT=$k judge "$green" "$k" interp "$BOUND")
  [[ $v == "fail $green@$k"$'\t'* ]] && ! grep -q "^$green@$k"$'\t' tests/pending/for-map-inline.txt ||
    { echo "for-map-inline: planted failure at @$k judged: $v"; exit 1; }
  count_plant "only-@$k"
done
[[ $(TEQ="$out/plant-teq" PLANT_LEG=interp PLANT_COUNT=fork judge "$green" 1 interp "$BOUND") == "pass "* ]] ||
  { echo "for-map-inline: a plant aimed at @fork failed @1 (TEQ_FORK not what tells them apart)"; exit 1; }
if [ "$mode" = full ]; then
  # A run step that misreports, on each leg node or java runs.
  for leg in js js-sl jvm; do
    red run-step "runner on $leg" "$(NODE="$out/plant-node" JAVA="$out/plant-java" judge "$green" 1 "$leg" "$BOUND")"
  done
fi

# RULE FOUR: every option the runner passes, dropped once, changes what a test observes (or, for the product's place
# and std, the product). `drop` requires the change (an option the table rests on); `try_drop` runs the drop and says
# what it found, the change or none, for the option whose drop changes nothing on these programs (`--threads 1`, which
# defines the counts @1 and @fork), printed on every run and never counted as proved (the README's rule four). The
# runner passes no `--source`: a program that needs one says so in its `// teq:` header.
observe() { "$@" 2>&1 | paste -sd '|'; echo "exit ${PIPESTATUS[0]}"; }
drop() {  # drop <option> <observation with> <observation without>
  if [ "$2" = "$3" ]; then echo "for-map-inline: dropping $1 changed nothing"; exit 1; fi
  count_plant drop; proved+=("$1")
}
try_drop() {  # try_drop <option> <where> <observation with> <observation without>
  if [ "$3" = "$4" ]; then unproved+=("$1 (dropped on $2: the observation unchanged)")
  else count_plant drop; proved+=("$1 (on $2)"); fi
}
proved=() unproved=()
moving=int_call_this_alone dsrc=$cells/int_call_this_alone/use/Main.scala
drop TEQ_FORK=1 "$(TEQ_FORK=1 observe timeout "$BOUND" "$TEQ" interp "$dsrc" --threads 1)" \
  "$(observe timeout "$BOUND" "$TEQ" interp "$dsrc" --threads 1)"
drop "--threads 2" "$(observe timeout "$BOUND" "$TEQ" interp "$dsrc" --threads 2)" \
  "$(observe timeout "$BOUND" "$TEQ" interp "$dsrc")"
try_drop "--threads 1" int_call_this_alone "$(observe timeout "$BOUND" "$TEQ" interp "$dsrc" --threads 1)" \
  "$(observe timeout "$BOUND" "$TEQ" interp "$dsrc")"
not_proved=
if [ "$mode" = full ]; then
  dd=$out/drops; mkdir -p "$dd"; gsrc=$cells/$green/use/Main.scala
  rm -f "$dd/with.js" "$dd/without.js" "$dd/with.jar" "$dd/without.jar"
  timeout "$BOUND" "$TEQ" compiler build "$gsrc" --threads 1 --std=scala-library -o "$dd/with.js" > /dev/null 2>&1 || :
  timeout "$BOUND" "$TEQ" compiler build "$gsrc" --threads 1 -o "$dd/without.js" > /dev/null 2>&1 || :
  [ -s "$dd/with.js" ] && [ -s "$dd/without.js" ] || { echo "for-map-inline: the --std drop's builds made no product"; exit 1; }
  drop --std=scala-library "$(sha256sum < "$dd/with.js")" "$(sha256sum < "$dd/without.js")"
  timeout "$BOUND" "$TEQ" compiler build "$gsrc" --threads 1 --target jvm -o "$dd/with.jar" > /dev/null 2>&1 || :
  timeout "$BOUND" "$TEQ" compiler build "$gsrc" --threads 1 -o "$dd/without.jar" > /dev/null 2>&1 || :
  drop "--target jvm" "$(observe timeout "$BOUND" "$JAVA" "${JVM_FLAGS[@]}" -cp "$dd/with.jar:$SL" fd.run)" \
    "$(observe timeout "$BOUND" "$JAVA" "${JVM_FLAGS[@]}" -cp "$dd/without.jar:$SL" fd.run)"
  drop "scala-library on java's class path" "$(observe timeout "$BOUND" "$JAVA" "${JVM_FLAGS[@]}" -cp "$dd/with.jar:$SL" fd.run)" \
    "$(observe timeout "$BOUND" "$JAVA" "${JVM_FLAGS[@]}" -cp "$dd/with.jar" fd.run)"
  wsrc=$full/for_drop_map_3_8/use/Main.scala
  drop "--wconf any:s (for_drop_map_3_8's header)" "$(observe timeout "$BOUND" "$TEQ" interp "$wsrc" $(flags_of for_drop_map_3_8) --threads 1)" \
    "$(observe timeout "$BOUND" "$TEQ" interp "$wsrc" --threads 1)"
  not_proved="; -o (where the product goes); the JVM's three options (they keep the JVM's own lines off the observation)"
fi
printf -v shown '%s; ' "${proved[@]}"
printf -v unshown '%s; ' "${unproved[@]}"
echo "for-map-inline: drops proved: ${shown%; }. Not proved by a drop: ${unshown%; }$not_proved"
line=
for kind in "${!kinds[@]}"; do line+=" $kind ${kinds[$kind]},"; done
echo "for-map-inline: kinds: run $(wc -l < "$out/expected.tsv") (every record's an ok: run); plants:$(tr ',' '\n' <<< "${line%,}" | sort | paste -sd ',')"
for kind in record timed-out wrong-value listed-panic listed-record-changed listed-other-answer stderr add-regression zero-tests green leg-count aimed-control only-@8 only-@fork drop; do
  [ "${kinds[$kind]:-0}" -gt 0 ] || { echo "for-map-inline: no plant of the kind $kind"; exit 1; }
done
[ "$mode" = gate ] || [ "${kinds[run-step]:-0}" -gt 0 ] || { echo "for-map-inline: no plant of the kind run-step"; exit 1; }

# THE RUN.
inventory > "$out/inventory.txt"
for cell in $(cell_list); do
  for k in "${counts[@]}"; do
    for leg in "${legs[@]}"; do
      judge "$cell" "$k" "$leg" "$BOUND"
    done
  done
done > "$out/results.txt"
bound "$out/results.txt" || { echo "for-map-inline: listed tests failing otherwise than listed (above)"; exit 1; }
zero_tests "$out/results.txt" || exit 1
if [[ " ${hold[*]} " == *" --add "* ]] && ! refuse_regressions "$out/results.txt"; then exit 1; fi
if [ "$mode" = gate ]; then
  exec python3 tests/support/pending.py for-map-inline "$out/results.txt" --partial --inventory="$out/inventory.txt" "${hold[@]}"
fi
exec python3 tests/support/pending.py for-map-inline "$out/results.txt" "${hold[@]}"
