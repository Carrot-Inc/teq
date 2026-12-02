#!/usr/bin/env bash
# The analysis against scalac's (docs/TARGETS.md, "The analysis graph"): every case is compiled
# by scalac 3.8.4 through sbt 2.0.8's compiler bridge and built by teq with `--analysis-version`,
# whose answer the plugin's adapter hands to zinc, each side through zinc 2.0.4's own incremental
# compiler with its API storage on, into products of its own against the upstream modules'
# products, zinc finding an upstream class in that module's analysis on both sides
# (integrations/sbt/analysis, project/Oracle.scala). Each side's dump holds the graph of every
# class with zinc's hashes of it, the dependency callbacks the compile made as canonical tuples
# and the relations zinc stored. tests/analysis/compare.py then compares the two per project: each
# class by its name and kind, definition by definition, and zinc's hashes of it (`apiHash`,
# `extraHash`, the name hashes); the dependencies per referring class and part, exactly, and the
# stored relations beside them. Documented mappings are in tests/analysis/expected.txt and
# outstanding differences in tests/analysis/pending.txt. Compared projects fail on unlisted or stale records.
# Cases marked `exact` allow only pending records. A teq build without a dump requires
# `<project> (no-analysis) - pending`. Then tests/analysis/relations.txt: the hash of a name
# that must change, or stay, from one project to another, on both sides. Before sbt starts,
# tests/analysis/compare_test.py checks that compare.py fails recorded dumps with any part of one
# side taken away, changed, added or moved.
#
# The cases: every module case of tests/modules (but those with an expect-errors.txt, whose b
# does not compile by design), each module a project over the modules before it, and the cases
# of tests/analysis/cases. The oracle has to be there: without sbt, or when a scalac compile
# fails, the suite fails.
#
#   tests/analysis.sh [--update [--add-new]] [case...]      TEQ names the binary (target/release/teq by default)
#   tests/analysis.sh --piece <k>/<n> | --pieces <n>        piece k of n alone (tests/support/pieces.sh): a unit is
#                                                           a case, compare_test, or `relations`, which holds the
#                                                           cases tests/analysis/relations.txt names with its check;
#                                                           a piece judges its own projects' lines of the pending
#                                                           list, and the one holding `relations` the lines of a
#                                                           project no case has
#   --update removes stale records. --add-new also records new ones.
#   Whole runs carry skipped projects' records and mark unenumerated projects' records stale.
#
# The dumps and comparisons go to target/analysis-results/. The exit code says whether every
# project passed.
cd "$(dirname "$0")/.."
root=$PWD
teq=${TEQ:-./target/release/teq}
case $teq in /*) ;; *) teq=$root/$teq ;; esac
pending=tests/analysis/pending.txt
# The pieces helper, checked before any work is selected: one missing, empty or broken, or lacking a function this
# suite calls, would leave every `piece_has` false, skip every check and end green having checked no project.
if ! . tests/support/pieces.sh || ! declare -F pieces_option piece_has piece_ran pieces_end > /dev/null; then
  echo "FAIL analysis: tests/support/pieces.sh did not load whole (pieces_option, piece_has, piece_ran, pieces_end): nothing would be checked"
  exit 2
fi
# The cases of a whole run in order, one directory a line: tests/modules' but those refused by design
# (expect-errors.txt) or listed in tests/pending/modules.txt, which are left out (`analysis_cases skipped` prints
# those), then tests/analysis/cases'.
analysis_cases() {
  local d c
  for d in tests/modules/*/; do
    c=$(basename "$d")
    if [ -f "$d/expect-errors.txt" ] || grep -q "^$c\([[:space:]]\|\$\)" tests/pending/modules.txt 2> /dev/null; then
      [ "${1:-}" != skipped ] || echo "${d%/}"
    else
      [ "${1:-}" = skipped ] || echo "${d%/}"
    fi
  done
  [ "${1:-}" = skipped ] || for d in tests/analysis/cases/*/; do [ -d "$d" ] && echo "${d%/}"; done
}
# The cases whose projects tests/analysis/relations.txt names: a module case's project is `<case>_<module>`.
relations_cases() {
  local p c
  for p in $(awk '$1 !~ /^#/ && NF {print $2; print $3}' tests/analysis/relations.txt | sort -u); do
    c=${p%_*}
    if [ "$c" != "$p" ] && [ -d "tests/modules/$c" ]; then echo "$c"; else echo "$p"; fi
  done | sort -u
}
suite_units() {
  echo compare_test
  echo relations
  # the relations' cases as a variable, not a first file: an empty one would make NR == FNR hold for the cases too
  analysis_cases | awk -F/ -v rel="$(relations_cases | tr '\n' ' ')" 'BEGIN {n = split(rel, a, " "); for (i = 1; i <= n; i++) r[a[i]]} !($NF in r) {print $NF}'
}
piece=0
# A piece's selector takes its one value and nothing beside it, refused before pieces_option, which ends an empty piece
# or a listing at once and would let an option or a case named beside it pass unread.
case ${1:-} in
  --piece | --pieces) [ $# = 2 ] || { echo "analysis: $1 takes its one value, with no option or case named beside it" >&2; exit 2; } ;;
esac
if pieces_option analysis "${1:-}" "${2:-}"; then
  shift 2
  piece=1
  [ $# = 0 ] || { echo "analysis: a piece runs its units' cases, with no option or case named" >&2; exit 2; }
fi
update=0
add_new=0
selected=()
for arg in "$@"; do
  case $arg in
    --update) update=1 ;;
    --add-new) add_new=1 ;;
    --*) echo "unknown option: $arg" >&2; exit 2 ;;
    *) selected+=("$arg") ;;
  esac
done
if (( add_new && !update )); then
  echo "--add-new requires --update" >&2
  exit 2
fi
# A dry piece (PIECES_DRY=1) runs no unit, so it needs no oracle.
if [ "${PIECES_DRY:-}" != 1 ] && ! command -v sbt > /dev/null 2>&1; then
  echo "FAIL sbt is not on the PATH: the oracle is unavailable"
  exit 1
fi
out=$root/target/analysis-results
rm -rf "${root:?}/target/analysis-results" || exit 1
mkdir -p "$out" || exit 1
export LC_ALL=C
set -o pipefail
old=$out/previous.pending
if [[ -f $pending || $update = 0 ]]; then
  awk 'NF && $1 !~ /^#/' "$pending" | sort -u > "$old" || exit 1
else
  : > "$old"
fi

pass=0
fail=0
if piece_has compare_test; then
  piece_ran compare_test
  if python3 tests/analysis/compare_test.py > "$out/compare_test.txt" 2>&1; then
    pass=$((pass + 1))
  else
    fail=$((fail + 1))
    echo "FAIL compare_test"
    head -20 "$out/compare_test.txt"
    (( update )) && exit 1
  fi
  tail -1 "$out/compare_test.txt"
fi

cases=()
skipped=()
rel_here=0
if (( ${#selected[@]} )); then
  for c in "${selected[@]}"; do
    if [ -d "tests/modules/$c" ]; then cases+=("$root/tests/modules/$c"); else cases+=("$root/tests/analysis/cases/$c"); fi
  done
else
  # A case whose downstream is refused by design (`expect-errors.txt`) has no analysis to
  # compare, and its failed compile would end sbt's batch: left out, its projects' lines kept.
  while read -r d; do skipped+=("$d"); done < <(analysis_cases skipped)
  : > "$out/skipped"
  rel=" $(relations_cases | tr '\n' ' ') "
  rel_here=0
  if piece_has relations; then
    piece_ran relations
    rel_here=1
  fi
  while read -r d; do
    c=$(basename "$d")
    if [[ $rel == *" $c "* ]]; then
      (( rel_here )) || continue
    else
      piece_has "$c" || continue
      piece_ran "$c"
    fi
    cases+=("$root/$d")
  done < <(analysis_cases)
fi

# The projects of each case, in their order: a module case's modules, a plain case itself.
projects=()
source_dirs=()
case_projects() for d in "$@"; do
  c=$(basename "$d")
  found=0
  for m in a b c main; do
    if [ -d "$d/$m" ]; then
      projects+=("${c}_$m")
      source_dirs+=("$d/$m")
      found=1
    fi
  done
  if [ $found = 0 ]; then
    projects+=("$c")
    source_dirs+=("$d")
  fi
done
for d in "${skipped[@]}"; do
  case_projects "$d"
  for p in "${projects[@]}"; do echo "$p $c"; done >> "$out/skipped"
  projects=()
  source_dirs=()
done
case_projects "${cases[@]}"

# The JVM oracle and teq read a case's JVM dependencies on the same class path.
. tests/support/jars.sh
settings=()
for i in "${!projects[@]}"; do
  while IFS=: read -r group artifact version; do
    settings+=("LocalProject(\"${projects[i]}\") / libraryDependencies += \"$group\" % \"$artifact\" % \"$version\"")
  done < <(dependency_coordinates "${source_dirs[i]}")
done
commands=""
if (( ${#settings[@]} )); then
  commands="; set Seq($(IFS=,; echo "${settings[*]}"))"
fi
for p in "${projects[@]}"; do
  commands="$commands; $p/analysisScalac; $p/analysisTeq"
done
list=$(IFS=,; echo "${cases[*]}")
if (( ${#projects[@]} )); then
  (
    cd integrations/sbt/analysis || exit 1
    rm -rf target/teq-products target/scalac-products target/out/jvm/scala-3.8.4/*/analysis
    ANALYSIS_CASES=$list TEQ=$teq sbt --server --batch "${commands#; }"
  ) > "$out/sbt.log" 2>&1
  sbt_status=$?
