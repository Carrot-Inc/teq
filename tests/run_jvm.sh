#!/usr/bin/env bash
# Runs every tests/cases program through `teq compiler build --target jvm` and `java`, linked against
# scala-library's jar (the JVM's one mode, the jar pinned on the class path and beside the
# program under java), and compares the output with the same .expected files
# as tests/run.sh: real Scala on the JVM produced them, so
# they are the oracle as they are. The tests whose expectations come from Scala.js (a
# `//> using platform js` directive: doubles print as JS prints them) are compared with
# tests/jvm-expected/<name>.expected, which real Scala on the JVM produced from the same source
# without that directive (`scala-cli run -S 3.8.4`); without such a file the test is skipped.
# The expectations are the output on JDK 24, the JDK the JVM target's references run on; a case
# that prints a message of the JDK's own which another major words otherwise (an exception's text)
# has that major's expectation beside, tests/jvm-expected/<name>.jdk<major>.expected, which
# scalac 3.8.4's run on that JDK wrote (`scala-cli run -S 3.8.4 --jvm system`, that JDK's java
# first on the PATH, from the repository's root under TZ=UTC), and which a run on that major compares.
#
# The cases expected to fail are tests/pending/jvm.txt (tests/support/pending.py): the run fails when a listed
# case passes and when an unlisted one fails; `--update` takes the cases that pass now out of the list, `--add`
# writes the unlisted failures in (for the change that brings the cases), and either writes the suite's row of
# the board, tests/board/suites/jvm.tsv, whose passing cases the other suites over them read. Failures are classified:
#   backend   the JVM backend reported a construct it does not support (exit code 3)
#   compile   any other compile failure
#   verify    the JVM rejected a class (VerifyError, ClassFormatError, linkage errors)
#   exception the program threw
#   output    the program ran and printed something else
#   timeout   the program ran too long
# A `// jars: <names>` line puts those jars on the class path (tests/support/jars.sh); a test with
# one of them missing from the coursier cache is not run: no pass, `cannot run` on the board, and a line
# naming it that the gate fails.
# A `// jvm-dep: group:artifact:version` adds a dependency for the JVM alone.
# The underlying-value selection keeps its operand's line in the method's LineNumberTable (underlying_line/list.sh).
# The wide branch in Wide.f skips its then arm with a wide jump (wide_branch/list.sh).
# A frame's locals end at the last slot holding a value (frame_locals_end_at_a_value/list.sh, listed from scalac's class files).
# Several tests run at once (JOBS, by default the number of cores).
# `--java-output-version=N` writes the class files for that Java release in the place of the
# default, against the same list.
# At the default version the class files are also checked to be a function of the sources: the
# API side of the application corpus (bench/app), large enough for the parser's threads, is built
# DETERMINISM_BUILDS times (5 by default) and the jars have to agree byte for byte; without the
# corpus's jars in the coursier cache the check is left out. And the static forwarders of a
# mirror class have to stand in scalac's order: javap's listing of
# tests/support/forwarders/forwarders.scala against forwarders.expected, javap's of scalac's
# class file (left out without javap). And a class's constructor calls the `$init$` of the traits it mixes in anew in
# scalac's order: tests/support/trait_inits/list.sh's listing of trait_inits.scala against trait_inits.expected,
# listed from scalac's class files (left out without javap). And an anonymous class's methods have the flags
# scalac gives them, a `final def` final, the class's own and a quote's copy at an expansion's site:
# tests/support/anon_final/list.sh's listing against anon_final.expected, listed from scalac's class files. And each program of tests/support/abi, built as a module's
# products, has scalac's layout of the members its `// abi:` line names: the names, descriptors and
# flags tests/support/abi/listing.py reads from its class files against <name>.expected, which
# tests/support/abi/expected.sh writes from scalac 3.8.4's. And an inline call's binding stays where
# scalac's does: tests/support/inline_bindings/list.sh's listing of tests/cases/inline_binding_refs
# against inline_bindings.expected, listed from scalac's class files (left out without javap). And a jar's companion
# is never touched before `new` of its case class, whatever bodies the build converted for a macro's run, where the
# program's own companion that runs code is: tests/support/jar_companion_touch/list.sh's listing of
# jar_companion_touch.scala against jar_companion_touch.expected (left out without javap or the jars). And a
# constructor loads its parameter where it reads its immutable parameter accessor by an identifier or as `this.s` of
# an effectively final one (`Constructors.intoConstr`): tests/support/final_select/list.sh's listing of final_select.scala
# against final_select.expected, listed from scalac's class files (left out without javap). And a `synchronized` block
# enters its monitor, exits it on the normal path and in a catch-any handler that rethrows, as scalac's does:
# tests/support/synchronized/list.sh's listing of synchronized.scala against synchronized.expected, listed from scalac's
# class files (left out without javap). And a constructor calls
# its by-name parameter's thunk where its code reads the parameter, a closure there capturing the thunk:
# tests/support/byname_ctor/list.sh's listing of byname_ctor.scala against byname_ctor.expected, listed from scalac's
# class files (left out without javap). And a library's value read through an inline call is a call of its getter
# where scalac's client calls it, at one worker and at eight: tests/support/library_value_reads/list.sh's listing of
# library_value_reads.scala against library_value_reads.expected, listed from scalac's class files (left out without
# javap or the jars). And a library's inline body that leaves out a default argument records, in the client that
# expands it, the used names scalac's records, the default getter among them, at one worker and at eight:
# tests/support/library_value_names/names.py's comparison of the analysis answer for library_value_names.scala
# with scalac.txt, scalac's own record (left out without the jars).
cd "$(dirname "$0")/.."
# The lists are sorted bytewise: `sort -u` and `comm` under a locale's collation would take
# `tail_calls` and `tailcalls` for one name. The character set stays the locale's, which java's
# output encoding follows.
export LC_COLLATE=C
TEQ=${TEQ:-./target/release/teq}
export TZ=UTC  # an archive entry's DOS time is local time: the recorded bytes are UTC's
JDK_MAJOR=$(java -version 2>&1 | sed -nE '1s/^[^"]*"([0-9]+).*/\1/p')
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4)}
out=out/jvm-tests
update=
add=
VERSION=
for arg in "$@"; do
  case $arg in
    --update) update=--update ;;
    --add) add=--add ;;
    --java-output-version=*) VERSION=${arg#*=} ;;
  esac
done
# TEQ_CASES names the cases of the run alone (tests/support/cases.sh): its line says so, no list is written
. tests/support/cases.sh
cases_filter_begin jvm tests/cases TEQ_CASES "$@"
[ -n "$VERSION" ] && out=$out-$VERSION
rm -rf "$out"
mkdir -p "$out"

# A `// os: windows` or `// os: unix` line keeps a case to that system (Git's bash is Windows): on the other
# it is skipped, and its line in the list stands as it is.
case $(uname -s) in MINGW* | MSYS* | CYGWIN*) HERE_OS=windows ;; *) HERE_OS=unix ;; esac
other_os() {
  local os
  os=$(grep -h -o '^// os: [a-z]*' "$1" "$1"/*.scala 2> /dev/null | head -1)
  [ -n "$os" ] && [ "${os#// os: }" != "$HERE_OS" ]
}
export HERE_OS
export -f other_os

run_one() {
  src=$1
  name=$(basename "$src" .scala)
  expected="tests/cases/$name.expected"
  if other_os "$src"; then
    echo "skip $name" > "$out/$name.result"
    echo "$name" > "$out/$name.otheros"
    return
  fi
  if grep -q -h '^//> using platform js' "$src" "$src"/*.scala 2>/dev/null; then
    expected="tests/jvm-expected/$name.expected"
    if [ ! -f "$expected" ]; then
      echo "skip $name" > "$out/$name.result"
      return
    fi
  fi
  [ -f "tests/jvm-expected/$name.jdk$JDK_MAJOR.expected" ] && expected="tests/jvm-expected/$name.jdk$JDK_MAJOR.expected"
  flags=$(grep -h -o '^// teq: .*' "$src" "$src"/*.scala 2>/dev/null | head -1 | sed 's|^// teq: ||')
  . tests/support/jars.sh
  jars_of "$src" jvm
  if ! jars_require "$name"; then
    echo "nojar $name" > "$out/$name.result"
    echo "$name" > "$out/$name.nojar"
    return
  fi
  cp=$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar${JARS_CP:+:$JARS_CP}
  flags="$flags --classpath $cp"
  [ -n "$VERSION" ] && flags="$flags --java-output-version $VERSION"
  timeout 20 "$TEQ" compiler build "$src" $flags --target jvm -o "$out/$name.jar" > "$out/$name.compile" 2>&1
  code=$?
  if [ $code -eq 3 ]; then
    echo "backend $name" > "$out/$name.result"
    return
  elif [ $code -ne 0 ]; then
    echo "compile $name" > "$out/$name.result"
    return
  fi
  # no perf data file: on Linux a JVM whose pid's file another process holds warns about it on stdout
  timeout 30 java -Xss512m -XX:+UseSerialGC -XX:TieredStopAtLevel=1 -XX:-UsePerfData -Xshare:auto -cp "$out/$name.jar${cp:+:$cp}" TeqMain > "$out/$name.actual" 2> "$out/$name.err"
  code=$?
  if [ $code -eq 0 ] && diff -q <(expectation_without_summary "$expected") "$out/$name.actual" > /dev/null; then
    echo "pass $name" > "$out/$name.result"
  elif [ $code -eq 124 ]; then
    echo "timeout $name" > "$out/$name.result"
  elif grep -q -E 'VerifyError|ClassFormatError|IncompatibleClassChangeError|NoSuchMethodError|NoSuchFieldError|AbstractMethodError|NoClassDefFoundError|IllegalAccessError|BootstrapMethodError|LambdaConversionException' "$out/$name.err"; then
    echo "verify $name" > "$out/$name.result"
  elif [ $code -ne 0 ]; then
    echo "exception $name" > "$out/$name.result"
  else
    echo "output $name" > "$out/$name.result"
  fi
}
export -f run_one
export TEQ VERSION out JDK_MAJOR

. tests/support/jars.sh
export JARS_FATAL; JARS_FATAL=$(mktemp "${TMPDIR:-/tmp}/jars-fatal.XXXXXX")
case_sources tests/cases TEQ_CASES | xargs -P "$JOBS" -I{} bash -c 'run_one {}'
jars_fatal_check
# a case whose run_one ended before writing its result (killed, out of memory) fails, named
case_sources tests/cases TEQ_CASES | while read -r src; do
  name=$(basename "$src" .scala)
  [ -f "$out/$name.result" ] || echo "noresult $name" > "$out/$name.result"
done

cat "$out"/*.result | sort > "$out/results.txt"
status=0
for kind in backend compile verify exception output timeout noresult; do
  names=$(grep "^$kind " "$out/results.txt" | cut -d' ' -f2 | tr '\n' ' ')
  [ -n "$names" ] && echo "$kind: $names"
done
nojar=$(cat "$out"/*.nojar 2> /dev/null | tr '\n' ' ')
[ -n "$nojar" ] && echo "not run, a jar of theirs not in the coursier cache: $nojar"
cat "$out"/*.otheros 2> /dev/null | sort > "$out/otheros.txt"
skipped=$(grep '^skip ' "$out/results.txt" | cut -d' ' -f2 | sort | comm -23 - "$out/otheros.txt" | tr '\n' ' ')
[ -n "$skipped" ] && echo "skipped (expectations from Scala.js): $skipped"
otheros=$(tr '\n' ' ' < "$out/otheros.txt")
[ -n "$otheros" ] && echo "skipped (another system's): $otheros"
grep '^pass ' "$out/results.txt" | cut -d' ' -f2 | sort > "$out/passing.txt"
# The run held to the list of the cases expected to fail (tests/support/pending.py): a case that is skipped, or
# not run for a jar the cache lacks, is not judged, and its place in the list stands.
cat "$out"/*.nojar 2> /dev/null | sort > "$out/nojar.txt"
: > "$out/otherstd.txt"
awk 'FILENAME == ARGV[1] { os[$1]; next } FILENAME == ARGV[2] { nojar[$1]; next } FILENAME == ARGV[3] { std[$1]; next }
  $2 in os { print "skip " $2 "\tanother system'"'"'s"; next }
  $2 in std { print "skip " $2 "\tanother std'"'"'s"; next }
  $2 in nojar { print "skip " $2 "\ta jar of its not in the coursier cache"; next }
  $1 == "skip" { print "skip " $2 "\tits expectation is Scala.js'"'"'s"; next }
  $1 == "pass" { print "pass " $2; next }
  { print "fail " $2 "\t" $1 }' "$out/otheros.txt" "$out/nojar.txt" "$out/otherstd.txt" "$out/results.txt" > "$out/pending.txt"
python3 tests/support/pending.py jvm "$out/pending.txt" ${CASES_FILTERED:+--partial} $update $add || status=1
cases_judged "$out/pending.txt" || status=1

# aux_not_run <check> <why>: an auxiliary check below whose prerequisite is absent before anything is tried (a tool
# or a jar not in the coursier cache): its skip line, which the gate fails, and the count of checks not run; never
# a success.
aux_not_run=0
aux_not_run() {
  echo "skip $1: $2"
  aux_not_run=$((aux_not_run + 1))
}
same_jars() {
  . tests/support/jars.sh
  local cp="" name path
  for name in scala-library cats-kernel cats-core sourcecode; do
    path=$(jar_of "$name")
    [ -e "$path" ] || { aux_not_run "the corpus's determinism" "not in the coursier cache: $name"; return 0; }
    cp="$cp:$path"
  done
  cp=${cp#:}
  local work=$out/corpus
  if ! timeout 120 python3 bench/app/gen.py "$work/src" > "$work.gen.log" 2>&1; then
    echo "DIFFERENT BUILDS: the corpus was not generated (see $work.gen.log)"
    return 1
  fi
  local i sums=""
  for i in $(seq 1 "${DETERMINISM_BUILDS:-5}"); do
    if ! timeout 120 "$TEQ" compiler build "$work/src/shared" "$work/src/api" --classpath "$cp" --target jvm -o "$work/api-$i.jar" > "$work/api-$i.log" 2>&1; then
      echo "DIFFERENT BUILDS: build $i of the corpus failed (see $work/api-$i.log)"
      return 1
    fi
    sums="$sums $(cksum < "$work/api-$i.jar" | tr ' ' '-')"
  done
  local distinct
  distinct=$(printf '%s\n' $sums | sort -u | wc -l | tr -d ' ')
  if [ "$distinct" != 1 ]; then
    echo "DIFFERENT BUILDS: $distinct distinct jars of the api corpus in ${DETERMINISM_BUILDS:-5} builds ($work/api-*.jar)"
    return 1
  fi
}
forwarder_order() {
  command -v javap > /dev/null || { aux_not_run forwarder_order "no javap"; return 0; }
  local work=$out/forwarders
  if ! timeout 60 "$TEQ" compiler build tests/support/forwarders/forwarders.scala --target jvm --classpath "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" -o "$work" > "$work.log" 2>&1; then
    echo "FORWARDERS: the fixture does not build (see $work.log)"
    return 1
  fi
  javap -p -s "$work/p/statusCode.class" | awk '/^  public static/ { name = $0; sub(/\(.*/, "", name); sub(/.* /, "", name) } /descriptor:/ { print name $2 }' > "$work.txt"
  if ! diff tests/support/forwarders/forwarders.expected "$work.txt" > "$work.diff"; then
    echo "FORWARDERS: the mirror class's forwarders are not in scalac's order"
    head -10 "$work.diff"
    return 1
  fi
}
anon_final() {
  command -v python3 > /dev/null || { aux_not_run anon_final "no python3"; return 0; }
  local work=$out/anon_final
  rm -rf "$work"
  if ! timeout 60 "$TEQ" compiler build tests/support/anon_final/Mac.scala tests/support/anon_final/Use.scala --target jvm --products "$work" --classpath "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" > "$work.log" 2>&1; then
    echo "ANON FINAL: the fixture does not build (see $work.log)"
    return 1
  fi
  bash tests/support/anon_final/list.sh "$work" > "$work.txt"
  if ! diff tests/support/anon_final/anon_final.expected "$work.txt" > "$work.diff"; then
    echo "ANON FINAL: an anonymous class's methods, plain or a quote's copy, do not have scalac's flags"
    head -10 "$work.diff"
    return 1
  fi
}
trait_inits() {
  command -v javap > /dev/null || { aux_not_run trait_inits "no javap"; return 0; }
  local work=$out/trait_inits
  rm -rf "$work"
  if ! timeout 60 "$TEQ" compiler build tests/support/trait_inits/trait_inits.scala --target jvm --products "$work" > "$work.log" 2>&1; then
    echo "TRAIT INITS: the fixture does not build (see $work.log)"
    return 1
  fi
  bash tests/support/trait_inits/list.sh "$work" > "$work.txt"
  if ! diff tests/support/trait_inits/trait_inits.expected "$work.txt" > "$work.diff"; then
    echo "TRAIT INITS: a constructor's trait initialisers are not scalac's"
    head -10 "$work.diff"
    return 1
  fi
}
inline_bindings() {
  command -v javap > /dev/null || { aux_not_run inline_bindings "no javap"; return 0; }
  local work=$out/inline_bindings
  rm -rf "$work"
  if ! timeout 60 "$TEQ" compiler build tests/cases/inline_binding_refs/*.scala --target jvm --products "$work" --classpath "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" > "$work.log" 2>&1; then
    echo "INLINE BINDINGS: the fixture does not build (see $work.log)"
    return 1
  fi
  bash tests/support/inline_bindings/list.sh "$work" > "$work.txt"
  if ! diff tests/support/inline_bindings/inline_bindings.expected "$work.txt" > "$work.diff"; then
    echo "INLINE BINDINGS: an inline call's binding does not stay where scalac's does"
    head -10 "$work.diff"
    return 1
  fi
}
jar_companion_touch() {
  command -v javap > /dev/null || { aux_not_run jar_companion_touch "no javap"; return 0; }
  local src=tests/support/jar_companion_touch/jar_companion_touch.scala work=$out/jar_companion_touch
  . tests/support/jars.sh
  jars_of "$src" jvm
  jars_require jar_companion_touch || { aux_not_run jar_companion_touch "not in the coursier cache:$JARS_MISSING"; return 0; }
  rm -rf "$work"
  if ! timeout 120 "$TEQ" compiler build "$src" --target jvm --products "$work" --classpath "$JARS_CP" > "$work.log" 2>&1; then
    echo "JAR COMPANION TOUCH: the fixture does not build (see $work.log)"
    return 1
  fi
  bash tests/support/jar_companion_touch/list.sh "$work" > "$work.txt"
  if ! diff tests/support/jar_companion_touch/jar_companion_touch.expected "$work.txt" > "$work.diff"; then
    echo "JAR COMPANION TOUCH: a companion touched before \`new\` is not the program's own"
    head -10 "$work.diff"
    return 1
  fi
}
library_value_reads() {
  command -v javap > /dev/null || { aux_not_run library_value_reads "no javap"; return 0; }
  local src=tests/support/library_value_reads/library_value_reads.scala work t
  . tests/support/jars.sh
  jars_of "$src" jvm
  jars_require library_value_reads || { aux_not_run library_value_reads "not in the coursier cache:$JARS_MISSING"; return 0; }
  for t in 1 8; do
    work=$out/library_value_reads.$t
    rm -rf "$work"
    if ! timeout 120 "$TEQ" compiler build "$src" --target jvm --products "$work" --classpath "$JARS_CP" --threads $t > "$work.log" 2>&1; then
      echo "LIBRARY VALUE READS: the fixture does not build at $t workers (see $work.log)"
      return 1
    fi
    bash tests/support/library_value_reads/list.sh "$work" "$JARS_CP" > "$work.txt"
    if ! diff tests/support/library_value_reads/library_value_reads.expected "$work.txt" > "$work.diff"; then
      echo "LIBRARY VALUE READS: at $t workers, a library's value read through an inline call is not called where scalac's client calls it"
      head -10 "$work.diff"
      return 1
    fi
  done
}
library_value_names() {
  local src=tests/support/library_value_names/library_value_names.scala work t
  . tests/support/jars.sh
  jars_of "$src" jvm
  jars_require library_value_names || { aux_not_run library_value_names "not in the coursier cache:$JARS_MISSING"; return 0; }
  python3 tests/support/library_value_names/names.py --self-test > /dev/null || { echo "LIBRARY VALUE NAMES: the comparison's self-test fails"; return 1; }
  for t in 1 8; do
    work=$out/library_value_names.$t
    rm -rf "$work"
    if ! timeout 120 "$TEQ" compiler build "$src" --target jvm --products "$work" --classpath "$JARS_CP" --threads $t --analysis-version 3 > "$work.json" 2> "$work.log"; then
      echo "LIBRARY VALUE NAMES: the fixture does not build at $t workers (see $work.log)"
      return 1
    fi
    if ! python3 tests/support/library_value_names/names.py "$work.json" tests/support/library_value_names/scalac.txt > "$work.diff"; then
      echo "LIBRARY VALUE NAMES: at $t workers, the client's used names are not scalac's"
      head -10 "$work.diff"
      return 1
    fi
  done
}
case_listing() {
  local name=$1 case_name
  local fixture=tests/support/$name
  shift
  if [ $# = 0 ]; then set -- "$name"; fi
  local jars=()
  for case_name in "$@"; do jars+=("$out/$case_name.jar"); done
  command -v javap > /dev/null || { aux_not_run "$name" "no javap"; return 0; }
  bash "$fixture/list.sh" "${jars[@]}" > "$out/$name.list" || return 1
  diff -u "$fixture/$name.expected" "$out/$name.list"
}
java_enum_ctor() {
  command -v javap > /dev/null || { aux_not_run java_enum_ctor "no javap"; return 0; }
  local fixture=tests/support/java_enum_ctor work=$out/java_enum_ctor
  rm -rf "${work:?}"
  if ! timeout 60 "$TEQ" compiler build "$fixture/java_enum_ctor.scala" --target jvm --products "$work" --classpath "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" > "$work.log" 2>&1; then
    echo "JAVA ENUM CTOR: the fixture does not build (see $work.log)"
    return 1
  fi
  bash "$fixture/list.sh" "$work" > "$work.txt" && diff -u "$fixture/java_enum_ctor.expected" "$work.txt"
}
final_select() {
  command -v javap > /dev/null || { aux_not_run final_select "no javap"; return 0; }
  local work=$out/final_select
  rm -rf "$work"
  if ! timeout 60 "$TEQ" compiler build tests/support/final_select/final_select.scala --target jvm --products "$work" --classpath "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" > "$work.log" 2>&1; then
    echo "FINAL SELECT: the fixture does not build (see $work.log)"
    return 1
  fi
  bash tests/support/final_select/list.sh "$work" > "$work.txt"
  if ! diff tests/support/final_select/final_select.expected "$work.txt" > "$work.diff"; then
    echo "FINAL SELECT: a constructor reads the accessor where scalac's loads its parameter, or the other way"
    head -10 "$work.diff"
    return 1
  fi
}
byname_ctor() {
  command -v javap > /dev/null || { aux_not_run byname_ctor "no javap"; return 0; }
  local work=$out/byname_ctor
  rm -rf "$work"
  if ! timeout 60 "$TEQ" compiler build tests/support/byname_ctor/byname_ctor.scala --target jvm --products "$work" --classpath "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" > "$work.log" 2>&1; then
    echo "BYNAME CTOR: the fixture does not build (see $work.log)"
    return 1
  fi
  bash tests/support/byname_ctor/list.sh "$work" > "$work.txt"
  if ! diff tests/support/byname_ctor/byname_ctor.expected "$work.txt" > "$work.diff"; then
    echo "BYNAME CTOR: a constructor reads its by-name parameter's field where scalac's calls the parameter, or the other way"
    head -10 "$work.diff"
    return 1
  fi
}
synchronized_shape() {
  command -v javap > /dev/null || { aux_not_run synchronized_shape "no javap"; return 0; }
  local work=$out/synchronized
  rm -rf "$work"
  if ! timeout 60 "$TEQ" compiler build tests/support/synchronized/synchronized.scala --target jvm --products "$work" --classpath "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" > "$work.log" 2>&1; then
    echo "SYNCHRONIZED: the fixture does not build (see $work.log)"
    return 1
  fi
  bash tests/support/synchronized/list.sh "$work" > "$work.txt"
  if ! diff tests/support/synchronized/synchronized.expected "$work.txt" > "$work.diff"; then
    echo "SYNCHRONIZED: a block's monitor instructions or handler differ from scalac's"
    head -10 "$work.diff"
    return 1
  fi
}
abi_layout() {
  command -v python3 > /dev/null || { aux_not_run abi_layout "no python3"; return 0; }
  local f name work fails=0
  mkdir -p "$out/abi"
  : > "$out/abi/results.txt"
  for f in tests/support/abi/*.scala; do
    name=$(basename "$f" .scala)
    work=$out/abi/$name
    if ! timeout 60 "$TEQ" compiler build "$f" --target jvm --products "$work" --classpath "$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar" > "$work.log" 2>&1; then
      echo "ABI: tests/support/abi/$name.scala does not build (see $work.log)"
      printf 'fail %s\tdoes not build\n' "$name" >> "$out/abi/results.txt"
      continue
    fi
    python3 tests/support/abi/listing.py "$work" $(sed -n 's|^// abi: ||p' "$f") > "$work.txt"
    if ! diff "tests/support/abi/$name.expected" "$work.txt" > "$work.diff"; then
      echo "ABI: the class files of tests/support/abi/$name.scala are not in scalac's layout"
      head -10 "$work.diff"
      printf 'fail %s\tnot in scalac'"'"'s layout: %s\n' "$name" "$(grep -m1 '^[<>]' "$work.diff" | tr '\t' ' ' | cut -c1-160)" >> "$out/abi/results.txt"
    else
      printf 'pass %s\n' "$name" >> "$out/abi/results.txt"
    fi
  done
  # The fixtures held to the list of those expected to fail (tests/pending/jvm-abi.txt).
  python3 tests/support/pending.py jvm-abi "$out/abi/results.txt" $update $add || fails=1
  return $fails
}
if [ -n "$CASES_FILTERED" ]; then
  cases_skipped "the auxiliary checks (same_jars to abi_layout, jvm-abi's list)"
elif [ -z "$VERSION" ]; then
  same_jars || status=1
  forwarder_order || status=1
  trait_inits || status=1
  anon_final || status=1
  inline_bindings || status=1
  jar_companion_touch || status=1
  library_value_reads || status=1
  library_value_names || status=1
  case_listing member_inherited_signatures member_inherited_abstract_first member_inherited_body_first \
    member_inherited_implemented_abstract_first member_inherited_implemented_body_first || status=1
  case_listing super_call_interface_order || status=1
  case_listing boolean_line_marks || status=1
  case_listing if_join_value_throw || status=1
  case_listing equality_helper_initialization || status=1
  case_listing underlying_line || status=1
  case_listing wide_branch || status=1
  case_listing frame_locals_end_at_a_value || status=1
  java_enum_ctor || status=1
  final_select || status=1
  byname_ctor || status=1
  synchronized_shape || status=1
  abi_layout || status=1
fi
count() { grep -c "^$1 " "$out/results.txt"; }
cases_line "$(count pass) passed, $(count backend) backend, $(count compile) compile, $(count verify) verify, $(count exception) exception, $(count output) output, $(count timeout) timeout, $(count nojar) not run for a jar, $aux_not_run checks not run, $(count skip) skipped"
exit $status