else
  # a piece of compare_test alone builds nothing
  : > "$out/sbt.log"
  sbt_status=0
fi

if (( sbt_status )); then
  tail -20 "$out/sbt.log"
  echo "FAIL sbt exited $sbt_status; $out/sbt.log"
  exit 1
fi

printf '%s\n' "${projects[@]}" > "$out/projects"
awk 'NR == FNR {project[$1]; next} !($1 in project)' "$out/projects" "$old" > "$out/unselected.pending"
next=$out/next.pending
: > "$next"
if (( ${#selected[@]} )); then
  cat "$out/unselected.pending" >> "$next"
elif (( piece )); then
  # Another piece's projects keep their lines; a line of a project no case has is stale, judged once, by the
  # piece that holds `relations`.
  for d in $(analysis_cases) $(analysis_cases skipped); do
    c=$(basename "$d")
    found=0
    for m in a b c main; do
      if [ -d "$d/$m" ]; then echo "${c}_$m"; found=1; fi
    done
    [ $found = 1 ] || echo "$c"
  done > "$out/known"
  awk -v stale="$out/stale.pending" -v judge="$rel_here" 'FILENAME == ARGV[1] {known[$1]; next}
    $1 in known || judge == 0 {print; next} {print > stale}' \
    "$out/known" "$out/unselected.pending" >> "$next" || exit 1
else
  awk -v stale="$out/stale.pending" 'FILENAME == ARGV[1] {skipped[$1]; next}
    $1 in skipped {print; next} {print > stale}' \
    "$out/skipped" "$out/unselected.pending" >> "$next" || exit 1
fi
if (( !update )) && [[ -s $out/stale.pending ]]; then
  sed 's/^/stale   /' "$out/stale.pending"
  fail=$((fail + 1))
fi

for p in "${projects[@]}"; do
  dir=integrations/sbt/analysis/target/out/jvm/scala-3.8.4/$p/analysis
  before=$out/$p.previous
  actual=$out/$p.pending
  awk -v p="$p" '$1 == p' "$old" > "$before"
  missing="$p (no-analysis) - pending"
  status=0
  if [[ ! -f $dir/scalac.json || ! -f $dir/teq.json ]]; then
    if [[ ! -f $dir/scalac.json || ! -f $dir/teq-error.txt ]]; then
      echo "FAIL $p: missing oracle output; $out/sbt.log"
      exit 1
    fi
    echo "$missing" > "$actual"
    if (( !update )); then
      if ! grep -Fxq "$missing" "$before"; then
        echo "FAIL $p: no analysis (teq: $(head -c 300 "$dir/teq-error.txt"))"
        status=1
      fi
      if grep -Fvx "$missing" "$before" > "$out/$p.stale"; then
        sed 's/^/stale   /' "$out/$p.stale"
        status=1
      fi
    fi
  else
    cp "$dir/scalac.json" "$out/$p.scalac.json" || exit 1
    cp "$dir/teq.json" "$out/$p.teq.json" || exit 1
    [ -f "$dir/teq-costs.json" ] && cp "$dir/teq-costs.json" "$out/$p.costs.json"
    compare=(python3 tests/analysis/compare.py "$dir/scalac.json" "$dir/teq.json" --expect tests/analysis/expected.txt --case "$p")
    if (( update )); then
      "${compare[@]}" --emit-pending > "$actual" 2> "$out/$p.txt" || status=$?
    else
      "${compare[@]}" --pending "$before" > "$out/$p.txt" 2>&1 || status=$?
    fi
    if (( status )); then
      echo "FAIL $p"
      grep -v "^exact\|^mapped\|^shape" "$out/$p.txt" | head -20
      (( update )) && exit 1
    fi
    tail -1 "$out/$p.txt"
  fi
  if (( update )); then
    if (( add_new )); then
      cat "$actual" >> "$next"
    else
      comm -12 "$before" "$actual" >> "$next" || exit 1
      comm -13 "$before" "$actual" > "$out/$p.new" || exit 1
      if [[ -s $out/$p.new ]]; then
        echo "FAIL $p: --add-new required for"
        cat "$out/$p.new"
        status=1
      fi
    fi
  fi
  if (( status )); then fail=$((fail + 1)); else pass=$((pass + 1)); fi
done
if (( ! ${#selected[@]} && rel_here )); then
  if python3 tests/analysis/relations.py tests/analysis/relations.txt "$out" > "$out/relations.txt" 2>&1; then
    pass=$((pass + 1))
  else
    fail=$((fail + 1))
    grep FAIL "$out/relations.txt"
  fi
  tail -1 "$out/relations.txt"
fi
echo "analysis: $pass passed, $fail failed (${#projects[@]} projects, compare_test and the relations)"
if (( update )); then
  sort -u -o "$next" "$next" || exit 1
  removed=$(comm -23 "$old" "$next" | wc -l) || exit 1
  added=$(comm -13 "$old" "$next" | wc -l) || exit 1
  {
    echo "# Generated by tests/analysis.sh --update. These lines are what teq's analysis DIFFERS FROM SCALAC"
    echo "# in and is NOT YET MENDED. None is a mapping. A line leaves only by tests/analysis.sh --update"
    echo "# once its difference is gone."
    cat "$next"
  } > "$out/generated.pending" && mv "$out/generated.pending" "$pending" || exit 1
  echo "analysis --update: records removed $removed, records added $added"
fi
pieces_end $((fail > 0)) passed=$pass failed=$fail projects=${#projects[@]}
[ $fail = 0 ]
