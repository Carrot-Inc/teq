#!/usr/bin/env bash
# The parallel typer at two and sixteen workers, where one worker's output has to be the others':
# every scenario runs the same program at `--threads 1`, then at each count of WORKERS_COUNTS
# (`2 16` by default), and compares what it prints, several times where the workers' schedule
# decides whether a defect shows. `TEQ` names the binary; `TEQ_SHAKE` set in the environment
# reaches every run (src/shake.rs). Every forked build sweeps its merged program for a worker's
# id left (`TEQ_MERGE_SWEEP=1`), and the assertion-enabled build checks
# the parallel merge against the serial walk's order (`TEQ_MERGE_TRACE=1`).
cd "$(dirname "$0")/.."
. tests/support/pending.sh
pending_fails_args workers "" "$@"
TEQ=${TEQ:-./target/release/teq}
# what every check runs: without one, no check runs and none passes
for tool in timeout cmp diff node java; do
  command -v $tool > /dev/null || { echo "workers: no $tool on the PATH: no check run"; echo "workers: 0 passed, 1 failed"; exit 1; }
done
[ -x "$TEQ" ] || { echo "workers: no binary at $TEQ: no check run"; echo "workers: 0 passed, 1 failed"; exit 1; }
COUNTS=${WORKERS_COUNTS:-2 16}
export TEQ_MERGE_SWEEP=${TEQ_MERGE_SWEEP:-1}
export TEQ_MERGE_TRACE=${TEQ_MERGE_TRACE:-1}
. tests/support/jars.sh
pass=0
fail=0
ok() { pass=$((pass + 1)); }
# not_run <check> <why>: a check whose prerequisite is absent before anything is tried (a jar not in the coursier
# cache): its skip line, which the gate fails, no pass, and `cannot run` on the board.
skipped=0
not_run() {
  echo "skip $1: $2"
  skipped=$((skipped + 1))
  pending_skip "$1" "$2"
}
bad() {
  said_fail "$1${said_why:-}"
  said_why=
  fail=$((fail + 1))
}
# saw <pattern> <command...>: whether the command's output holds the pattern a check refuses (its then-branch fails
# the check). A command that did not run (a launch failure 126 or 127, a limit 124 or 125, a signal 128 and up) counts
# as seen, the check's failure with its reason added to the line: the pattern's absence says nothing of a command that
# did not run.
# not_ran <code>: whether a run's status says it did not run (a launch failure, a limit, a signal)
not_ran() { case $1 in 124 | 125 | 126 | 127 | 1[3-9][0-9] | 2[0-9][0-9]) return 0 ;; esac; return 1; }
said_why=
saw() {
  local pat=$1 said code
  shift
  said=$("$@" 2>&1)
  code=$?
  case $code in
    124 | 125 | 126 | 127 | 1[3-9][0-9] | 2[0-9][0-9]) said_why=" (its command did not run: exit $code)"; return 0 ;;
  esac
  grep -q -- "$pat" <<< "$said"
}
work=out/workers
rm -rf "$work"
mkdir -p "$work"
# The checks expected to fail are tests/pending/workers.txt, by the name on their FAIL line (tests/support/pending.sh):
# the suite fails when a listed check fails no more and when an unlisted one fails; --pending-update takes the
# checks that pass now out of the list, --pending-add writes the unlisted failures in.
. tests/support/pending.sh
pending_fails_begin workers "$work" "$@"

# one <name> <count> <teq arguments...>: one invocation at the count; `run <inputs...>` is a build of
# the inputs to $work/<name>.<count>.js followed by node (or, with `--target jvm`, to a jar followed
# by java on it beside the jars given, tests/support/jars.sh's run_jvm), the streams in that order as
# the raw `teq run` printed them, so that the program's output is compared across the counts with the
# compile's notes.
one() {
  local name=$1 t=$2
  shift 2
  if [ "$1" = run ]; then
    shift
    case " $* " in
      *" --target jvm "*) run_jvm 120 "$work/$name.$t.jar" "$(classpath_of "$@")" --build "$@" --threads "$t" ;;
      *) run_js 120 "$work/$name.$t.js" "$@" --threads "$t" ;;
    esac
  else
    timeout 120 "$TEQ" "$@" --threads "$t"
  fi
}
# upstream <fixture>: the fixture's macros and the state their runs read (tests/workers/<fixture>/lib) built for
# its program (tests/workers/<fixture>/use) to read off $work/<fixture>_lib: a macro of the run suspends the unit
# that meets it at typing (dotty's `Inliner.expandMacro`), so the macros whose runs on the workers the watch's
# rows test are an upstream module's, where an application keeps its macros.
upstream() {
  rm -rf "$work/$1_lib"
  timeout 120 "$TEQ" compiler check --products "$work/$1_lib" --sourceroot "tests/workers/$1/lib" tests/workers/$1/lib/*.scala --threads 1 > /dev/null 2>&1
}
# fixture <fixture>: the arguments that compile it: its directory, or its program and its macros' library.
fixture() {
  if [ -d "tests/workers/$1/use" ]; then
    echo "tests/workers/$1/use --classpath $work/$1_lib"
  else
    echo "tests/workers/$1"
  fi
}
# The word after --classpath among the arguments, or nothing.
classpath_of() {
  while [ $# -gt 1 ]; do
    [ "$1" = --classpath ] && { echo "$2"; return; }
    shift
  done
}

# same_output <name> <trials> <teq arguments...>: the program's output at each count of COUNTS,
# each trial, against its output at one.
same_output() {
  local name=$1 trials=$2 code
  shift 2
  one "$name" 1 "$@" > "$work/$name.one" 2>&1
  code=$?
  # outputs alike from runs that did not run compare nothing
  if not_ran $code; then bad "$name: the one-worker run did not run (exit $code)"; return; fi
  local i t
  for i in $(seq 1 "$trials"); do
    for t in $COUNTS; do
      one "$name" $t "$@" > "$work/$name.$t" 2>&1
      if ! cmp -s "$work/$name.one" "$work/$name.$t"; then
        bad "$name: $t workers differ from one at trial $i: $(diff "$work/$name.one" "$work/$name.$t" | head -3 | tr '\n' ' ' | cut -c1-200)"
        return
      fi
    done
  done
  ok
}

# known <name> <mechanism> <trials> <teq arguments...>: a failure met above one worker by the measurement of
# the parallel typer's causes, reduced and left for its repair: counted apart and
# printed with its mechanism while the counts of COUNTS print otherwise than one, a pass once they do not.
known=0
known() {
  local name=$1 mechanism=$2 trials=$3 code
  shift 3
  one "$name" 1 "$@" > "$work/$name.one" 2>&1
  code=$?
  if not_ran $code; then bad "$name: the one-worker run did not run (exit $code)"; return; fi
  local i t
  for i in $(seq 1 "$trials"); do
    for t in $COUNTS; do
      one "$name" $t "$@" > "$work/$name.$t" 2>&1
      if ! cmp -s "$work/$name.one" "$work/$name.$t"; then
        echo "KNOWN $name: $t workers differ from one ($mechanism): $(diff "$work/$name.one" "$work/$name.$t" | grep '^> .' | head -1 | cut -c1-120)"
        known=$((known + 1))
        return
      fi
    done
  done
  ok
}

# same_lines <name> <pattern> <trials> <teq arguments...>: as same_output, of what the pattern
# matches and the exit status alone, where the rest (a profile's times) differs anyway.
same_lines() {
  local name=$1 pattern=$2 trials=$3
  shift 3
  { one "$name" 1 "$@" 2>&1; echo "exit $?"; } | grep -oE "$pattern|^exit [0-9]+" > "$work/$name.one"
  local i t
  for i in $(seq 1 "$trials"); do
    for t in $COUNTS; do
      { one "$name" $t "$@" 2>&1; echo "exit $?"; } | grep -oE "$pattern|^exit [0-9]+" > "$work/$name.$t"
      if ! cmp -s "$work/$name.one" "$work/$name.$t"; then
        bad "$name: $t workers differ from one at trial $i: $(diff "$work/$name.one" "$work/$name.$t" | head -3 | tr '\n' ' ' | cut -c1-200)"
        return
      fi
    done
  done
  ok
}

# same_build <name> <trials> <teq compiler build arguments...>: the files a build writes (`-o`) at each
# count of COUNTS, byte for byte, against one worker's.
same_build() {
  local name=$1 trials=$2
  shift 2
  timeout 120 "$TEQ" compiler build "$@" --threads 1 -o "$work/$name.one" > /dev/null 2>&1
  local code=$?
  if not_ran $code; then bad "$name: the one-worker build did not run (exit $code)"; return; fi
  local i t
  for i in $(seq 1 "$trials"); do
    for t in $COUNTS; do
      rm -rf "$work/$name.$t"
      timeout 120 "$TEQ" compiler build "$@" --threads $t -o "$work/$name.$t" > /dev/null 2>&1
      if ! diff -rq "$work/$name.one" "$work/$name.$t" > "$work/$name.diff" 2>&1; then
        bad "$name: $t workers write other files than one at trial $i: $(head -2 "$work/$name.diff" | tr '\n' ' ' | cut -c1-200)"
        return
      fi
    done
  done
  ok
}

# An inline expansion whose result is the reference to a given the search found before the
# fork (`summonInline` after `warm` primed it), a node another worker made: the walk records
# nothing on it, and the JavaScript is one worker's.
same_build summon_before_fork 3 tests/workers/summon_before_fork

# An attached worker's interpreter reads the initialisers the signature phase registered
# before the fork (the prefix's `top_vals`), whichever worker runs the macro.
same_output registrations 8 interp tests/split/retype_reads

# A local class's opaque type marks the class in the type store by a worker's own id, which
# sizes no dense table (the run at two workers takes seconds and a quarter of a gigabyte when
# it does).
same_output opaque_local 1 interp tests/workers/opaque_local

# A `final val` of a literal type is its literal wherever it is read, by its signature, whichever
# worker types its initialiser and when: no read initialises its object (`constant_by_signature`).
same_output constant_ring 4 interp tests/workers/constant_ring

# A class checked for a macro's run on one worker while its member waits on the other: the
# check is a cell the other worker waits for, and `class_done` is published with the IR.
same_output class_cells 8 interp tests/workers/class_cells
# An object that extends `App` through a trait of another file and reads an object of a third: the entry is
# the `main` it inherits, its body its initialiser; a build for JavaScript and the interpreter each give their
# one-worker lines at each count.
same_output app_object_files 4 run tests/workers/app_object_files
same_output app_object_files_interp 4 interp tests/workers/app_object_files
# A deprecated definition of the std named in three files, by a term in one and by a type in each of the two
# others: every name is checked by its own target's mark, so the warnings are scalac's three at each count and
# whichever file holds the term (before, a type was warned of only once another file's term had turned the checks
# on: three warnings at one worker with the term in the first file, one with it in the last, one or two above one
# worker).
for d in deprecated_names_files deprecated_term_last_files; do
  same_output $d 8 compiler check tests/workers/$d --deprecation
  if [ "$(grep -c 'is deprecated since' "$work/$d.one")" = 3 ]; then
    ok
  else
    bad "$d: one worker's warnings are not scalac's three: $(head -2 "$work/$d.one" | tr '\n' ' ' | cut -c1-200)"
  fi
done

# A typing of more than 65,535 variables names them by their place in it as any typing does
# (`TVarInfo::shown`, 24 bits), never by the count of variables its worker made before.
{ echo 'def id[T](x: T): T = x'; echo 'def arity[F[_, _], A, B](x: F[A, B]): String = "two"'; echo 'def big(): Unit = {'
  yes '  id(1)' | head -65536; echo '  println(arity(Tuple1(1)))'; echo '}'; } > "$work/many_vars.scala"
same_output many_vars 1 compiler check "$work/many_vars.scala"

# A by-name parameter's class, an arity class another worker may have made, is no tuple class:
# `(=> Int) => Int` is shown so at every count (`registered_arity_class`).
same_output byname_types 2 compiler check tests/errors/byname_types.scala

# A library class another thread is completing is waited for before its type parameters are read
# (`settle_class`, `complete_class_tparams`): an array test's element class reads them whole, and
# each of the five tests the type arguments leave unchecked is warned of at every count.
same_output array_test_unchecked 6 compiler check tests/errors/array_test_unchecked.scala --target jvm --werror

# An inline definition's check is its body's wherever a call asks for it first: its errors are
# reported once, at the definition, its calls not expanded, and its plain match warned of once,
# the sealed std class's children completed (`check_definition_in`, the merge's matches and the
# workers' pending sealed files).
same_output inline_definition_failed 8 compiler check tests/errors/inline_definition_failed.scala

# What an inline definition's check leaves for the end, a type argument's bounds or a match, is
# checked once whichever workers asked for the check; each expansion's own checks stay, a quiet
# one's beside a loud one's at the same place (the merge's dedupe by the definition).
same_output inline_definition_bounds 8 compiler check tests/errors/inline_definition_bounds.scala
same_output inline_expansions_quiet 8 compiler check tests/workers/inline_expansions_quiet --werror

# Two diagnostics at one place are presented in the order one worker's walk reports them, whichever worker types what:
# a signature's error is reported by whichever worker completes the signature first, and the merge places the
# workers' diagnostics by the walk's order, a completion's at its first demand or the build given to one worker
# (`merge_diagnostics`, `events_displaced`). A larger file ahead of the error file gives that file to the second
# worker, the first stealing its last item, whose call completes the signature; shaken, the output is one worker's.
printf '// %s\n' "$(printf 'padding %.0s' $(seq 1 1000))" > "$work/padding.scala"
meeting=(compiler check "$work/padding.scala" tests/errors/param_clause_blank_line.scala)
timeout 120 "$TEQ" "${meeting[@]}" --threads 1 > "$work/meeting.one" 2>&1
differ=""
for s in $(seq 1 12); do
  for t in $COUNTS; do
    TEQ_SHAKE="$s:item,claimed,computed" timeout 120 "$TEQ" "${meeting[@]}" --threads $t > "$work/meeting.$t" 2>&1
    cmp -s "$work/meeting.one" "$work/meeting.$t" || differ="$differ $t workers under TEQ_SHAKE=$s;"
  done
done
[ -z "$differ" ] && ok || bad "diagnostics_meeting_shaken: differ from one worker at$differ"

# Two bindings of one name that denote one object, a val declared as its singleton and a wildcard import of it, are
# no ambiguity at any count (dotty's `isSameRef`, teq's `names_object`): a val whose signature another worker is
# completing is waited for, as one worker's walk reads it complete, and only this worker's own completion under way
# names nothing (before, "reference to TimelineAnimation is ambiguous" in 11 of 60 runs at eight workers shaken at
# `computed`, 2 of 20 unshaken, on master too; scalac accepts it). One worker against the hook at two and eight
# workers, each shaken at forty seeds.
timeout 120 "$TEQ" compiler check tests/cases/same_ref_bindings.scala --threads 1 > "$work/same_ref.one" 2>&1
differ=""
for s in $(seq 1 40); do
  for t in 2 8; do
    hook=()
    [ $t = 2 ] && hook=(TEQ_IDLE_WORKERS=0)
    env "${hook[@]}" TEQ_SHAKE="$s:computed" timeout 120 "$TEQ" compiler check tests/cases/same_ref_bindings.scala --threads $t > "$work/same_ref.$t" 2>&1
    cmp -s "$work/same_ref.one" "$work/same_ref.$t" || differ="$differ $t workers under TEQ_SHAKE=$s;"
  done
done
[ -z "$differ" ] && ok || bad "same_ref_shaken: differ from one worker at$differ"

# The interpreter names the builtin of an extension method by the class of its receiver, which it reads off the
# method's signature: a record read before its signature is in the thread's view is asked of the typer, and a name
# composed without one is not kept. `TEQ_QNAME_BEFORE=<method>` makes the first read of that method's record in a
# thread such a read. A macro's run reads it once the workers have joined: the macro's map answers as without the
# variable (before, "no builtin for java.util.Any.storeHas (a @js template without a Scala body)" at the first
# expansion and at every later one). A condition folded where its call is typed reads it on every forked worker: the
# build at eight workers writes the bytes of one worker's without the variable (before, the condition was left
# unfolded without a word).
timeout 120 "$TEQ" compiler check tests/cases/macro_kept_map --threads 1 > "$work/kept_map.one" 2>&1
differ=""
for t in 1 8; do
  TEQ_QNAME_BEFORE=storeHas timeout 120 "$TEQ" compiler check tests/cases/macro_kept_map --threads $t > "$work/kept_map.$t" 2>&1
  cmp -s "$work/kept_map.one" "$work/kept_map.$t" || differ="$differ $t workers;"
done
[ -z "$differ" ] && [ ! -s "$work/kept_map.one" ] && ok || bad "macro_kept_map_before_signature: differ from the plain check at$differ"
timeout 120 "$TEQ" compiler build tests/workers/folded_before_signature -o "$work/folded.one.js" --threads 1 > "$work/folded.one" 2>&1
differ=""
for method in toUpperCase contains split; do
  for t in 1 8; do
    TEQ_QNAME_BEFORE=$method timeout 120 "$TEQ" compiler build tests/workers/folded_before_signature -o "$work/folded.$t.js" --threads $t > "$work/folded.$t" 2>&1
    cmp -s "$work/folded.one.js" "$work/folded.$t.js" && cmp -s "$work/folded.one" "$work/folded.$t" || differ="$differ $method at $t workers;"
  done
done
[ -z "$differ" ] && [ -s "$work/folded.one.js" ] && ok || bad "folded_before_signature: the build differs from one worker's without the variable at$differ"

# A function literal against `PartialFunction` is a partial function literal in every worker, the
# std's `PartialFunction` another worker entered included (`is_partial_function`).
same_output partial_function_match_body 8 run tests/cases/partial_function_match_body.scala

# A given's instance a macro reads, made and published once through the given's body cell, which
# a worker whose macro reads it first waits for or makes (`check_given`).
same_output given_value 4 interp tests/workers/given_value

# A macro's runs on every worker read what other workers published after the fork: a top-level
# function, a class's body and its check, the templates of the calls the function makes, and
# the interpreter's cache of them (tests/support/fork-one-bundles.txt).
same_output bundle_entries 4 interp tests/workers/bundle_entries

# A local class's nested class read the enclosing field the enclosing check marks at its end; a
# body published inside the check leaves the nested class for the check's end.
same_output nested_in_check 4 run tests/workers/nested_in_check

# An anonymous class's merge, settled before the body making it is published, completes the
# signatures of the traits it mixes in; their publication inside the merge leaves the class to the
# publication that settled it.
same_output merge_completes_signature 4 run tests/workers/merge_completes_signature

# A body published inside a merge (the inferred signature the merge completed typed it) names a
# class that body made: the publication settles that class's merge before its seal.
same_output class_made_in_merge 4 interp tests/workers/class_made_in_merge

# A publication inside a merge leaves the class under merge alone, every entry of it: another
# entry's comparison would read the signature the merge is completing and give the build to one
# worker. One busy worker (`TEQ_IDLE_WORKERS=1`) keeps the order that met it.
same_output class_under_merge 2 interp tests/workers/class_under_merge
for t in $COUNTS; do
  if TEQ_IDLE_WORKERS=1 TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" interp tests/workers/class_under_merge --threads $t; then
    bad "class_under_merge: a publication inside a merge gave the build to one worker at $t workers"
  else
    ok
  fi
done

# Where the system gives no mapping for the type store's overlays (an address-space limit here, the
# mappings being tens of GB of it), one worker types the build in place and says so, its output one
# worker's; the workers never share the store, which fails on a large build.
refused=$(ulimit -v 2000000 && one overlays_refused 4 interp tests/workers/class_under_merge 2>&1)
note="teq: no memory mapping for the type store's overlays; one worker types the build"
if [ "$(printf '%s\n' "$refused" | head -1)" = "$note" ] && [ "$(printf '%s\n' "$refused" | tail -n +2)" = "$(cat "$work/class_under_merge.one")" ]; then
  ok
else
  bad "overlays_refused: $(printf '%s\n' "$refused" | head -3 | tr '\n' ' ' | cut -c1-200)"
fi

# An abstract type member of a std trait another worker is completing is waited for, never read
# with the namer's placeholder bounds (`member_in_class`): `TEQ_ALIAS_ORDER` holds the first
# worker's completion until another worker has met it in
# progress.
TEQ_ALIAS_ORDER=MirroredElemLabels same_output alias_in_progress 3 run tests/workers/alias_in_progress

# The profile through the merge: the macro histograms' rows name the merged program's functions,
# literals and constructors, and a variable that only a profile's event reaches keeps its instance
# (`Profile::remap`, inside the merge's walk and before the variables' closure).
same_lines profile_macro '^5$|panicked|no record' 2 interp --profile tests/workers/profile_macro
same_lines profile_given 'given Show\[[^]]*\]' 2 compiler check --profile tests/workers/profile_given.scala
same_output shared_vals 4 interp tests/workers/shared_vals
same_output class_ir 8 interp tests/workers/class_ir

# A class another worker checked into its own chunk, whose check reaches a macro whose run
# constructs the class: its cell done, the check is that worker's, published with what reaches
# the class, and not made again here (without, as on master, the check again reaches the macro,
# the macro the construction and the construction the check, until the stack overflows at two
# workers in every run).
same_output class_recheck 3 compiler check tests/workers/class_recheck

# A Java source's chain of sixteen member types, eight units each reading one at its own depth (nine to sixteen):
# a member type's own member types are entered as it is completed, under the loader's lock, so the workers' units
# meet each type entered once, as one worker's do.
same_output java_member_types_deep_units 6 compiler check tests/workers/java_member_types_deep_units

# Two classes whose initialisers' macros construct each other, the macros of the run: their files suspend at
# typing (dotty's `Inliner.expandMacro`) and are typed again after the macros' file, as one worker types them.
# The macros construct the program's classes, so they cannot be an upstream module's: the workers' demand of
# each other's class through such runs, whose closing wait is refused and reported, is no longer met here.
same_output class_cycle 3 interp tests/workers/class_cycle

# The branch a folded condition takes is marked by expression in a bit set every worker sets
# and reads, a worker's own expressions included, and merged with them: the marks of a worker
# other than the first once landed past its range and vanished, and the interpreter then ran
# a chain's operands in another order.
same_output taken_marks 3 interp tests/workers/taken_marks

# A macro's run on one worker reads a top-level val of a file another worker's walk typed:
# the val's initialiser is read through that worker's chunk, and the file's initialiser runs
# every val the file defines, whichever worker typed which (without, "p.total has no value to
# read").
same_output file_vals 4 interp tests/workers/file_vals

# The std's and the libraries' classes are claimed and completed within one hold of the
# loader's lock, whose holder then never waits on a cell (without, a worker that claimed a
# class outside the lock waits for the lock while the holder waits for the class).
same_output lock_claims 4 run tests/workers/lock_claims

# A match type reduced through an alias that another worker is completing waits for it
# instead of reading the reduction as stuck, and keeps no stuck answer.
same_output alias_wait 4 run tests/workers/alias_wait

# Inferred signatures that read each other across files, some in a cycle: which member reports
# a cycle is the member the walk met first, which several workers do not keep to, so the build
# is typed again by one worker (the serial path) and reports what one worker reports.
same_output inferred_pairs 3 run tests/workers/inferred_pairs

# A signature inferred over a join's wildcard of variables (`:=`'s `B` of each pair, left open by
# its interpolation as dotty leaves a nonvariant one) is published with their instance: `zonk`
# reads through the wildcard's bounds. Before, the variables reached the other workers open, whose
# conversions bounded them in the table's dummy and set aside a bound they never pushed (a panic
# above one worker, the type `AttrPair[? >: B <: B, ..]` at one); scalac prints 2 six times.
same_output wild_join_signature 3 run tests/workers/wild_join_signature
if [ "$(cat "$work/wild_join_signature.one")" = "2,2,2,2,2,2" ]; then
  ok
else
  bad "wild_join_signature: one worker's output is not scalac's: $(head -2 "$work/wild_join_signature.one" | tr '\n' ' ' | cut -c1-200)"
fi

# A cast names its target, a type a worker may make after the fork: the merge lists the
# expressions' types with the other kinds' before it renumbers them (`parallel::Kind::Exprs`).
same_output cast_target 3 run tests/workers/cast_target

# A package's member another worker entered from the jars between this worker's look at the
# package and its turn at the loader: the loader has nothing to enter for it, and the entries
# are read again (without, "value Macros is not a member of sourcecode" at sixteen workers).
jars_of tests/workers/package_reread
if ! jars_require "package_reread"; then
  not_run "package_reread" "not in the coursier cache:$JARS_MISSING"
else
  same_output package_reread 4 run tests/workers/package_reread --classpath "$JARS_CP"
fi

# The type side of package_reread: a class of scala-library's jar that another worker entered
# between this worker's look at the package and its turn at the loader is read again from the
# entries (without, an interpolated pattern's binders are "not found" in 2 of 8 runs at
# sixteen workers, on master as well).
jars_of tests/workers/type_reread
if ! jars_require "type_reread"; then
  not_run "type_reread" "not in the coursier cache:$JARS_MISSING"
else
  same_output type_reread 4 check tests/workers/type_reread --std=scala-library --classpath "$JARS_CP"
fi

# one_jar <name> <scalac's output> <trials> [counts]: a JVM build of tests/workers/<name> at one worker, then <trials>
# builds at each count (two, four and eight by default): every build without a diagnostic and with the one-worker
# jar's bytes, and the jar printing what scalac's prints.
one_jar() {
  local name=$1 want=$2 trials=$3 counts=${4:-"2 4 8"} t i said
  jars_of tests/workers/$name jvm
  if ! jars_require "$name"; then
    not_run "$name" "not in the coursier cache:$JARS_MISSING"
    return
  fi
  said=$(timeout 120 "$TEQ" compiler build tests/workers/$name --target jvm --classpath "$JARS_CP" --threads 1 -o "$work/$name.one.jar" 2>&1)
  if [ $? -ne 0 ] || [ -n "$said" ]; then
    bad "$name: one worker does not build it clean: $(head -2 <<< "$said" | tr '\n' ' ' | cut -c1-200)"
    return
  fi
  for i in $(seq 1 "$trials"); do
    for t in $counts; do
      said=$(timeout 120 "$TEQ" compiler build tests/workers/$name --target jvm --classpath "$JARS_CP" --threads $t -o "$work/$name.$t.jar" 2>&1)
      if [ $? -ne 0 ] || [ -n "$said" ] || ! cmp -s "$work/$name.one.jar" "$work/$name.$t.jar"; then
        bad "$name: $t workers do not build one worker's jar at trial $i: $(head -2 <<< "$said" | tr '\n' ' ' | cut -c1-200)"
        return
      fi
    done
  done
  said=$(run_jvm 120 "$work/$name.one.jar" "$JARS_CP" 2>&1)
  if [ "$said" = "$want" ]; then
    ok
  else
    bad "$name: the jar does not print scalac's output: $(head -2 <<< "$said" | tr '\n' ' ' | cut -c1-200)"
  fi
}

# A macro suspends the file demanding a default. The default's inline call belongs to its getter's file,
# including when an override of an abstract method also has a callable body.
one_jar default_inline_products $'true\n1726763373\n3\n<7>\ntrue\n<true,3>' 5 '2 4 8 16'
one_jar default_inline_override $'true\n1' 5 '2 4 8 16'

# The member side: a member of the JDK's class that a std class stands for and leaves out
# (`Class.getResource`, `ArrayList.trimToSize`), which another worker read from the JDK between
# this worker's lookup and its question to the loader, is looked up again: eight units that meet it
# at about the same moment find it at every worker count, as scalac finds it.
one_jar member_reread 8 5
one_jar member_reread_list 44 5
# A library class whose parent is a JDK class the std does not declare (tests/support/jdkparent_lib.scala):
# the parent is read when the class is completed, as dotty's base classes complete every parent, and nothing
# of the class is made again where a member is asked of it.
# A member of the parent; a member the std's stand-in two levels up leaves out; units that ask a member beside
# units whose inferred type reads the class's base types; a class of the program below the library class.
one_jar member_reread_placeholder 52 5
one_jar member_reread_point 44.0 5
one_jar member_reread_below_standin 36 5
one_jar jdk_parent_two_kinds 18.0 5
one_jar jdk_parent_program_class "1 jdkparent.Spot java.awt.Point" 5

# A library's givens (tests/support/given_fold_lib.scala) summoned through scala-library's inline `summon`, a
# companion's and a nested object's among them, are the givens' own values at every count: the worker that expands
# the call holds no initialiser of a given another worker typed, and the getter is called as scalac's client calls it.
# On the JVM against scalac's line; on JavaScript over scala-library against one worker's output.
one_jar library_given_summon "11 3 true st k 1.5" 5
jars_of tests/workers/library_given_summon
if ! jars_require "library_given_summon_js"; then
  not_run "library_given_summon_js" "not in the coursier cache:$JARS_MISSING"
else
  same_output library_given_summon_js 3 run tests/workers/library_given_summon --std scala-library --classpath "$JARS_CP"
fi

# A library's block typed again under the loader's lock (an argument typed once more against
# another expected type) enters its locals afresh, and its statements read the last entry, as one
# worker's map gives it: reactivemongo's `productReader`, whose partial function reads the last
# typing's `defaultValueAnns` (without, the shared map kept the first typing's local, and "the local
# defaultValueAnns is not in scope" when another worker runs the macro, at two workers and on master).
jars_of tests/cases/bson_macros.scala
if ! jars_require "library_block_retyped"; then
  not_run "library_block_retyped" "not in the coursier cache:$JARS_MISSING"
else
  same_output library_block_retyped 2 interp tests/cases/bson_macros.scala --classpath "$JARS_CP"
fi

# Thirty derivations from zio-json's jar in one file, whose items the workers share: an object of a jar another
# worker is completing is waited for, not read with its members half entered (`complete_loaded_module`), and a
# library body another worker's hold published is entered by its function only once its templates are published
# (`lock_released`) (without, "JsonCodec[M20] cannot be derived: the companion of the type class has no derived
# method" in every run at sixteen workers once literal types stopped giving these builds to one worker, and now and
# then "no builtin for the template $quoted" in magnolia's `Macro.isObject`).
jars_of tests/workers/jar_module_wait/zio30.scala
if ! jars_require "jar_module_wait"; then
  not_run "jar_module_wait" "not in the coursier cache:$JARS_MISSING"
else
  same_output jar_module_wait 4 run tests/workers/jar_module_wait --classpath "$JARS_CP"
fi

# A macro's runs on several workers make scala-library's `Ordering.Int`, whose trait `CachedReverse` calls
# `super.reverse`: the trait's body is typed under the loader's lock by the first worker whose run needs it, and its
# super calls are registered for every worker, which binds them when its interpreter makes the object (without,
# "scala.math.Ordering$Int$ has no member reverse" on the other workers in 2 of 3 runs at sixteen, which the API
# met in izumi's `Tag`).
jars_of tests/workers/mixin_supers
if ! jars_require "mixin_supers"; then
  not_run "mixin_supers" "not in the coursier cache:$JARS_MISSING"
else
  same_output mixin_supers 4 check tests/workers/mixin_supers --std=scala-library --classpath "$JARS_CP"
fi

# The values of an enum extending `java.lang.Enum` are `Mirror.Singleton`s at every count, as dotty's `DesugarEnums`
# makes each value's class (`ExtendsSingletonMirror`, whatever the enum extends): scala-java-time's `ChronoUnit` from
# its jar and an enum of the program's (without, the parent hung on whether the enum's own parents were complete when
# the value's were made, which the order of the typing decides: none of the nineteen here at any count, some of
# `ChronoUnit`'s in the application's export, other ones at another count; scalac's classes have it, 16 and 3).
jars_of tests/workers/enum_singleton_mirror
if ! jars_require "enum_singleton_mirror"; then
  not_run "enum_singleton_mirror" "not in the coursier cache:$JARS_MISSING"
else
  mirrored=ok
  for t in 1 $COUNTS; do
    got=$(one enum_singleton_mirror "$t" run tests/workers/enum_singleton_mirror --classpath "$JARS_CP" 2>&1 | tr '\n' ' ')
    if [ "$got" != "16 3 " ]; then
      bad "enum_singleton_mirror: $t workers print $got, not scalac's 16 3"
      mirrored=
      break
    fi
  done
  [ -n "$mirrored" ] && ok
fi

# A local enum's name in the message of its `fromOrdinal` is kept by the enum's class (`Program::local_enum_names`), a
# class of a block: the merge numbers the class again, and the JVM's companion reads the name by the new number at
# every count (dotty's `enumClass.fullName`, under the file's object).
jars_of tests/workers/local_enum_lookup_message.scala jvm
if ! jars_require "local_enum_lookup_message"; then
  not_run "local_enum_lookup_message" "not in the coursier cache:$JARS_MISSING"
else
  named=ok
  for t in 1 $COUNTS; do
    got=$(one local_enum_lookup_message "$t" run tests/workers/local_enum_lookup_message.scala --classpath "$JARS_CP" --target jvm 2>&1 | tr '\n' ' ')
    if [ "$got" != 'enum local_enum_lookup_message$package$._$Tone has no case with ordinal: 0 ' ]; then
      bad "local_enum_lookup_message: $t workers print $got, not scalac's line"
      named=
      break
    fi
  done
  [ -n "$named" ] && ok
fi

# The same for a trait of the program in a file of its own, which the quoted files' reach does not type before the fork:
# a macro's runs on several workers make `C`, whose trait `T` calls `super.f`; the call is bound from the class
# records where `C`'s record has no binding (another worker's class), which is not changed for it, and the trait's
# super calls are registered for every worker (without, "C has no member f" in 7 of 10 runs at two workers and 10 of
# 10 at sixteen; scalac prints "2 3 4 5 6 7 8 9").
same_output mixin_program 4 run tests/workers/mixin_program

# Imported definitions whose signatures the bodies complete, each in a file of its own: the
# bodies register an import where one of them first meets its definition, the workers' order,
# and the imports the bodies registered are numbered by their module and name once every body
# is typed (without, the output's `$imp` bindings are numbered otherwise in 6 of 6 builds at
# two and at sixteen workers; the application's `react-dom` and `react-dom/client` swapped).
same_build js_imports 3 tests/workers/js_imports

# The type variables another worker solved are read through that worker's table after the
# merge, where the JVM backend erases the types the bodies recorded.
same_build jvm_vars 2 tests/workers/jvm_vars --target jvm

# A type variable another worker solved to a type naming one of its local classes: the merge
# makes the type again under the class's new id, and the variables' instances and bounds with
# it, which the JVM backend erases a recorded variable's type through (without, "no record
# 150994950" in the backend at two and sixteen workers: `local_classes` of the cases, and
# `local_case_classes`, `local_enums`, `inline_arg_summoned_resolution` in both JVM modes).
same_build jvm_local_types 2 tests/workers/jvm_local_types --target jvm

# A member's signature completed on a worker names the worker's type parameter (`T | UB`), and its
# publication makes the signature's types in the base: the merge makes them again under the
# parameter's new id and retires the originals (`TypeStore::retire_remade`), which the JVM backend's
# completion of the classes a union erases through scans the store for (without, "no record
# 134217728" in `complete_erased_jar_classes` at two and sixteen workers; boundederasure/a of
# tests/modules at two, three and four).
same_build jvm_union_tparams 2 tests/workers/jvm_union_tparams --target jvm

# The classes stored inline bodies make (an anonymous class, a lambda's class of a trait with one
# abstract method), copied at each expansion by substitution in whichever worker types the call,
# named by the site of the expansion and numbered in its order: the files are those one worker
# writes, on both targets, the definition checks of the bodies in each worker that calls them
# consuming no name.
same_build inline_classes 3 tests/workers/inline_classes
same_build inline_classes_jvm 2 tests/workers/inline_classes --target jvm

# The same classes named and outlined at every worker count (tests/workers/inline_names: one
# factory twice under one outer site, an expansion discarded then a live one at the same site):
# the files at each count of COUNTS are those of this binary at one, on both targets and split
# into modules. (Stage 2 compared them with the retype path's at one worker as well, which the
# program's methods no longer take: the baseline is this binary's own at one worker.)
same_as_one_worker() {
  local name=$1 out=$2
  shift 2
  rm -rf "$work/$name.1"
  timeout 120 "$TEQ" compiler build "$@" --threads 1 $out "$work/$name.1" > /dev/null 2>&1
  local t
  for t in $COUNTS; do
    rm -rf "$work/$name.$t"
    timeout 120 "$TEQ" compiler build "$@" --threads $t $out "$work/$name.$t" > /dev/null 2>&1
    if ! diff -rq "$work/$name.1" "$work/$name.$t" > "$work/$name.diff" 2>&1; then
      bad "$name: $t workers write other files than one: $(head -2 "$work/$name.diff" | tr '\n' ' ' | cut -c1-200)"
      return
    fi
  done
  ok
}
same_as_one_worker inline_names -o tests/workers/inline_names
same_as_one_worker inline_names_jvm -o tests/workers/inline_names --target jvm
same_as_one_worker inline_names_split --split tests/workers/inline_names
# An inline method of inferred result that calls one of another file, not checked yet: the callee's check is first
# needed inside its caller's, by several workers at once, each for its own record; the JavaScript of several
# workers is one worker's.
same_as_one_worker inline_result_ring -o tests/cases/inline_result_ring
# A forward reference in each of twelve files, told after the inlining phase from the places each worker's typing
# noted: the diagnostics of several workers are one worker's.
same_output forward_reference_files 2 compiler check tests/errors/forward_reference_files
# The same beside files whose typing by several workers gives way to one worker's (an inline method's callee of
# inferred result checked inside its caller's): the job typed again tells the forward reference once, and a value
# whose initialiser does not type leaves the type error alone.
same_output forward_reference_retried 4 compiler check tests/cases/inline_result_ring tests/errors/forward_reference_files/Part01.scala
same_output forward_reference_unfinished 4 compiler check tests/cases/inline_result_ring tests/errors/forward_reference_unfinished.scala
# A trait's super accessors stand in the order scalac's `SuperAccessors` makes them, the order of the trait's
# `super` calls in its source (an application's arguments before its function, an inline call's own
# arguments where the call stands, a default's getter where the application has it), at every worker count:
# the class files, the pickles and the JavaScript of several workers are one worker's.
same_as_one_worker super_accessor_order_jvm -o tests/workers/super_accessor_order --target jvm
same_as_one_worker super_accessor_order_products --products tests/workers/super_accessor_order --target jvm
same_as_one_worker super_accessor_order_split --split tests/workers/super_accessor_order
# A module's exports stand in the source order of their definitions (an object written after its enum where it
# is written), and "several entry points" names the entry points in the order they are written and stands at the
# first: the JavaScript and the error of several workers are one worker's.
same_as_one_worker exports_in_source_order -o tests/workers/exports_in_source_order
same_output entry_points_in_source_order 1 compiler build tests/workers/entry_points_in_source_order -o "$work/entry_points_in_source_order.js"
# A class's inherited conflicts stand in the order of the trait mixed in last and of that trait's declarations:
# the errors of several workers are one worker's, in that order.
same_output inherited_conflicts_order 3 compiler check tests/workers/inherited_conflicts_order

# A member's result type written `@uncheckedVariance`, its signature completed outside the
# loader's lock by whichever worker reaches it first while another checks its class's
# variances: the mark is published with the signature (without, "contravariant type A occurs
# in covariant position" in 5 of 6 runs at sixteen workers under the shaker).
same_output variance_marks 3 run tests/workers/variance_marks

# A match type reduced to a literal type in one file's body, and a transparent method's folded
# constant in another's: literal types are the program's in every body, as scalac's are, whatever
# the order the bodies are typed in (before, a switch turned them on for the bodies typed after the
# first such body, which gave the build to one worker,
# or with the switch after the fork left out, "value * is not a member of 3" in every run at two and
# sixteen workers).
same_output literal_types 3 run tests/workers/literal_types

# A member's override check reads whether the method it overrides is an alternative, which
# the merge of an ancestor's overloaded entry makes it whenever a lookup gets there: what the
# checks decide from those flags is decided again once every body is typed (without,
# `Counted`'s bridge `handle(Object)` is missing in 4 of 6 builds at sixteen workers).
same_build lineage_merges 3 tests/workers/lineage_merges --target jvm

# A match whose case is reachable through an anonymous class another file's body makes: the
# checks of the matches run once every body is typed, as scalac's do, so no worker's order
# decides the warning (without, one worker warns "unreachable case" when the checker's file
# comes first, and several workers read another worker's class unmerged).
same_output match_hierarchy 3 run tests/workers/match_hierarchy --werror

# A macro whose object counts its runs across files: each run reads what the runs before it
# in file order wrote, which several workers' heaps do not keep, so the watch over the state
# the runs share gives the build to one worker (without, "actual 1"-shaped counts restart on
# every worker). The macros of this file's fixtures that test the watch are transparent, which the
# typer expands on its workers; a plain one's runs are the inlining phase's, after the merge
# (dotty's `Inlining` after the typer), on one worker below the count of kept calls that pays for
# the phase's fork (`PHASE_FORK_CALLS`), which keeps the build on its workers (`macro_counter_plain`).
upstream macro_counter
same_output macro_counter 2 run tests/workers/macro_counter/use --classpath "$work/macro_counter_lib"
same_output macro_counter_plain 2 run tests/workers/macro_counter_plain
if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler build tests/workers/macro_counter_plain -o "$work/macro_counter_plain.js" --threads 16; then
  bad "macro_counter_plain: a plain macro's runs gave the build to one worker"
else
  ok
fi

# A definition of the program that a macro's run is the first to need: the implementation constructs
# a class, reads an object or an enum's value, or calls a method whose body makes a class, all of
# Kinds.scala, the program's smallest file, which holds no quoted code and which the walk takes last.
# The worker whose run needs it checks the class, types the body or completes the signature (an
# inferred result's body, a default's getter) on demand, and what that makes is every worker's before
# the check's, the body's or the signature's cell is done (`Worker::outside_settling`), so no other
# worker's run finds the definition checked and without a body ("has no constructor to run").
# The early files' call is an extension macro's as an argument of a transparent inline call, expanded
# while the workers type the bodies; `macro_run_class_dependent`'s macro has a result type that depends
# on a parameter and expands as typed. At two and eight workers each program's JavaScript, its JVM class
# files and its interpreter's output are one worker's, which prints scalac's output (without, a worker's
# run in the window failed and the build was refused); and with the phase forked the build stays on its
# workers (without, the error held for the phase gave it to one worker).
saved_counts=$COUNTS
COUNTS="2 8"
macro_run_class() {
  local name=$1 want=$2 t i
  shift 2
  same_build "$name" 1 "$@"
  same_build "${name}_jvm" 1 "$@" --target jvm
  same_output "${name}_interp" 1 interp "$@"
  if [ "$(cat "$work/${name}_interp.one")" = "$want" ]; then
    ok
  else
    bad "$name: one worker's output is not scalac's: $(head -2 "$work/${name}_interp.one" | tr '\n' ' ' | cut -c1-200)"
  fi
  for t in $COUNTS; do
    for i in 1 2; do
      if TEQ_PHASE_FORK=1 TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler check "$@" --threads $t; then
        bad "${name}_phase_fork: a definition a macro's run needed first gave the build to one worker at $t workers"
        return
      fi
    done
  done
  ok
}
macro_run_class macro_run_class_plain "$(printf '26\n29')" tests/workers/macro_run_class/use tests/workers/macro_run_class/plain
macro_run_class macro_run_class_object "$(printf '21\n24')" tests/workers/macro_run_class/use tests/workers/macro_run_class/object
macro_run_class macro_run_class_enum_value "$(printf '17\n20')" tests/workers/macro_run_class/use tests/workers/macro_run_class/enum_value
macro_run_class macro_run_class_nested "$(printf '17\n20')" tests/workers/macro_run_class/use tests/workers/macro_run_class/nested
macro_run_class macro_run_class_case_class "$(printf '19\n22')" tests/workers/macro_run_class/use tests/workers/macro_run_class/case_class
macro_run_class macro_run_class_def_anon "$(printf '17\n20')" tests/workers/macro_run_class/use tests/workers/macro_run_class/def_anon
macro_run_class macro_run_class_def_sam "$(printf '17\n20')" tests/workers/macro_run_class/use tests/workers/macro_run_class/def_sam
macro_run_class macro_run_class_val_inferred "$(printf '17\n20')" tests/workers/macro_run_class/use tests/workers/macro_run_class/val_inferred
macro_run_class macro_run_class_def_default "$(printf '17\n20')" tests/workers/macro_run_class/use tests/workers/macro_run_class/def_default
macro_run_class macro_run_class_sig_request "$(printf '17\n20')" tests/workers/macro_run_class/use tests/workers/macro_run_class/sig_request
macro_run_class macro_run_class_dependent 36 tests/workers/macro_run_class_dependent
# The same completion reached from another maker: a local class's body is the first to read the inferred
# result of `Deep.inner`, whose body makes an anonymous class, and goes on while the macro's runs on the
# other workers call the method.
macro_run_class macro_run_class_local "$(printf '27\n41')" tests/workers/macro_run_class_local
COUNTS=$saved_counts

# The inlining phase's second queue, forked whatever the count of kept calls (`TEQ_PHASE_FORK=1`):
# each unit of the walk (a member's or a class statement's calls) expanded whole by one worker, the
# records merged in the walk's order. The expansion cases print one worker's output at two and
# sixteen workers (a class statement's calls after the method before it, `inline_phase_walk_order`'s
# counters as scalac's); a plain macro's counter, whose runs the phase's workers watch as the body
# phase's are, gives the build to one worker and prints one worker's counts; every export case's
# products at two, eight and sixteen workers are one worker's byte for byte (below). Three trials: the
# phase's fork lays its overlays over the pages the body phase's merge gives back, which it waits for
# (without, a worker's first types read as zeroes now and then, `mirror_derives`' `Point` taking the
# `SumOf` case in about three runs in eight under the assertion-enabled build).
export TEQ_PHASE_FORK=1
for c in inline_phase_scopes inline_phase_bridge inline_phase_transparent_nested inline_phase_walk_order inline_phase_sibling_tree inline_phase_macro_reads_kept mirror_derives inline_outline; do
  if [ -d "tests/cases/$c" ]; then src="tests/cases/$c"; else src="tests/cases/$c.scala"; fi
  same_output "phase_fork_$c" 3 run "$src"
done
# A template's registration still queued when the body phase's workers are merged (an inline method whose check
# is the last thing the first worker types, the other workers idle) ends there: the forked phase publishes none
# of it. `inline_template_queued_before_a_typed_body` is the twin: its bodies, of declared result, are typed
# after that method and take the registration out in their own fork. The three with `codeOf` make strings while
# the calls are expanded, among which a key of the earlier fork would land (one, two) or find no place (three).
for c in inline_template_queued_last inline_template_queued_before_a_typed_body inline_template_queued_code_of_one inline_template_queued_code_of_two inline_template_queued_code_of_three; do
  TEQ_IDLE_WORKERS=1 same_output "phase_fork_$c" 1 run "tests/workers/$c.scala"
done
# The same beside a macro that refuses one of the two calls: the program's error is reported at every count.
TEQ_IDLE_WORKERS=1 same_output phase_fork_inline_template_queued_refused_expansion 1 compiler check tests/workers/inline_template_queued_refused_expansion
same_output phase_fork_macro_counter_plain 2 run tests/workers/macro_counter_plain
if TEQ_SERIAL_TRACE=1 timeout 120 "$TEQ" compiler build tests/workers/macro_counter_plain -o "$work/phase_fork_counter.js" --threads 16 2>&1 | grep -q 'typed again'; then
  ok
else
  bad "phase_fork_macro_counter_plain: a plain macro's counter in the forked phase did not give the build to one worker"
fi
# The rows of the inlining phase's rounds and order, at two, eight and sixteen workers against one.
saved_counts=$COUNTS
COUNTS="2 8 16"
# A macro of the program whose run reaches another file's object, whose `derives` holds a plain
# inline call (the application's API: a literal's macro validating through its model's companion):
# the file calling the macro, directly or through an inline method whose anonymous class calls it, is
# suspended (`Inliner.expandMacro`'s `macroDependencies`) and expanded
# in a round of the phase after the merge of the round before it, so no worker's run meets another
# worker's kept call (without, the build went to one worker at two, eight and sixteen). One worker
# prints scalac's output.
same_output phase_fork_macro_reach 3 run tests/workers/phase_fork_macro_reach
if [ "$(cat "$work/phase_fork_macro_reach.one")" = "$(printf 'Code(ABC)\nCode(XYZ)\nName(n)\nQQ:Z')" ]; then
  ok
else
  bad "phase_fork_macro_reach: one worker's output is not scalac's: $(head -3 "$work/phase_fork_macro_reach.one" | tr '\n' ' ' | cut -c1-200)"
fi
if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler build tests/workers/phase_fork_macro_reach -o "$work/phase_fork_macro_reach.js" --threads 8; then
  bad "phase_fork_macro_reach: a macro's run reaching another file's kept calls gave the build to one worker"
else
  ok
fi
# A library's macro in an inline method of an object of the program whose template holds a plain
# inline call (the application's API: typename's `TypeName` given in an inline method of a
# database object): the run makes no receiver its splice does not name, as dotty's interpreter
# loads the module of the splice's static call alone (`Splicer.checkValidMacroBody`), so it meets
# no other unit's kept call (without, the object was made for the run and the build went to one
# worker at two, eight and sixteen). One worker prints scalac's output.
jars_of tests/workers/phase_fork_receiver
if ! jars_require "phase_fork_receiver"; then
  not_run "phase_fork_receiver" "not in the coursier cache:$JARS_MISSING"
else
  same_output phase_fork_receiver 3 run tests/workers/phase_fork_receiver --classpath "$JARS_CP"
  if [ "$(cat "$work/phase_fork_receiver.one")" = "$(printf '2\n3\nP(1)')" ]; then
    ok
  else
    bad "phase_fork_receiver: one worker's output is not scalac's: $(head -3 "$work/phase_fork_receiver.one" | tr '\n' ' ' | cut -c1-200)"
  fi
  if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler build tests/workers/phase_fork_receiver --classpath "$JARS_CP" -o "$work/phase_fork_receiver.js" --threads 8; then
    bad "phase_fork_receiver: a library macro's run made an expansion's receiver and gave the build to one worker"
  else
    ok
  fi
fi
# A counter macro of an upstream module called by two files, the second holding an unused quote: the
# phase takes the units in the walk's order, as `Phase.runOn` does, a file's quoted code suspending
# nothing (before, the file with the quote went first, 2 and 1 at every count; scalac prints 1 and 2).
rm -rf "$work/order_quote_lib"
timeout 120 "$TEQ" compiler check --products "$work/order_quote_lib" --sourceroot tests/workers/phase_order_quote/lib tests/workers/phase_order_quote/lib/M.scala --threads 1 > /dev/null 2>&1
same_output phase_order_quote 3 run tests/workers/phase_order_quote/use --classpath "$work/order_quote_lib"
if [ "$(cat "$work/phase_order_quote.one")" = "$(printf '1\n2')" ]; then
  ok
else
  bad "phase_order_quote: one worker's output is not scalac's: $(head -2 "$work/phase_order_quote.one" | tr '\n' ' ' | cut -c1-200)"
fi
# A library's inline methods whose bodies make an anonymous class, expanded across the units of the forked phase:
# each worker checks the class of the body it stores (the record kept with the body, not pushed), and the walk of a
# library class's constructor code at the end of its check (`into_constr`) takes the record its own check pushed
# alone (before, the one below the worker's base, another worker's last record, which panicked at two, eight and
# sixteen workers: `no record .. of worker .. readable by worker ..`). One worker prints scalac's output.
rm -rf "$work/stored_class_lib"
timeout 120 "$TEQ" compiler check --products "$work/stored_class_lib" --sourceroot tests/workers/phase_fork_stored_class/lib tests/workers/phase_fork_stored_class/lib/StoredLib.scala --threads 1 > /dev/null 2>&1
same_output phase_fork_stored_class 3 run tests/workers/phase_fork_stored_class/use --classpath "$work/stored_class_lib"
if [ "$(cat "$work/phase_fork_stored_class.one")" = "1 2 3 10" ]; then
  ok
else
  bad "phase_fork_stored_class: one worker's output is not scalac's: $(head -2 "$work/phase_fork_stored_class.one" | tr '\n' ' ' | cut -c1-200)"
fi
# The same counter called by two files, the first holding an inline branch that would expand a macro of
# the run and is not taken: the phase suspends a file on the macro its expansion meets
# (`Inliner.expandMacro`'s `macroDependencies`), and the files keep the walk's order (before, the
# branch's reach suspended the first file, 2 and 1 at every count; scalac prints 1 and 2). With the
# branch taken before the file's counter, the file is suspended from that call on and its counter runs
# after the second file's (`Run.compileSuspendedUnits`; scalac prints 2 and 1). The fork forced.
for name in phase_dead_macro phase_suspended_file; do
  TEQ_PHASE_FORK=1 same_output $name 3 run tests/workers/$name --classpath "$work/order_quote_lib"
done
for want in "phase_dead_macro 1 2" "phase_suspended_file 2 1"; do
  read -r name lines <<< "$want"
  if [ "$(cat "$work/$name.one")" = "$(printf '%s\n' $lines)" ]; then
    ok
  else
    bad "$name: one worker's output is not scalac's: $(head -2 "$work/$name.one" | tr '\n' ' ' | cut -c1-200)"
  fi
done
# A unit suspended at typing inside a match (a transparent macro of the run in a case's body) and one
# suspended in a signature before a class with a default and its companion: the checks of the matches
# the suspended unit's typing deferred go with the typing, as `Phase.runOn` keeps a unit that suspended
# out of the phases after the typer, `PatternMatcher`'s `SpaceEngine.checkMatch` among them (before,
# the cases after the cut read as wildcards and the check warned of an unreachable case), and the
# getters the walk reaches after the cut stay for their readers, as `Namer`'s completer of a getter
# runs when a reader asks (before, the getter was published suspended and the reader's file suspended
# with it, its counter after the suspended file's: 1, 1 and 2). scalac prints 1, 2 and 1 for both,
# warning of nothing.
for name in phase_suspended_match phase_suspended_getter; do
  TEQ_PHASE_FORK=1 same_output $name 3 run tests/workers/$name --classpath "$work/order_quote_lib"
  if [ "$(cat "$work/$name.one")" = "$(printf '%s\n' 1 2 1)" ]; then
    ok
  else
    bad "$name: one worker's output is not scalac's: $(head -3 "$work/$name.one" | tr '\n' ' ' | cut -c1-200)"
  fi
done
# A macro of the program whose run executes a local trait, and a local class, whose member reaches a
# local given only through a plain call's expansion: the calling file is suspended, and the producer's
# traits lifted and captures completed before the second round runs the macro, as dotty's later run
# finds the producer through `LambdaLift` (before, `the local given_TC is not in scope` at every count;
# scalac prints 42 and 7). And the same macro as the body of a given that `summonInline` finds in an
# inline method's expansion, which no callee's body tells: met at expansion, its unit suspended on a
# worker of the forked phase and its file on one worker, the code emitted alike (before, `No given
# instance of type Box was found` at every count, the given's run failing; scalac prints 42 and 8).
# The table of value imports is the workers' own, and has one pusher, which takes the loader's lock
# (`Worker::push_import_value`). Imports through a local value's member typed in eight files at once (without the
# lock two workers wrote one entry of the table and each read the other's value: a name not found on a correct
# line, or a program that names another method's value and dies at run time); and an inline method whose body
# imports through a value, walked into sixty-four expansions by the forked inlining phase (a given of the value not
# found, or another expansion's value read). Four trials at each count: a build without the lock differs from one
# worker's in nine of ten at eight and at sixteen workers; at two, in three of eight of the first scenario's builds
# and, by the machine's load, in one of three to three of four of the second's.
same_output value_import_slots 4 run tests/workers/value_import_slots
TEQ_PHASE_FORK=1 same_output inline_value_import 4 run tests/workers/inline_value_import
# What a worker settles about a symbol of its own is kept where every worker reads the symbol: a method's name in
# the output is a state of its record, and a context bound's evidence is known by its parameter's derived name. A
# macro's run of a body that another worker typed, whose block declares a class with a val beside an inherited
# method of its name (above one worker the build stopped with `a named method has its name`); and an explicit
# argument for a context bound's evidence in eight files under `--source 3.5`, whose migration record a worker
# that had not completed the method's signature left out (48 records at one worker, fewer above it).
same_output macro_runs_named_val 4 run tests/workers/macro_runs_named_val
same_output evidence_argument 4 compiler check tests/workers/evidence_argument --source 3.5
# The members of a class declared in a block go to the other workers with their class: a method's function, what
# it overrides, a val's initialiser; a lazy val's initialiser is read from the record the class is registered
# with, where a worker's own scan finds it. A macro's run of a body that another worker typed, whose block class
# implements both alternatives of a generic trait's overloaded method (above one worker the program printed other
# numbers, with no error); one whose block class has a lazy val, a member object, overloads, a class declared in
# a method and an anonymous class, over a val and a var of the block (above one worker the macro's run stopped
# the build); and a macro that reads the trees of a block's lazy vals, a trait's over a val of the block among
# them, and then runs the method (above one worker the build was refused, `not found: seen`): every worker reads
# the tree one worker reads, the lazy val's body, and runs what one worker runs.
same_output macro_runs_generic_override 4 run tests/workers/macro_runs_generic_override
same_output macro_runs_block_members 4 run tests/workers/macro_runs_block_members
same_output macro_reflects_block_lazy 4 run tests/workers/macro_reflects_block_lazy --retain-trees
# What a class's check makes for a member that no definition of its own gives (the forwarder of an export, a
# secondary constructor) is run by every worker from the record the class is registered with, where the worker
# that checked the class finds it in its own table. A macro's run of a body that calls an export's forwarders
# through a class, an object and a trait, an overloaded method's among them (above one worker the program printed
# other numbers, with no error); and one that creates a class through its secondary constructors, one of them
# with a default argument (above one worker the build was refused, `value apply is not a member of Crate`).
same_output macro_runs_export_forwarders 4 run tests/workers/macro_runs_export_forwarders
same_output macro_runs_secondary_constructors 4 run tests/workers/macro_runs_secondary_constructors
# A macro's run that constructs classes of no body that mix in traits holding constants, and reads through a
# parent's type what a trait gives them, the traits in a file the check reaches after the macro's: a trait's
# field-less constant, and one a superclass's trait-taken concrete member wins over (the superclass chain's getter
# answers, as scalac's mixin forwarder does); a second run of the macro, later in the compilation, reads them again.
# Such a class is not built by the plain constructor path (the trait's body is its initialiser), so its first
# construction checks its bases before any read. Every worker count answers scalac's.
same_output macro_reads_mixed_constant 4 run tests/workers/macro_reads_mixed_constant
if cmp -s "$work/macro_reads_mixed_constant.one" tests/workers/macro_reads_mixed_constant.expected; then
  ok
else
  bad "macro_reads_mixed_constant: one worker's output is not scalac's: $(diff tests/workers/macro_reads_mixed_constant.expected "$work/macro_reads_mixed_constant.one" | grep '^[<>]' | head -2 | tr '\n' ' ' | cut -c1-200)"
fi
for name in phase_macro_local_trait phase_macro_summoned; do
  TEQ_PHASE_FORK=1 same_output $name 3 run tests/workers/$name
done
same_js=ok
for t in $COUNTS; do
  cmp -s "$work/phase_macro_summoned.1.js" "$work/phase_macro_summoned.$t.js" || same_js=$t
done
if [ "$same_js" = ok ]; then
  ok
else
  bad "phase_macro_summoned: $same_js workers emit other code than one"
fi
for want in "phase_macro_local_trait 42 7" "phase_macro_summoned 42 8"; do
  read -r name lines <<< "$want"
  if [ "$(cat "$work/$name.one")" = "$(printf '%s\n' $lines)" ]; then
    ok
  else
    bad "$name: one worker's output is not scalac's: $(head -2 "$work/$name.one" | tr '\n' ' ' | cut -c1-200)"
  fi
done
# A macro of the program without state met first in two files whose later members make anonymous classes:
# one worker defers each file's calls from that one on, as dotty suspends the file's unit, and a worker of
# the forked phase its unit's, the file's later units staying in the first round, which changes the order
# of no expansion but those of a macro with state (whose run gives the build to one worker, the counter
# rows above): the emitted code is one worker's byte for byte, and scalac's output.
same_output phase_suspended_products 3 run tests/workers/phase_suspended_products
if [ "$(cat "$work/phase_suspended_products.one")" = "$(printf '%s\n' 99 9 16 9 25 99 36)" ]; then
  ok
else
  bad "phase_suspended_products: one worker's output is not scalac's: $(head -2 "$work/phase_suspended_products.one" | tr '\n' ' ' | cut -c1-200)"
fi
same_js=ok
for t in $COUNTS; do
  cmp -s "$work/phase_suspended_products.1.js" "$work/phase_suspended_products.$t.js" || same_js=$t
done
if [ "$same_js" = ok ]; then
  ok
else
  bad "phase_suspended_products: $same_js workers emit other code than one"
fi
# The counter called first in a file that then takes a branch calling a macro of the run: the file's
# round is given up whole and the file goes through the phase again after the second file, its
# counter's expansion made again, as dotty's `Phase.runOn` resets a suspended unit and its later run
# compiles the whole unit (before, the expansions before the suspended call stood, 1 and 2 at every
# count; scalac prints 3 and 2). A file suspended for a macro of a second file, whose own macro a
# third file calls, that macro's run reading the first file's local trait: rounds repeated while
# files suspend, as `Driver.finish` repeats `Run.compileSuspendedUnits`, each producer's traits
# lifted before its consumer's round (before, `the local given_TC is not in scope` at every count;
# scalac prints 42, its trace a third run). And a file whose expansions before its suspended call
# make anonymous classes, given up and made again: one worker's code at every count.
same_output phase_retry_file 3 run tests/workers/phase_retry_file --classpath "$work/order_quote_lib"
same_output phase_third_round 3 run tests/workers/phase_third_round
same_output phase_retry_products 3 run tests/workers/phase_retry_products
# The suspended file typed again from its tree, as dotty's later run types the suspended unit: its
# transparent macro, run at typing time, runs again after the second file's counter (before, the
# file's typing kept, 1 and 2 at every count; scalac prints 3 and 2). And a transparent macro of the
# run met at typing time suspends its file there, which the round after the producer's lifting
# types again (`Inliner.expandMacro` in the typer; before, `the local given_TC is not in scope`;
# scalac prints 42 and 7). A file reading a `val` whose inferred type the macro gives suspends too, as
# dotty's `SuspendCompleter` suspends each reader of the definition (scalac prints 43 and 49).
same_output phase_retry_transparent 3 run tests/workers/phase_retry_transparent --classpath "$work/order_quote_lib"
same_output phase_transparent_producer 3 run tests/workers/phase_transparent_producer
same_output phase_transparent_reader 3 run tests/workers/phase_transparent_reader
# A later run's macros make the program's objects anew and keep the classpath's, as dotty's later run takes a
# macro class loader of its own (`Driver.finish`): a counter of the program run in the second run and again in
# the third counts from its start (before, the third run read the second's object; scalac prints 1 and 101).
same_output phase_run_objects 3 run tests/workers/phase_run_objects
# A chain of inferred signatures over a transparent macro of the run (`A.value` the macro, `B.value = A.value + 1`,
# `C.value = B.value + 1`): every completion on the way is suspended with it and each reader's file waits, as dotty's
# `SuspendException` leaves every completer (before, a completion that read the suspended one published its error
# value: undefined at every count, in the interpreter too; scalac prints 45). And a file whose typing suspended runs
# no macro after it, as dotty unwinds the unit's typer there (before, the upstream counter after the source macro ran
# in the typing given up and again in the later run: 3 and 2 at every count; scalac prints 2 and 1).
same_output phase_inferred_chain 3 run tests/workers/phase_inferred_chain
same_output phase_inferred_chain_interp 3 interp tests/workers/phase_inferred_chain
same_output phase_retry_tail 3 run tests/workers/phase_retry_tail --classpath "$work/order_quote_lib"
# Another file's inline method expanded where the unwinding unit's argument suspended is checked as its own definition
# (before, its record was typed as the unit's rest, an error value, and every later call read it: a type mismatch,
# found Unit; scalac prints 84 and 10).
same_output phase_unwinding_definition 3 run tests/workers/phase_unwinding_definition
# A class after the suspension in its unit's object, checked on the way, reads its parents' declared signatures: a
# completion begins while the unit unwinds, its reach into the unit's code suspending it (before, none began, and the
# class's member was named as a root of its own: "inherits send as (x: Int): Int and as (x: Int): Int"; scalac prints
# 2 and S.Cat).
same_output phase_unwinding_class 3 run tests/workers/phase_unwinding_class
# A macro's run that reaches a definition of a unit its round has not completed suspends its own unit for the next
# round, as dotty's interpreter suspends on a missing class of the current run (`suspendOnMissing`): `A`'s macro runs
# `H.value`, whose file waits on `N`'s macro and whose local trait reads a captured given (before, the run prepared
# `H` in place before its captures: "the local given_TC is not in scope" at every count; scalac prints 42).
same_output phase_dynamic_producer 3 run tests/workers/phase_dynamic_producer
# A retyped unit's walk takes its new trees' classes of blocks (before, the old index left a class's calls after the
# block's: 2,3,1 at every count; scalac prints 1,2,3).
same_output phase_retry_local_order 3 run tests/workers/phase_retry_local_order --classpath "$work/order_quote_lib"
# A forked round suspends a file only where its expansion meets a macro of the run, as one worker does: `A`'s untaken
# branch names `M`'s macro, its later error is reported beside `Z`'s, whose 260 plain calls fork the round (before,
# the static schedule held `A` back and `Z`'s error gated its round: Z_ERROR alone above one worker).
same_output phase_untaken_parallel_errors 3 compiler check tests/workers/phase_untaken_parallel_errors
# The third run's macros make the classpath's objects anew as well, as dotty's third run takes a macro class loader of
# its own (`Driver.finish`), the first two sharing the setup's: an upstream counter run before a source macro whose
# run reaches another waiting producer counts from its start in the third run (before, the classpath's objects stood
# through every run: 4,2,H at every count; scalac prints 1,2,H).
same_output phase_third_round_counter 3 run tests/workers/phase_third_round_counter --classpath "$work/order_quote_lib"
# A file's top-level vals, defs and givens, and an opaque type's companion, are walked after its classes and
# objects, as dotty's desugaring wraps them in the file's `<file>$package`, placed last (`Desugar.packageDef`;
# before, the source's order, 1,2,3,4,5,6,7 at every count; scalac prints 4,1,5,2,6,7,3).
same_output phase_top_level_order 3 run tests/workers/phase_top_level_order --classpath "$work/order_quote_lib"
# A `package object`'s members are the object's, in their order (no package object wraps them again): its vals
# and its nested object are walked as written (before, the vals after the object, as the file's top-level ones;
# 2,1,3 at every count; scalac prints 1,2,3).
upstream phase_package_object_order
same_output phase_package_object_order 3 run tests/workers/phase_package_object_order/use --classpath "$work/phase_package_object_order_lib"
# An argument bound before an object of another module's classes is loaded: the program's build reads the
# object's class from the upstream's pickle, which holds an extension, an export's forwarder and a constructor
# as methods and no parent's call: nothing in it says what the load runs, so the bound argument is written
# before the object at every count (before, JavaScript loaded the object first at every count; scalac prints
# the effect, then the load).
rm -rf "$work/bound_argument_lib"
timeout 120 "$TEQ" compiler check --products "$work/bound_argument_lib" --sourceroot tests/support tests/support/bound_argument_lib.scala --threads 1 > /dev/null 2>&1
same_output bound_argument_over_products 3 run tests/classpath/js/bound_argument_over_scalac.scala --classpath "$work/bound_argument_lib"
if cmp -s "$work/bound_argument_over_products.one" tests/classpath/js/bound_argument_over_scalac.expected; then
  ok
else
  bad "bound_argument_over_products: one worker's output is not scalac's: $(diff tests/classpath/js/bound_argument_over_scalac.expected "$work/bound_argument_over_products.one" | grep '^[<>]' | head -2 | tr '\n' ' ' | cut -c1-200)"
fi
# A file whose expansion meets a macro of the run through an implicit search gives up its whole round at every count:
# `A`'s later error goes with it, and `Z`'s error keeps the next round from running (before, the forked round gave up
# the one unit and reported A_LATE beside Z_ERROR; scalac reports Z_ERROR alone).
same_output phase_given_suspension_errors 3 compiler check tests/workers/phase_given_suspension_errors
if [ "$(grep -c 'error: A_LATE' "$work/phase_given_suspension_errors.one")" = 0 ] && grep -q 'error: Z_ERROR' "$work/phase_given_suspension_errors.one"; then
  ok
else
  bad "phase_given_suspension_errors: one worker's errors are not scalac's: $(grep 'error:' "$work/phase_given_suspension_errors.one" | tr '\n' ' ' | cut -c1-200)"
fi
# Its opposite order: what `A` reported before its suspension stands at every count, as dotty's reporter keeps it
# through the unit's reset (before, the give-up dropped `A_EARLY` at every count; scalac reports both errors).
same_output phase_error_before_suspension 3 compiler check tests/workers/phase_error_before_suspension
if grep -q 'error: A_EARLY' "$work/phase_error_before_suspension.one" && grep -q 'error: Z_ERROR' "$work/phase_error_before_suspension.one"; then
  ok
else
  bad "phase_error_before_suspension: one worker's errors are not scalac's: $(grep 'error:' "$work/phase_error_before_suspension.one" | tr '\n' ' ' | cut -c1-200)"
fi
# The typing's counterpart: `B` reports its error, then reads `A.inferred`, whose transparent macro of the run
# suspended `A`, and suspends with it; what `B` reported before stands, as dotty's `TyperPhase.typeCheck` catches the
# `SuspendException` without retracting it, and `Z`'s error and `B`'s keep the phase from running (before, the
# suspended file's every body diagnostic went, and `B`'s error with it, at 1, 8 and 16 workers; scalac reports
# both), checked whole and built split.
same_output phase_typing_prefix 3 compiler check tests/workers/phase_typing_prefix
if [ "$(grep -c 'B.scala:2:23: error' "$work/phase_typing_prefix.one")" = 1 ] && [ "$(grep -c 'Z.scala:2:24: error' "$work/phase_typing_prefix.one")" = 1 ] && [ "$(grep -c ': error' "$work/phase_typing_prefix.one")" = 2 ]; then
  ok
else
  bad "phase_typing_prefix: one worker's errors are not scalac's: $(grep 'error:' "$work/phase_typing_prefix.one" | tr '\n' ' ' | cut -c1-200)"
fi
same_output phase_typing_prefix_split 3 compiler build tests/workers/phase_typing_prefix --split "$work/phase_typing_prefix_split.out"
if cmp -s <(grep ': error' "$work/phase_typing_prefix.one") <(grep ': error' "$work/phase_typing_prefix_split.one"); then
  ok
else
  bad "phase_typing_prefix_split: the split build's errors are not the check's: $(grep 'error:' "$work/phase_typing_prefix_split.one" | tr '\n' ' ' | cut -c1-200)"
fi
# What stands of a unit suspended at typing is what dotty's traversal reached before the suspension, and what
# that demanded, wherever it lives (`keep_typing_reports`):
# - phase_typing_late_demand: `B.use` reads `Later.bad`, whose body holds an error, before `B.dependent` reads
#   `A.inferred`; the completion `B.use` demanded stands whichever worker typed it (before, it went at 4, 8 and 16
#   workers; scalac reports B:5 and Z:2);
# - phase_typing_top_before: a top-level val with an error stands before `object B`, but dotty's desugaring puts it
#   in the file's package object after `B` (`Desugar.packageDef`), and `B` suspends before it is typed (before, its
#   error stood; scalac reports Z:2 alone).
# Each at 1, 2, 4, 8 and 16 workers, three trials, and at 4 and 8 under the shaker's item, claim and computation
# points (seeds 1 to 4), the errors exactly scalac's.
typing_rows() {
  local name=$1 want=$2 got t i s
  for t in 1 2 4 8 16; do
    for i in 1 2 3; do
      got=$(timeout 120 "$TEQ" compiler check "tests/workers/$name" --threads $t 2>&1 | grep -o '[A-Z][A-Za-z]*\.scala:[0-9]*:[0-9]*: error' | sed 's/: error//' | tr '\n' ' ')
      if [ "$got" != "$want" ]; then
        bad "$name: $t workers report $got, scalac $want"
        return
      fi
    done
  done
  for s in 1 2 3 4; do
    for t in 4 8; do
      got=$(TEQ_SHAKE="$s:item,claimed,computed" timeout 120 "$TEQ" compiler check "tests/workers/$name" --threads $t 2>&1 | grep -o '[A-Z][A-Za-z]*\.scala:[0-9]*:[0-9]*: error' | sed 's/: error//' | tr '\n' ' ')
      if [ "$got" != "$want" ]; then
        bad "$name: $t workers under TEQ_SHAKE=$s report $got, scalac $want"
        return
      fi
    done
  done
  ok
}
typing_rows phase_typing_late_demand "B.scala:5:33 Z.scala:2:24 "
typing_rows phase_typing_top_before "Z.scala:2:24 "
# - phase_typing_demanded_after_cut: `B.z`, after `B`'s cut, is not walked by `B`'s unwinding typer, and `C`'s read
#   completes it, its error standing (before, the unwinding walk published it suspended, `C` suspended on it, and the
#   error went at one worker; scalac reports B:3 and Z:2).
typing_rows phase_typing_demanded_after_cut "B.scala:3:29 Z.scala:2:24 "
# The completions a definition demands through a default and through a type, at their shared
# boundary:
# - phase_typing_demand_default: `B.use` calls `Later.get()`, whose default holds an error, before `B.dependent`
#   reads `A.inferred`; the default is its getter's, completed by the call (`tryDefault`), its error standing
#   (before, the default was typed with `get`'s body, after `B`'s cut, and the error went; scalac reports B:5, Z:2);
# - phase_typing_demand_typeof: `type Use = Later.bad.type` completes `Later.bad`, whose body holds an error, as the
#   singleton path's typing reads its info (`typedSingletonTypeTree`, `checkStable`); scalac reports B:5 and Z:2;
# - phase_typing_alias_after_cut: `type Bad = Missing` after `B`'s cut is never reached by dotty's traversal, and
#   its completion owns what it reports (before, teq's eager phase reported it; scalac reports Z:2 alone).
typing_rows phase_typing_demand_default "B.scala:5:40 Z.scala:2:24 "
typing_rows phase_typing_demand_typeof "B.scala:5:33 Z.scala:2:24 "
typing_rows phase_typing_alias_after_cut "Z.scala:2:24 "
# An alias whose right side reads a val a macro of the run suspends, and a default that reads one, suspend their
# readers' units as a `SuspendCompleter` does, and the retry completes them again (scalac prints 8 for both).
same_output phase_typing_alias_suspends 3 interp tests/workers/phase_typing_alias_suspends
same_output phase_typing_getter_suspends 3 interp tests/workers/phase_typing_getter_suspends
# What an expansion reports after it meets a macro of the run goes with the file's round: `T`'s `inline if`
# cannot reduce once the transparent macro in its condition suspends the file, and dotty's `SuspendException`
# leaves the unit before that (before, the kept error ended the rounds at every count; scalac prints `shown`).
same_output phase_suspension_suffix 3 run tests/workers/phase_suspension_suffix
if [ "$(grep -c 'error: [AZ]_ERROR' "$work/phase_untaken_parallel_errors.one")" = 2 ]; then
  ok
else
  bad "phase_untaken_parallel_errors: one worker does not report both errors: $(grep 'error:' "$work/phase_untaken_parallel_errors.one" | tr '\n' ' ' | cut -c1-200)"
fi
for want in "phase_retry_file 3 2" "phase_third_round 42" "phase_retry_products 9 16 99 25 36 49" "phase_retry_transparent 3 2" "phase_transparent_producer 42 7" "phase_transparent_reader 43 49" "phase_run_objects 1 101" "phase_inferred_chain 45" "phase_inferred_chain_interp 45" "phase_retry_tail 2 1" "phase_unwinding_definition 84 10" "phase_unwinding_class 2 S.Cat" "phase_dynamic_producer 42" "phase_retry_local_order 1,2,3" "phase_third_round_counter 1 2 H" "phase_top_level_order 4,1,5,2,6,7,3" "phase_suspension_suffix shown" "phase_package_object_order 1,2,3" "phase_typing_alias_suspends 8" "phase_typing_getter_suspends 8"; do
  read -r name lines <<< "$want"
  if [ "$(cat "$work/$name.one")" = "$(printf '%s\n' $lines)" ]; then
    ok
  else
    bad "$name: one worker's output is not scalac's: $(head -2 "$work/$name.one" | tr '\n' ' ' | cut -c1-200)"
  fi
done
same_js=ok
for t in $COUNTS; do
  cmp -s "$work/phase_retry_products.1.js" "$work/phase_retry_products.$t.js" || same_js=$t
done
if [ "$same_js" = ok ]; then
  ok
else
  bad "phase_retry_products: $same_js workers emit other code than one"
fi
# A local trait whose member reaches a local given only through a plain call's expansion, lifted after the
# phase with the classes mixing it in (`lift_deferred_traits`; before, `given_TC is not defined` at every
# count; scalac prints 42 and 112).
same_output phase_fork_lifted_trait_captures 3 run tests/cases/inline_phase_lifted_trait_captures.scala
if [ "$(cat "$work/phase_fork_lifted_trait_captures.one")" = "$(cat tests/cases/inline_phase_lifted_trait_captures.expected)" ]; then
  ok
else
  bad "phase_fork_lifted_trait_captures: one worker's output is not scalac's: $(head -2 "$work/phase_fork_lifted_trait_captures.one" | tr '\n' ' ' | cut -c1-200)"
fi
# A macro inspecting a member's retained tree (`--retain-trees`) whose plain call an earlier segment of
# the phase expanded, 320 times over eight files: every worker of the fork reads the journal's typed
# record as the main worker does (before, the workers forked after that segment reflected the
# expansion, 137, 46 and 17 at two, eight and sixteen; scalac with -Yretain-trees prints 320).
same_output phase_fork_retained_journal 3 run tests/workers/phase_fork_retained_journal --retain-trees
if [ "$(cat "$work/phase_fork_retained_journal.one")" = "320" ]; then
  ok
else
  bad "phase_fork_retained_journal: one worker's output is not scalac's: $(head -2 "$work/phase_fork_retained_journal.one" | tr '\n' ' ' | cut -c1-200)"
fi
# A file's round given up after a run inside it made the first demand of a body that is no part of the file (an
# array's `take` of the standard library, whose body holds inline calls, called by the program's macro or by a
# library's): the body stays as its own compilation left it whichever worker's unit demands it first, and the
# output and the JavaScript are one worker's, the output scalac's (before, the round given up put the body's
# nodes back and the next run of it was refused, `scala.buffered has no body to run`: at one worker in the
# first two programs, the second's build passing and its JavaScript failing under node, and in about one build
# in three of the third, whose other file runs the library's macro first in the walk's order alone). Six
# trials: the schedule decides which unit demands the body first.
for c in cases/macro_suspended_after_std_demand classpath/js/macro_suspended_library_demand_reaches_output classpath/js/macro_suspended_other_file_first; do
  name=phase_fork_$(basename $c)
  jars_of tests/$c
  if ! jars_require "$name"; then
    not_run "$name" "not in the coursier cache:$JARS_MISSING"
    continue
  fi
  same_output $name 6 run tests/$c ${JARS_CP:+--classpath "$JARS_CP"}
  if cmp -s "$work/$name.one" tests/$c.expected; then
    ok
  else
    bad "$name: one worker's output is not scalac's: $(head -2 "$work/$name.one" | tr '\n' ' ' | cut -c1-200)"
  fi
  same_build ${name}_files 6 tests/$c ${JARS_CP:+--classpath "$JARS_CP"}
done
COUNTS=$saved_counts
# The application corpus's frontend and API (bench/app), whose plain macros run in the phase's workers and
# demand std bodies and classes, which a worker types under the loader's lock: the unboxings its unit's
# expansions wait for are the unit's, not the hold's (without, the lock holder published its expansion's
# records with its own overlay's types, and another worker's `cats.Eq[Boolean]` was not found in about one
# run in five at 2, 8 and 16 workers; the assertion-enabled build's view check names the read).
app_cp=""
for name in scala-library cats-kernel cats-core sourcecode; do
  path=$(jar_of "$name")
  [ -e "$path" ] || app_cp=missing
  [ "$app_cp" = missing ] || app_cp="$app_cp:$path"
done
app_cp=${app_cp#:}
if [ "$app_cp" = missing ]; then
  not_run "phase_fork_app_frontend" "the application corpus's jars are not in the coursier cache"
  not_run "phase_fork_app_api" "the application corpus's jars are not in the coursier cache"
elif timeout 120 python3 bench/app/gen.py "$work/app" > /dev/null; then
  same_output phase_fork_app_frontend 3 compiler check "$work/app/shared" "$work/app/frontend" --classpath "$app_cp" --cacheable-state meridian.web.css.Catalog
  same_output phase_fork_app_api 2 compiler check "$work/app/shared" "$work/app/api" --classpath "$app_cp"
  # Positive controls: one worker's check is clean, so that the rows compare the application's inlining.
  for name in phase_fork_app_frontend phase_fork_app_api; do
    if grep -q " error\|^teq: \|panicked" "$work/$name.one"; then
      bad "$name: one worker's check is not clean: $(head -2 "$work/$name.one" | tr '\n' ' ' | cut -c1-200)"
    else
      ok
    fi
  done
else
  bad "phase_fork_app_frontend: the application corpus was not generated"
fi
unset TEQ_PHASE_FORK

# The build the serial path types again says so in `--time`: the parallel attempt's time and
# why it gave way.
if timeout 120 "$TEQ" compiler check tests/workers/macro_counter/use --classpath "$work/macro_counter_lib" --threads 2 --time 2>&1 | grep -q 'parallel attempt .*gave way to one worker: the macro next changed'; then
  ok
else
  bad "serial_report: --time does not say why the build went to one worker"
fi

# The same counter under `--macro-state per-worker`: each worker's
# runs count on their own heap, the build stays on its workers and `--time` counts the changes it let
# through, and at sixteen workers the counts restart on the workers, the departure from scalac's order
# the flag opts into (one worker's run, which forks nothing, prints scalac's counts).
per_worker() {
  local i out departed=0
  one per_worker 1 run tests/workers/macro_counter/use --classpath "$work/macro_counter_lib" > "$work/per_worker.one" 2>&1
  cmp -s "$work/macro_counter.one" "$work/per_worker.one" || { bad "per_worker: one worker under the flag differs from one worker without it"; return; }
  for i in 1 2 3; do
    out=$(TEQ_SERIAL_TRACE=1 one per_worker 16 run tests/workers/macro_counter/use --classpath "$work/macro_counter_lib" --macro-state per-worker 2>&1)
    case "$out" in *"typed again"*) bad "per_worker: the flag's build gave way to one worker"; return ;; esac
    [ "$out" != "$(cat "$work/per_worker.one")" ] && departed=1
  done
  [ $departed = 1 ] || { bad "per_worker: sixteen workers under the flag printed one worker's counts in three runs"; return; }
  if timeout 120 "$TEQ" compiler check tests/workers/macro_counter/use --classpath "$work/macro_counter_lib" --threads 2 --macro-state per-worker --time 2>&1 | grep -q 'shared state changes let through .*--macro-state per-worker'; then ok; else bad "per_worker: --time does not count the changes the flag let through"; fi
}
per_worker

# What an initialiser's end stamps (`interp::watch`), each a way a value a run makes comes to
# be another run's without the watch's stamp, and each a counter over sixteen expansions that
# one worker takes from 1 to 16 (without, the counts restart on each worker's heap in every
# run at two and sixteen workers): a lazy val's initialiser assigning its object's other field
# an array it makes (`lazy_publish`); a cacheable object's closure keeping a run's array in a
# local of its scope (`cache_frame`); a run's array put into a cacheable slot, then another
# object's initialiser run inside the run, whose end took the run's new contents as its own
# (`nested_dirty`); and a counter a macro's run before the fork changes, in the first worker's
# heap alone (`prefix_touch`: sixteen 1s at one worker, 0s on the other workers).
same_output lazy_publish 2 run tests/workers/lazy_publish
same_output cache_frame 2 run tests/workers/cache_frame --cacheable-state Cache
same_output nested_dirty 2 run tests/workers/nested_dirty --cacheable-state Cache --cacheable-state Other
upstream prefix_touch
same_output prefix_touch 2 run $(fixture prefix_touch)

# A local class's nested classes and type members as a macro of an upstream module lists them: the
# class is a worker's own, and its record's order of them takes the merged ids with its two maps
# (without, the lists named a worker's ids above one worker: `no record .. in an arena of ..`).
# scalac prints the six lines.
upstream reflected_local_class
same_output reflected_local_class 2 run $(fixture reflected_local_class)
if [ "$(cat "$work/reflected_local_class.one")" = "$(printf '%s\n' "Till declaredTypes: Coin, Drawer, Bill" "Till typeMembers: Bill, Coin, Drawer" "Till declarations (classes): Drawer" "Safe declaredTypes: Door, Key" "Safe typeMembers: Door, Key" "Safe declarations (classes): Door")" ]; then
  ok
else
  bad "reflected_local_class_lines: one worker prints: $(head -3 "$work/reflected_local_class.one" | tr '\n' ' ' | cut -c1-160)"
fi

# The type members of a trait whose parent trait extends a class, of a class over it and of a class
# that mixes it in after another trait, the classes read from an upstream module's products: the
# class the traits hand on stands first among the declared parents (dotty's
# `Namer.ensureFirstIsClass`), there as from source. scalac prints the three lines.
upstream reflected_parents_from_products
same_output reflected_parents_from_products 2 run $(fixture reflected_parents_from_products)
if [ "$(cat "$work/reflected_parents_from_products.one")" = "$(printf '%s\n' "Spray typeMembers: Bud, Knot, Pith, Twig" "Hedge typeMembers: Thorn, Knot, Pith, Bud, Twig" "Thicket typeMembers: Knot, Pith, Mid, Twig")" ]; then
  ok
else
  bad "reflected_parents_from_products_lines: one worker prints: $(head -3 "$work/reflected_parents_from_products.one" | tr '\n' ' ' | cut -c1-160)"
fi

# An initialiser (a module's, a file's, an enum value's, a lazy val's or a lazy local's) may make values and change
# them, and publishes its value in its slot; a change of a container made before it began is state other runs share,
# which gives the build to one worker: two lazy vals counting in their
# object's variable (`lazy_counter`) or in an array it made (`lazy_array`), each expansion on a worker or the first in
# a file with quoted code, typed before the fork (`_prefix`), and two lazy locals counting in their enclosing frame,
# which the object's closures keep (`init_frame`); the macros and the object upstream (`upstream`). scalac prints "1, 2" and "11, 22" (without, a lazy initialiser
# resumed its object's epoch, whose changes the watch did not report: "1, 1" and "11, 11" at two and sixteen workers
# in every run).
for s in "lazy_counter lazy val" "lazy_counter_prefix lazy val" "lazy_array lazy val" "lazy_array_prefix lazy val" "init_frame lazy local"; do
  set -- $s
  name=$1
  shift
  upstream $name
  same_output $name 2 run tests/workers/$name/use --classpath "$work/${name}_lib"
  if timeout 120 "$TEQ" compiler check tests/workers/$name/use --classpath "$work/${name}_lib" --threads 16 --time 2>&1 | grep -q "gave way to one worker: .*in the initialiser of the $* [^ ]*, made before the initialiser began"; then
    ok
  else
    bad "$name: the change of a container made before the initialiser of the $* did not give the build to one worker"
  fi
done

# What the initialisers may change and stay on the workers: a macro's lazy locals counting in a local and an array
# of the run's own frame, made before them and stamped by no initialiser's end (`init_run_own`), and initialisers
# changing what they make (`init_fresh`).
for name in init_run_own init_fresh; do
  same_output $name 2 run tests/workers/$name
  if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler build tests/workers/$name -o "$work/$name.js" --threads 16; then
    bad "$name: an initialiser's change of what the run or the initialiser made gave the build to one worker"
  else
    ok
  fi
done

# The info messages of the macros' runs are held with their expansions' places until the build is accepted and
# printed once in the order of the places: two a run, in every file, at
# repeated sites and at sites nested in another inline method's (`info_messages`), and before the diagnostics of a
# run's error (`info_error`), both on the workers; and a run's message followed by a change of state other runs share,
# which gives the build to one worker, whose messages alone are printed (`info_giveway`) (without, every message gave
# the build to one worker).
upstream info_giveway
for s in "info_messages 48 0" "info_error 5 0" "info_giveway 4 1"; do
  set -- $s
  same_output $1 2 run $(fixture $1)
  out=$(TEQ_SERIAL_TRACE=1 timeout 120 "$TEQ" compiler build $(fixture $1) -o "$work/$1.js" --threads 16 2>&1)
  if [ "$(echo "$out" | grep -c '^info: ')" = $2 ] && [ "$(echo "$out" | grep -c 'typed again')" = $3 ]; then
    ok
  else
    bad "$1: $(echo "$out" | grep -c '^info: ') messages and $(echo "$out" | grep -c 'typed again') builds typed again, where $2 and $3 were expected"
  fi
done

# A local bound in a frame that an object's initialiser inside the run stamped, through a
# closure over the frame the object keeps: the array the local takes is the run's, which the
# runs after change (without, the counts restart on the other worker at two and sixteen).
same_output bind_frame 2 run tests/workers/bind_frame --cacheable-state Cache --cacheable-state Other

# What the reference removes of a block (a pure statement; the pure result of an ascribed block) is marked where
# a worker types the block and is one mark of the merged program: statements that name another file's objects
# (removed where the class runs no initialiser, evaluated where a superclass's body does), a value a function
# literal's Unit result discards and an inline block's statement at its expansion print the same at every count.
same_output object_statements 3 run tests/workers/object_statements

# A macro's code over the frames the interpreter opens, run by every expansion so that its execution units are
# promoted and read their locals at the addresses of their layouts (src/interp/code.rs) on each worker: blocks,
# lambdas, local defs, binding cases, defaults, a catch case, a lazy local, a local class and a case lambda over a
# tuple, which change nothing other runs share and keep the build on the workers.
same_output frame_layouts 2 run tests/workers/frame_layouts
if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler build tests/workers/frame_layouts -o "$work/frame_layouts.js" --threads 16; then
  bad "frame_layouts: the macro's runs gave the build to one worker"
else
  ok
fi

# Identity hashes are their values' contents, the same on every
# worker's heap, and give no build away: the hash of an array an object holds (`hash_array`), one an
# object's initialiser keeps after the runs before it hashed on the heap (`init_hash`), every kind of
# value the interpreter keeps one for (`hash_values`), and an object whose lazy val one run reads
# between the prefix's hash of it and the workers' (`hash_lazy`) (without, the first two gave the build
# to one worker, and a lazy slot hashed once read gave the workers' runs a hash of their own).
for name in hash_array init_hash hash_values hash_lazy; do
  same_output $name 2 run tests/workers/$name
  if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler build tests/workers/$name -o "$work/$name.js" --threads 16; then
    bad "$name: an identity hash gave the build to one worker"
  else
    ok
  fi
done

# A known cache's pooled buffers (izumi's `BufferPool`): what a run releases into the pool is the
# pool's, and the next run that takes a buffer and writes it stays on its worker; with the known
# caches off as well, its plain macro's runs being the inlining phase's on one worker after the merge.
jars_of tests/workers/pool_buffers jvm
if ! jars_require pool_buffers; then
  not_run pool_buffers "not in the coursier cache:$JARS_MISSING"
else
  same_output pool_buffers 2 run tests/workers/pool_buffers --classpath "$JARS_CP" --std scala-library --target jvm
  for t in 2 4; do
    if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler check tests/workers/pool_buffers --classpath "$JARS_CP" --std scala-library --target jvm --threads $t; then
      bad "pool_buffers: a run's write of a pooled buffer gave the build to one worker at $t workers"
    else
      ok
    fi
  done
  if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler check tests/workers/pool_buffers --classpath "$JARS_CP" --std scala-library --target jvm --threads 4 --no-known-caches; then
    bad "pool_buffers: with the known caches off, the inlining phase's runs gave the build to one worker"
  else
    ok
  fi
fi

# A session's full build whose parallel attempt gives way is typed again by one worker before it
# is answered (earlier a session typed with one worker whatever its count; earlier still, a
# session at two and sixteen workers kept the attempt: "ok":true and no diagnostics over a file
# with a type error).
session=$(python3 - "$TEQ" "$work/macro_counter_lib" <<'PY'
import subprocess, sys
path = "tests/workers/macro_counter/use/f7.scala"
text = open(path, "rb").read() + b'  val broken: Int = "wrong"\n'
commands = b"text " + path.encode() + b" " + str(len(text)).encode() + b"\n" + text + b"\nbuild\n\nquit\n"
for n in ("1", "16"):
    p = subprocess.run([sys.argv[1], "compiler", "watch", "--check", "tests/workers/macro_counter/use", "--classpath", sys.argv[2], "--threads", n], input=commands, capture_output=True, timeout=60)
    out = p.stdout.decode()
    print(n, '"ok":false' in out and "Found: " in out)
PY
)
if [ "$session" = "$(printf '1 True\n16 True')" ]; then
  ok
else
  bad "watch_session: $(echo $session)"
fi

# A macro memoising into a map of an object declared as cacheable state: its changes are a
# cache's, no state another run reads differently, and the build stays on its workers.
same_output macro_cache 2 run tests/workers/macro_cache --cacheable-state p.Squares
if TEQ_SERIAL_TRACE=1 saw 'typed again' timeout 120 "$TEQ" compiler build tests/workers/macro_cache -o "$work/macro_cache.js" --cacheable-state p.Squares --threads 16; then
  bad "macro_cache: a cacheable state's changes gave the build to one worker"
else
  ok
fi

# A val beside an inherited Java method without parameters (`get()` of `Supplier`, the application's
# `accessKeyId()` of `AwsCredentials`), which `mark_accessors` names apart (`name_beside_method`): the name is
# computed outside the loader's lock and the member's map entry and flag are published together under it
# (`shared_write`), the member being a record of the shared region (without, as the measurement of the parallel
# typer's causes met it, the forked worker's check asserts "a shared record changed outside the loader's lock" at
# two and sixteen workers in every run, where one worker and scalac print "ab").
same_output beside_java_method 2 run tests/workers/beside_java_method

# A session's full build whose parallel attempt gives way is typed again at once by one worker, as the
# session's next full build would be, and answered once: a check session
# with the navigation index, its count forced so that every attempt gives way, answers its first build,
# two retypes of a file, a build that takes the full path again and the queries after each
# (tests/support/session.py) as the same session at one worker does, byte for byte, and logs each full
# build `retried <n>`; the assertion-enabled build asserts at every retry that the attempt left no
# lock, no staged completion, no overlay and no worker's thread number behind. The counters of the
# bodies (`macro_counter`), the counter a run before the fork changes (`prefix_touch`), and the
# records of an earlier expansion kept, which the build reports (`macro_records_stale`,
# `macro_records_stale_shown` of tests/errors).
session_recovers() {
  local name=$1 file=$2 text=$3 t
  shift 3
  timeout 120 python3 tests/support/session.py "$TEQ" "$file" "$text" -- "$@" --threads 1 > "$work/$name.session.one" 2>&1
  for t in $COUNTS; do
    : > "$work/$name.session.log"
    TEQ_SESSION_WORKERS_LOG=$work/$name.session.log timeout 120 python3 tests/support/session.py "$TEQ" "$file" "$text" -- "$@" --threads $t > "$work/$name.session.$t" 2>&1
    if ! cmp -s "$work/$name.session.one" "$work/$name.session.$t"; then
      bad "session $name: $t workers answer otherwise than one: $(diff "$work/$name.session.one" "$work/$name.session.$t" | head -3 | tr '\n' ' ' | cut -c1-240)"
      return
    fi
    if [ "$(cut -d' ' -f3- "$work/$name.session.log" | tr '\n' ';')" != "0 retried $t;1 retried $t;end 2;" ]; then
      bad "session $name: at $t workers the full builds were not both retried: $(tr '\n' ';' < "$work/$name.session.log")"
      return
    fi
  done
  ok
}
session_recovers macro_counter tests/workers/macro_counter/use/f3.scala next $(fixture macro_counter)
session_recovers prefix_touch tests/workers/prefix_touch/use/u3.scala mh $(fixture prefix_touch)
# The records of an earlier expansion kept (`macro_records_stale`, `macro_records_stale_shown` of
# tests/errors), plain macros whose runs are the inlining phase's on one worker after the merge: every
# full build stays on its workers and answers as one worker's session does.
session_stays() {
  local name=$1 file=$2 text=$3 t
  shift 3
  timeout 120 python3 tests/support/session.py "$TEQ" "$file" "$text" -- "$@" --threads 1 > "$work/$name.session.one" 2>&1
  for t in $COUNTS; do
    : > "$work/$name.session.log"
    TEQ_SESSION_WORKERS_LOG=$work/$name.session.log timeout 120 python3 tests/support/session.py "$TEQ" "$file" "$text" -- "$@" --threads $t > "$work/$name.session.$t" 2>&1
    if ! cmp -s "$work/$name.session.one" "$work/$name.session.$t"; then
      bad "session $name: $t workers answer otherwise than one: $(diff "$work/$name.session.one" "$work/$name.session.$t" | head -3 | tr '\n' ' ' | cut -c1-240)"
      return
    fi
    if [ "$(cut -d' ' -f3- "$work/$name.session.log" | tr '\n' ';')" != "0 joined $t;1 joined $t;end 2;" ]; then
      bad "session $name: at $t workers the full builds did not stay on their workers: $(tr '\n' ';' < "$work/$name.session.log")"
      return
    fi
  done
  ok
}
session_stays macro_records_stale tests/errors/macro_records_stale/use.scala site tests/errors/macro_records_stale
session_stays macro_records_stale_shown tests/errors/macro_records_stale_shown/use.scala shown tests/errors/macro_records_stale_shown

# A session that gave way at the rule's count types its later full builds with one worker for its lifetime
# and says so once (docs/TARGETS.md, "The typer's workers"): a program above the threshold (eight files of
# comments beside it), at the automatic count, its first build retried with the note, its next two full
# builds (for the session's memory) one worker's without a second note, every answer one worker's session's.
# The note ends as given: a module's state (`macro_counter`, its macro upstream) names the module to declare
# before a restart, a cycle of inferred signatures (`inferred_pairs`) declares nothing.
session_remembers() {
  local src=$work/remember t note from=tests/workers/$1 cp=()
  rm -rf "$src"
  if [ -d "$from/use" ]; then
    from=$from/use
    cp=(--classpath "$work/$1_lib")
  fi
  cp -r "$from" "$src"
  for t in 0 1 2 3 4 5 6 7; do
    { printf '//'; head -c 70000 /dev/zero | tr '\0' x; printf '\nobject Padding%s\n' $t; } > "$src/pad$t.scala"
  done
  for t in one auto; do
    : > "$work/remember.$t.log"
    printf 'build\nbuild\nquit\n' | env -u TEQ_THREADS -u TEQ_SESSION_WORKERS -u TEQ_SESSION_THREADS TEQ_COMPACT_EVERY=1 TEQ_SESSION_WORKERS_LOG=$work/remember.$t.log \
      timeout 120 "$TEQ" compiler watch --check "$src" "${cp[@]}" $([ $t = one ] && echo --threads 1) 2> "$work/remember.$t.err" | sed -E 's/"ms":\{[^}]*\}//' > "$work/remember.$t"
  done
  local how
  how=$(cut -d' ' -f4- "$work/remember.auto.log" | tr '\n' ';')
  if ! cmp -s "$work/remember.one" "$work/remember.auto"; then
    bad "session remembers: $1: the session at the automatic count answers otherwise than at one worker: $(diff "$work/remember.one" "$work/remember.auto" | head -3 | cut -c1-200 | tr '\n' ' ')"
  elif ! echo "$how" | grep -qE '^retried [0-9]+;one;one;3;$'; then
    bad "session remembers: $1: the full builds were typed $how, not retried once and then by one worker"
  elif [ "$(grep -c 'later full builds of this session type with one worker' "$work/remember.auto.err")" != 1 ] || [ "$(wc -l < "$work/remember.auto.err" | tr -d ' ')" != 1 ]; then
    bad "session remembers: $1: the session's stderr is not the one note: $(head -c 300 "$work/remember.auto.err")"
  elif note=$(cat "$work/remember.auto.err") && [ "${note##*from the start}" != "$2" ]; then
    bad "session remembers: $1: the note ends otherwise: ${note##*from the start}"
  elif [ "$1" = inferred_pairs ] && grep -q declare "$work/remember.auto.err"; then
    bad "session remembers: $1: the note asks for a declaration: $(head -c 300 "$work/remember.auto.err")"
  else
    ok
  fi
}
session_remembers macro_counter "; later full builds of this session type with one worker, until the session restarts with p.Counter declared"
session_remembers inferred_pairs "; later full builds of this session type with one worker"

# A file removed: the full build that finds it gone, at a count whose attempt gives way, names it among the
# answer's `removed` as one worker's does (without, the retry read the entries the attempt had already left
# the file out of, and answered `removed` with nothing).
session_removal() {
  local t
  for t in 1 $COUNTS; do
    rm -rf "$work/removal"
    cp -r tests/workers/macro_counter/use "$work/removal"
    printf 'package p\nclass Gone\n' > "$work/removal/gone.scala"
    timeout 120 python3 - "$TEQ" "$work/removal" "$t" "$work/macro_counter_lib" > "$work/removal.$t" 2>&1 <<'PY'
import json, os, subprocess, sys
teq, src, t, lib = sys.argv[1:]
p = subprocess.Popen([teq, "compiler", "watch", "--check", "--index", src, "--classpath", lib, "--threads", t], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def answer():
    a = json.loads(p.stdout.readline())
    a.pop("ms", None)
    print(json.dumps(a, sort_keys=True))
answer()
os.remove(os.path.join(src, "gone.scala"))
p.stdin.write("build\n")
p.stdin.flush()
answer()
p.stdin.write("quit\n")
p.stdin.flush()
p.wait(timeout=60)
PY
    if [ "$t" != 1 ] && ! cmp -s "$work/removal.1" "$work/removal.$t"; then
      bad "session removal: $t workers answer otherwise than one: $(diff "$work/removal.1" "$work/removal.$t" | head -3 | cut -c1-240 | tr '\n' ' ')"
      return
    fi
  done
  grep -q '"removed": \[".*gone.scala"\]' "$work/removal.1" && ok || bad "session removal: one worker's answer names no removed file: $(tail -1 "$work/removal.1" | cut -c1-200)"
}
session_removal

# A session's forked full builds keep nothing of theirs: the allocator's blocks in use (`stats`) after each of 169
# full builds (and more while the last ones are on the high level), a build's reading the higher of two answers,
# through the fork at one worker and at eight, read by tests/support/session_flat.py (without the fix, every forked
# build lost the peers' table of every shared arena, 48 KB a build, and every worker and merge thread its own
# handle, some sixteen bytes a thread, 6.7 KB over sixty builds at eight; the fixed builds measured 0 and 32 to
# 240 bytes). A session is read by its key, its program and its workers' count: a key with a row of
# tests/workers/session_flat_bands.tsv (tests/split/cycle at eight workers, the one measured) by the band's reading,
# any other by master's reading, unchanged (the lowest reading after the builds 90 to 109 less the lowest after 11 to
# 30), the line saying which. At eight workers the blocks in use sit on one of two levels some 4.5 KB apart, the high
# one in runs of builds (up to 23 seen under load), and one answer of two can be some 750 bytes low: the band's
# reading fails where any side of twenty builds is 2 KB or more above an earlier one, each side the lowest of its
# builds but those of a run on the level (a run 2 KB above the builds around it, each of its builds 3 to 7 KB above
# them, the row's band, which ends within fifty builds), where a run up stands outside the band (a growth's spike,
# red of its own, its line naming the script that measures the band again), and where the high level holds for more
# than fifty builds. Every session's levels are printed, a build a character. The reading is shown first on five
# recorded sessions, with no compiler in it: each is flat, and so is each of eight workers with its builds 90 to 109
# put on the high level (master's reading read that as a growth); each growing is not: by 112 bytes a build, by 2,700
# bytes from a build between master's sides, by 48 bytes a build with a 4,608-byte allocation freed at build 110, with
# the high level held over builds 11 to 109, and with 8,192 bytes held over builds 40 to 44 and again over 90 to 109.
session_flat() {
  local how grown levels read seq said which
  reading() {
    read=$(timeout 120 python3 tests/support/session_flat.py "$@" 2>&1)
    said=$?
    grown=$(sed -n 1p <<< "$read") levels=$(sed -n 2p <<< "$read") which=$(sed -n 3p <<< "$read")
    [[ $said = 0 && $grown =~ ^-?[0-9]+$ && $levels =~ ^[0-9]+\ -?[0-9]+\ [0-9]+\ [0-9]+:\ [.^]+$ && $which == "reading: "* ]] || { said="no reading (exit $said): $(head -1 <<< "$read" | cut -c1-120)"; grown= levels= which=; }
  }
  # red, by the band's reading (a key with a measured row): a growth, a high level held past fifty builds, or a run up
  # outside the band (`<longest> <low> <levelled> <spikes>: <sequence>`); by master's (any other key): a growth
  red() {
    local n=${levels%%:*}
    [ "$grown" -ge 2048 ] && return 0
    [[ $which == "reading: master's"* ]] && return 1
    [ "${levels%% *}" -gt 50 ] || [ "${n##* }" -gt 0 ]
  }
  # why a red is one: a run outside the band names the script that measures the band again
  why_red() {
    local n=${levels%%:*}
    if [ "$grown" -ge 2048 ]; then echo "grew by $grown bytes"
    elif [ "${levels%% *}" -gt 50 ]; then echo "held the high level for ${levels%% *} builds, past fifty"
    else echo "had ${n##* } runs up outside the band (measured again by: python3 tests/support/session_flat.py band <teq> <workers> <sessions>)"; fi
  }
  # flat_reading/grown_reading <session> <terms> <what> [<workers>]: a recorded session of tests/split/cycle at
  # <workers> (8 unless named), read by its key's reading
  flat_reading() {
    reading series "tests/workers/session_flat_$1.txt" $2 --key "tests/split/cycle@${4:-8}"
    if [ -z "$grown" ]; then bad "session flat's reading: $3: $said"; elif ! red; then ok; else bad "session flat's reading: $3 $(why_red) ($which; levels: $levels)"; fi
  }
  grown_reading() {
    reading series "tests/workers/session_flat_$1.txt" $2 --key "tests/split/cycle@${4:-8}"
    if [ -z "$grown" ]; then bad "session flat's reading: $3: $said"; elif red; then ok; else bad "session flat's reading: $3 reads as $grown bytes of growth ($which; levels: $levels)"; fi
  }
  # The reading refuses a record it cannot read: a recorded session cut short, and one with a line of three answers.
  refused_record() {
    reading series "$1" --key tests/split/cycle@8
    if [ -z "$grown" ]; then ok; else bad "session flat's reading: $2 reads as $grown bytes instead of being refused"; fi
  }
  # The band table refuses a row it cannot hold to, and no session is read with it: a key given twice (the same row,
  # and another band that keeps the controls below as they are), a program not in the tree, a row of four fields, a
  # low above its high. A table with a second key's row beside the committed one is read.
  table() {
    { cat tests/workers/session_flat_bands.tsv; printf "$2\n"; } > "$work/bands_$1.tsv"
    reading series tests/workers/session_flat_levels.txt --key tests/split/cycle@8 --bands "$work/bands_$1.tsv"
  }
  refused_table() {
    table "$@"
    if [ -n "$grown" ]; then bad "session flat's band table: $3 is read ($grown bytes) instead of being refused"
    elif [[ $said == *"the band table refused: "* ]]; then ok; else bad "session flat's band table: $3: $said"; fi
  }
  refused_table twice "$(grep -v '^#' tests/workers/session_flat_bands.tsv | grep . | head -1)" "a key given twice, the same row"
  refused_table other 'tests/split/cycle\t8\t3000\t7200\tplanted' "a key given twice, another band"
  refused_table program 'tests/split/no_such_program\t8\t3072\t7168\tplanted' "a program not in the tree"
  refused_table four 'tests/split/cycle\t2\t3072\t7168' "a row of four fields"
  refused_table inverted 'tests/split/cycle\t2\t7168\t3072\tplanted' "a low above its high"
  table second 'tests/split/cycle\t2\t3072\t7168\tplanted'
  if [ -n "$grown" ] && ! red; then ok; else bad "session flat's band table: a second key's row beside the committed one: ${said:-read as $grown bytes, $which}"; fi
  head -40 tests/workers/session_flat_levels.txt > "$work/session_flat_cut.txt"
  refused_record "$work/session_flat_cut.txt" "a recorded session cut to forty builds"
  sed '60s/$/ 1/' tests/workers/session_flat_levels.txt > "$work/session_flat_three.txt"
  refused_record "$work/session_flat_three.txt" "a recorded session with three answers on a line"
  local f
  for f in levels dip levels_120 dip_120; do
    flat_reading $f "" "the recorded session $f"
    flat_reading $f level@90-109 "the recorded session $f with its builds 90 to 109 on the high level"
    grown_reading $f 48,4608@1-109 "the recorded session $f leaking 48 bytes a build with 4,608 freed at build 110"
    grown_reading $f level@11-109 "the recorded session $f on the high level from build 11 to 109"
    grown_reading $f 8192@40-44,8192@90-109 "the recorded session $f holding 8,192 bytes over builds 40-44 and 90-109"
  done
  # a session of one worker, a key with no band measured: master's reading
  flat_reading one "" "the recorded session of one worker" 1
  grown_reading one 4608@90-109 "the recorded session of one worker holding 4,608 bytes over builds 90-109" 1
  grown_reading one 8192@40-44,8192@90-109 "the recorded session of one worker holding 8,192 bytes over builds 40-44 and 90-109" 1
  grown_reading levels 112 "the recorded session levels growing by 112 bytes a build"
  grown_reading levels_120 112 "the recorded session levels_120 growing by 112 bytes a build"
  grown_reading dip 2700@90 "the recorded session dip 2,700 bytes larger from its ninetieth build on"
  grown_reading dip_120 2700@60 "the recorded session dip_120 2,700 bytes larger from its sixtieth build on"
  for how in "TEQ_FORK=1 --threads 1" "--threads 8"; do
    reading session "$TEQ" $how
    seq=${levels#*: }
    [ -z "$levels" ] || echo "workers: session flat ($how): ${which#reading: }: the longest run on the high level ${levels%% *} builds of ${#seq}: $seq"
    if [ -z "$grown" ]; then bad "session flat ($how): $said"; elif ! red; then ok; else bad "session flat ($how): the blocks in use $(why_red) ($which; longest run, lowest reading, builds on a level, runs outside the band: a build a character: $levels)"; fi
  done
}
session_flat

# A session's count (docs/TARGETS.md, "The typer's workers"): `--threads`, then `TEQ_THREADS`, then
# the suites' switches (`TEQ_SESSION_WORKERS` every full build, `TEQ_SESSION_THREADS` the first),
# then the rule over the program's texts at each full build; `TEQ_SESSION_WORKERS=1` keeps it at one.
# A program over the threshold (bench/gen.py's, 51 files), two full builds (the first and one taken
# for the session's memory), the count of each as the session logs it.
session_count() {
  local what=$1 want=$2 got
  shift 2
  : > "$work/count.log"
  printf 'build\nquit\n' | env -u TEQ_THREADS -u TEQ_SESSION_WORKERS -u TEQ_SESSION_THREADS -u TEQ_FORK TEQ_COMPACT_EVERY=1 TEQ_SESSION_WORKERS_LOG=$work/count.log "$@" > /dev/null 2>&1
  got=$(cut -d' ' -f4- "$work/count.log" | head -2 | tr '\n' ';')
  [ -z "$want" ] && return
  if [ "$got" = "$want" ]; then ok; else bad "session count, $what: $got where $want"; fi
}
if timeout 60 python3 bench/gen.py "$work/count-src" 51 22 > /dev/null 2>&1; then
  big=$(cd "$work/count-src" && pwd)
  watch() { echo timeout 120 "$TEQ" compiler watch --check "$big" "$@"; }
  # The rule's count is the machine's (its cores and memory): one count of two or more, the same for
  # both builds, which the switch of the first build alone leaves the second to.
  session_count "the rule" "" $(watch)
  rule=$(cut -d' ' -f4- "$work/count.log" | head -2 | sort -u)
  case $rule in
    "joined "[2-9]* | "joined "[1-9][0-9]*) ok ;;
    *) bad "session count, the rule: one count of two or more expected for both builds: $(tr '\n' ';' < "$work/count.log")" ;;
  esac
  session_count "--threads over TEQ_THREADS and the switches" "joined 3;joined 3;" TEQ_THREADS=5 TEQ_SESSION_WORKERS=4 $(watch --threads 3)
  session_count "TEQ_THREADS over the switches" "joined 5;joined 5;" TEQ_THREADS=5 TEQ_SESSION_WORKERS=4 $(watch)
  session_count "TEQ_SESSION_WORKERS over the rule" "joined 4;joined 4;" TEQ_SESSION_WORKERS=4 $(watch)
  session_count "TEQ_SESSION_THREADS for the first build" "joined 3;$rule;" TEQ_SESSION_THREADS=3 $(watch)
  session_count "TEQ_SESSION_WORKERS=1 pins" "one;one;" TEQ_SESSION_WORKERS=1 $(watch)
  session_count "--threads 1 pins" "one;one;" TEQ_SESSION_WORKERS=4 $(watch --threads 1)
else
  bad "session count: the program over the threshold was not generated"
fi

# The interpreter's watch numbers the typing thread's epochs and containers anew at every full build of a
# session (`interp::dispose`): in the assertion-enabled build, whose `TEQ_SESSION_INVENTORY` reads the typing
# thread's counters before each full build's typer and after its run, a session of three full builds at two
# workers (the third and second taken for the session's memory) numbers each as the first, from the start. The
# fixture's macro is plain, so its runs are the inlining phase's, watched where the phase forks (forced here).
if "$TEQ" --version | grep -q assertions; then
  rm -f "$work/inventory.log"
  printf 'build\nbuild\nquit\n' | env -u TEQ_THREADS TEQ_PHASE_FORK=1 TEQ_COMPACT_EVERY=1 TEQ_SESSION_INVENTORY=$PWD/$work/inventory.log timeout 120 "$TEQ" compiler watch --check tests/workers/macro_cache --cacheable-state p.Squares --threads 2 > /dev/null 2>&1
  numbered=$(sed -nE 's/^[0-9]+ full build ([0-9]) after the run;.* next epoch=([0-9]+);.*/\1 \2/p' "$work/inventory.log" | tr '\n' ';')
  started=$(sed -nE 's/^[0-9]+ full build ([0-9]) before the typer;.* next epoch=([0-9]+);.* epoch owners=([0-9]+);.* containers made=([0-9]+);.*/\1 \2 \3 \4/p' "$work/inventory.log" | tr '\n' ';')
  case "$numbered" in
    "0 "[0-9]*";1 "*";2 "*";") ;;
    *) numbered=missing ;;
  esac
  if [ "$numbered" != missing ] && [ "$(echo "$numbered" | cut -d';' -f1 | cut -d' ' -f2)" -gt 1 ] && [ "$started" = "0 1 0 1;1 1 0 1;2 1 0 1;" ]; then ok; else
    bad "the watch's numbering across a session's full builds: after the runs $numbered, before the typers $started"
  fi
else
  echo "workers: the watch's numbering across a session's full builds unproven: the evidence is the assertion-enabled build's TEQ_SESSION_INVENTORY"
fi

# A record a publication sealed is never changed before the merge (`src/arena.rs`'s check of a published record, the
# assertion-enabled build's): a method with a default argument whose body is typed on demand and published before the
# traversal reaches its getters, its record's defaults waiting for the merge (`fill_own_getters`); and a local enum's
# cases, settled in place once their block knows what they capture, which no publication registers before
# (`settling_classes`, `settle_local_class`). Each under the hook and at four workers, against one worker; the
# release builds carry no such check, so the cases prove the order of their output alone there.
saved_counts=$COUNTS
COUNTS=4
same_output default_getter_sealed 1 compiler check tests/workers/default_getter_sealed
same_output local_enum_sealed 1 compiler check tests/cases/enum_case_defaults.scala
for c in tests/workers/default_getter_sealed tests/cases/enum_case_defaults.scala; do
  if TEQ_IDLE_WORKERS=0 saw 'after a publication sealed it' timeout 120 "$TEQ" compiler check "$c" --threads 4; then
    bad "$c: a record changed after its publication sealed it, under the hook"
  else
    ok
  fi
done
COUNTS=$saved_counts

# The loader's lock holder reads the base's types alone (`types::view`, the assertion-enabled build's check): a
# library class's inherited alternatives merged under the lock read no base instance the worker's own overlay holds,
# which its memo of base types kept from outside the lock (`base_type_of`'s `class_base_memo`; before, "the loader's
# lock holder read types from the holder's own overlay" in every forked check of zio-json's derivation for a case
# class nested in a class, one forked worker included, on master too). Under the hook at two and eight workers; the
# release builds carry no such check, so the case proves nothing there.
jars_of tests/classpath/jvm/nested_object_codec.scala jvm
if ! jars_require "base_memo_view"; then
  not_run "base_memo_view" "not in the coursier cache:$JARS_MISSING"
else
  for t in 2 8; do
    if TEQ_IDLE_WORKERS=0 saw 'view check' timeout 120 "$TEQ" compiler check tests/classpath/jvm/nested_object_codec.scala --classpath "$JARS_CP" --target jvm --std scala-library --threads $t; then
      bad "base_memo_view: a view check under the hook at $t workers"
    else
      ok
    fi
  done
fi

# The same for `base_type`'s cache (dotty's `baseTypeCache`), kept apart per view as `base_type_of`'s memo is
# (`ViewMemos`, swapped where the loader's lock is taken and released): the Java constructors of a std class absorbed
# under the lock compare their parameters through it (tests/cases/charsequence_release.scala, `new StringBuilder(...)`
# on the JVM, and the push pass's reduction of it, tests/workers/string_builder_view), and a given search in a std body
# typed under the lock for an inferred signature reads a candidate's base through it (tests/cases/std_maps_sets.scala);
# before, "the loader's lock holder read types from the holder's own overlay" in 10 of 10 runs of each of the first
# two under the hook at eight workers. Under the hook at two and eight workers.
for p in tests/cases/charsequence_release.scala tests/workers/string_builder_view tests/cases/std_maps_sets.scala; do
  for t in 2 8; do
    if TEQ_IDLE_WORKERS=0 saw 'view check' timeout 120 "$TEQ" compiler check "$p" --std scala-library --target jvm --threads $t; then
      bad "base_cache_view: a view check in $p under the hook at $t workers"
    else
      ok
    fi
  done
done

# Pending: an import whose `given T` selectors bound the givens it brings (`Namer.importBound`), the bound's type made
# by a worker after the fork, which the merge's renumbering finds no listing of (src/typer/merge/parallel.rs's
# "the merge's renumbering met type N made after the fork, which no listing handed over"): every forked build of these
# three aborts there, at two and at sixteen workers, on master (8907746df3) too. Kept for the repair, counted apart.
for p in tests/errors/given_import_bound_constrained.scala tests/cases/given_import_bounds.scala tests/cases/given_import_bound_situated.scala; do
  known "$(basename "$p" .scala)" "an import's given bound made after the fork, which no listing hands the merge" 1 compiler check "$p"
done

# What a worker reads of its peers' records answers as one worker's walk does (`Worker::attach`'s sweep): a kept call
# of the inlining phase folding a literal an earlier expansion evaluated, on the phase's every worker
# (`InlineState::evaluated`, handed over with `PhaseTables`; before, "Cannot reduce `inline if`" at one worker alone);
# a nested class's secondary constructor whose default reads the enclosing instance, the constructor and its getter
# typed by different workers, one outer parameter for both (`ctor_outer_params`, shared as `outer_this` is; before,
# the getter read an unbound local); and a match type seen through a prefix from eight files, one derived alias for
# every worker (`derived_aliases`, shared as `derived_opaques` is; before, eight type mismatches at eight workers).
TEQ_PHASE_FORK=1 same_output phase_evaluated_literal 3 compiler check tests/workers/phase_evaluated_literal
same_output ctor_outer_getter 3 run tests/workers/ctor_outer_getter
same_output derived_match_alias 3 compiler check tests/workers/derived_match_alias
TEQ_IDLE_WORKERS=0 same_output derived_match_alias_attached 1 compiler check tests/workers/derived_match_alias

# A named local class an inline method's body defines, the definition checked on each worker whose
# expansion asks for it first: the pickle of the body holds the class its block defines once
# (`Capture::block_classes`), at every count as at one (before, the products at two workers held a
# `TYPEDEF` of each worker's class, the definition reconstructed from the class's span).
ledger=tests/modules/ledgerlocalclass
# same_products <name> <sourceroot> <sources...>: the products a check writes at each count of COUNTS,
# byte for byte, against one worker's.
same_products() {
  local name=$1
  shift
  rm -rf "$work/$name.one"
  timeout 120 "$TEQ" compiler check --products "$work/$name.one" --sourceroot "$@" --threads 1 > /dev/null 2>&1
  local t
  for t in $COUNTS; do
    rm -rf "$work/$name.$t"
    timeout 120 "$TEQ" compiler check --products "$work/$name.$t" --sourceroot "$@" --threads $t > /dev/null 2>&1
    if ! diff -rq "$work/$name.one" "$work/$name.$t" > "$work/$name.diff" 2>&1; then
      bad "$name: $t workers write other products than one: $(head -2 "$work/$name.diff" | tr '\n' ' ' | cut -c1-200)"
      return
    fi
  done
  ok
}
same_products ledger_local_class "$ledger" "$ledger"/a/*.scala "$ledger"/b/*.scala

# A body its upstream's products withhold, which a downstream's macro runs into: the diagnostic
# names the member's place in the upstream's source at every count (before, at one worker the
# place of a definition the member's body makes, which has none, and the pseudo file's line).
withheld=tests/modules/macrowithheld
rm -rf "$work/withheld_upstream"
timeout 120 "$TEQ" compiler check --products "$work/withheld_upstream" --sourceroot "$withheld" "$withheld"/a/*.scala --threads 1 > /dev/null 2>&1
same_output withheld_place 2 compiler check --sourceroot "$withheld" --classpath "$work/withheld_upstream" "$withheld"/b/*.scala

# Every export case's products at one, two, eight and sixteen workers, byte for byte: forwarders
# are members made where their owners complete, on whichever worker completes them, and the merge
# keeps each one (before, an anonymous class's late forwarders vanished above one worker, `Env.tasty`
# of export_anonymous_value 966 bytes at one and 753 at two). A case reading jars is left out.
saved_counts=$COUNTS
COUNTS="2 8 16"
for src in tests/cases/*export* tests/modules/*export*; do
  case "$src" in *.expected) continue ;; esac
  name=$(basename "$src" .scala)
  if [ -d "$src" ]; then
    files=$(find "$src" -name '*.scala' | sort)
  else
    files=$src
  fi
  grep -q '^// jars:' $files && continue
  if [ -d "$src" ]; then root=$src; else root=tests/cases; fi
  same_products "export_$name" "$root" $files
  TEQ_PHASE_FORK=1 same_products "phase_fork_export_$name" "$root" $files
done
# A plain call inside a transparent expansion keeps the expansion's `INLINED` around it in the products
# whichever worker of the phase expands it: the worker adopts the main worker's records of the unit's
# kept calls (`Capture::adopt`), as dotty pickles before `Inlining` (before, a worker other than the
# main one dropped the wrapper: `Use.tasty` 641 bytes for 724 at sixteen workers, and the macro chain's
# products differed with the fork forced).
for name in phase_fork_products phase_fork_chain_wrap; do
  TEQ_PHASE_FORK=1 same_products "$name" "tests/workers/$name" $(find "tests/workers/$name" -name '*.scala' | sort)
done
COUNTS=$saved_counts

# What a worker makes after the fork and a table of the merge holds beside its records: the type a `given T`
# selector bounds its import by, kept with a class's imports (an object's body), with an anonymous class's
# environment (a block that holds one) and with a file's own imports (a file whose signatures name nothing, its
# imports first read where a body is typed); the prefix a match alias of a generic class is seen through, which
# keys the alias's copy; the own type of a `given T` selector, which the unused-import check keeps beside the
# imports; and the stored index of a local inline method the main worker copied. Each program ends at two, four,
# eight and sixteen workers as at one: the check's exit and diagnostics, what the built program prints, and the
# JavaScript the build wrote. A `given T` selector that admits nothing, in an object's body or at a file's top,
# gives one worker's error at every count (scalac's E172); a selector's own type read after the merge, where the
# inlining phase's search credits the selector its given came through, gives one worker's unused-import warnings,
# the check's and those `teq fix` reads for its `NoUnusedImports`. Then the first five and the two files' imports
# at the count the compiler picks for itself, beside enough source for it to fork (above 512 KiB, no top-level
# definition half of it; `--time` prints the workers' join where it did): twenty-four checks each end as one
# worker's.
# same_run_and_js <name> <trials> <inputs...>: same_output of a run of the inputs, and the JavaScript each
# count's build wrote against one worker's.
same_run_and_js() {
  local name=$1 trials=$2
  shift 2
  one "$name" 1 run "$@" > "$work/$name.one" 2>&1
  local i t
  for i in $(seq 1 "$trials"); do
    for t in $COUNTS; do
      one "$name" $t run "$@" > "$work/$name.$t" 2>&1
      if ! cmp -s "$work/$name.one" "$work/$name.$t"; then
        bad "$name: $t workers differ from one at trial $i: $(diff "$work/$name.one" "$work/$name.$t" | head -3 | tr '\n' ' ' | cut -c1-200)"
        return
      fi
      if ! cmp -s "$work/$name.1.js" "$work/$name.$t.js"; then
        bad "$name: $t workers write other JavaScript than one at trial $i"
        return
      fi
    done
  done
  ok
}
saved_counts=$COUNTS
COUNTS="2 4 8 16"
for fork in import_bound:tests/cases/given_import_bounds.scala import_bound_situated:tests/cases/given_import_bound_situated.scala \
  anon_import_bound:tests/workers/fork_anon_import_bound derived_alias_prefix:tests/workers/fork_derived_alias_prefix \
  local_inline_index:tests/cases/inline_phase_local_through_transparent \
  object_import_bound_summon:tests/workers/fork_object_import_bound_summon \
  object_import_bound_inline:tests/workers/fork_object_import_bound_inline; do
  same_lines "fork_${fork%%:*}_check" '.*' 6 compiler check "${fork#*:}"
  same_run_and_js "fork_${fork%%:*}_run" 6 "${fork#*:}"
done
same_lines fork_import_bound_constrained_check '.*' 6 compiler check tests/errors/given_import_bound_constrained.scala
same_lines fork_file_import_bound_check '.*' 6 compiler check tests/workers/fork_file_import_bound
same_lines fork_file_import_alias_bound_check '.*' 6 compiler check tests/workers/fork_file_import_alias_bound
same_lines fork_import_sel_bound_check '.*' 6 compiler check --wunused imports tests/workers/fork_import_sel_bound
printf 'rules = [NoUnusedImports]\n' > "$work/fork_fix.conf"
same_lines fork_import_sel_bound_fix '.*' 6 compiler fix --check tests/workers/fork_import_sel_bound --config "$work/fork_fix.conf"
COUNTS=$saved_counts
filler=$work/fork_filler
mkdir -p "$filler"
for i in $(seq 1 64); do
  { echo "package filler"; echo "object Fill$i:"; for j in $(seq 1 260); do echo "  def step$j(x: Int): Int = x + $j"; done; } > "$filler/Fill$i.scala"
done
for fork in import_bound:tests/cases/given_import_bounds.scala import_bound_situated:tests/cases/given_import_bound_situated.scala \
  anon_import_bound:tests/workers/fork_anon_import_bound derived_alias_prefix:tests/workers/fork_derived_alias_prefix \
  local_inline_index:tests/cases/inline_phase_local_through_transparent \
  file_import_bound:tests/workers/fork_file_import_bound file_import_alias_bound:tests/workers/fork_file_import_alias_bound; do
  name=fork_${fork%%:*}_own_count
  sources=$(find "${fork#*:}" -name '*.scala' | sort)
  { timeout 120 "$TEQ" compiler check $sources "$filler"/*.scala --threads 1 2>&1; echo "exit $?"; } > "$work/$name.one"
  if ! timeout 120 "$TEQ" compiler check $sources "$filler"/*.scala --time 2>&1 | grep -q 'the others joined'; then
    bad "$name: the compiler picked one worker beside the filler"
    continue
  fi
  differs=
  for i in $(seq 1 24); do
    { timeout 120 "$TEQ" compiler check $sources "$filler"/*.scala 2>&1; echo "exit $?"; } > "$work/$name.own"
    cmp -s "$work/$name.one" "$work/$name.own" || { differs=$i; break; }
  done
  if [ -n "$differs" ]; then
    bad "$name: its own count differs from one worker at check $differs: $(diff "$work/$name.one" "$work/$name.own" | head -3 | tr '\n' ' ' | cut -c1-200)"
  else
    ok
  fi
done

# A memo of the typer keyed or valued by a worker's numbers and asked again after the merge: the simplified
# form of a union a worker met (`Dog | Animal`), read where the file a macro of the run suspended is typed
# again. The check at two, four, eight and sixteen workers is one worker's, which accepts the program as scalac
# does (without, "value get is not a member of Any" in most runs), and the built program prints scalac's `dog1`
# from one worker's JavaScript.
saved_counts=$COUNTS
COUNTS="2 4 8 16"
same_lines fork_memo_simplified_check '.*' 6 compiler check tests/workers/fork_memo_simplified
same_run_and_js fork_memo_simplified_run 6 tests/workers/fork_memo_simplified
if [ "$(cat "$work/fork_memo_simplified_run.one")" = dog1 ]; then ok; else bad "fork_memo_simplified_printed: one worker prints $(head -1 "$work/fork_memo_simplified_run.one" | cut -c1-80), scalac dog1"; fi
COUNTS=$saved_counts

# A type lambda's binder annotation is kept by the binder's type parameter, which a worker makes and the merge
# renumbers: the merge's own sweep (TEQ_MERGE_SWEEP, above) finds no worker's id left, and each program's check
# at two, four, eight and sixteen workers is one worker's (without, "the merge left the workers' ids in the
# merged program" at every count above one).
saved_counts=$COUNTS
COUNTS="2 4 8 16"
for annotated in tests/workers/fork_binder_annotation tests/cases/bottom_path_kinds.scala tests/cases/poly_context_bound_names.scala \
  tests/errors/binder_annotation_checks.scala tests/errors/binder_annotations.scala tests/errors/binder_annotation_args.scala; do
  name=$(basename "$annotated" .scala)
  same_lines "fork_annots_${name#fork_}" '.*' 2 compiler check "$annotated"
done
COUNTS=$saved_counts

# A module rebuilt in part over its own products: the products' pickles name the vals of the sources
# rebuilt beside them, whose signatures other workers are still computing. A path a pickle names
# through such a val is the val's path, read without the val's signature (dotty's `TermRef(prefix,
# name)`, which forces nothing), and what the val stands for is asked where a type is compared, outside
# the loader's lock (before, the decode asked for the signature under the lock and the build stopped
# with "a wait on a cell under the loader's lock": 5 of 12 seeds at two workers for the forwarders).
# A wait under the lock that is left gives the build to one worker (the scenarios at the end of this file), so
# a check of exits and output would pass with such a wait back: each shaken check of a scenario whose subject is a
# wait taken out from under the lock also runs under `TEQ_SERIAL_TRACE=1`, and none may say that one gave way.
# untraced <file>: the file without the lines `TEQ_SERIAL_TRACE` adds.
untraced() {
  grep -v -E "^teq: (typed again by one worker: |a wait under the loader's lock gave way: |a read under the loader's lock refused: |reads under the loader's lock counted: )" "$1"
}
# at_the_lock <file>: whether a wait under the loader's lock gave the traced build to one worker.
at_the_lock() {
  grep -q "^teq: a wait under the loader's lock gave way: " "$1"
}

# A module that calls an upstream module's transparent inline method whose body declares a class: the
# expansion's copy of the class is written in the calling module's pickles, from which a later
# module's build and the interpreter take the caller's body.
# over_products <fixture> <scalac's lines...>: tests/workers/<fixture>/a built to products at one
# worker, tests/workers/<fixture>/b over them to products of its own at one worker, which succeeds;
# then the program tests/workers/<fixture>/main built over both prints scalac's lines.
over_products() {
  local name=$1 dir=tests/workers/$1 a=$work/$1_a b=$work/$1_b
  shift
  rm -rf "$a" "$b"
  timeout 120 "$TEQ" compiler check --products "$a" --sourceroot "$dir" "$dir"/a/*.scala --threads 1 > /dev/null 2>&1
  if timeout 120 "$TEQ" compiler check --products "$b" --sourceroot "$dir" "$dir"/b/*.scala --classpath "$a" --threads 1 > "$work/$name.built" 2>&1; then
    ok
  else
    bad "${name}_built: one worker does not build the module: $(grep -m1 -E 'error|never written' "$work/$name.built" | cut -c1-120)"
    return
  fi
  one "${name}_run" 1 run "$dir"/main/*.scala --classpath "$b:$a" > "$work/${name}_run.one" 2>&1
  if [ "$(cat "$work/${name}_run.one")" = "$(printf '%s\n' "$@")" ]; then
    ok
  else
    bad "${name}_printed: over the module's products the program prints $(head -3 "$work/${name}_run.one" | tr '\n' ' ' | cut -c1-120), scalac $*"
  fi
}
# over_products_at_counts <fixture> <scalac's lines...>: over_products, then b built over a's products
# at each count of COUNTS under seeds 1 to 12 of the shaker: its products are one worker's file by
# file, and no build was given to one worker by a wait under the loader's lock.
over_products_at_counts() {
  local name=$1 dir=tests/workers/$1 a=$work/$1_a b=$work/$1_b s t differ="" gave=""
  over_products "$@"
  [ -d "$b" ] || return
  for s in $(seq 1 12); do
    for t in $COUNTS; do
      rm -rf "$b.$t"
      TEQ_SERIAL_TRACE=1 TEQ_SHAKE="$s:item,claimed,computed" timeout 120 "$TEQ" compiler check --products "$b.$t" --sourceroot "$dir" "$dir"/b/*.scala --classpath "$a" --threads $t > "$work/$name.shaken" 2>&1
      diff -rq "$b" "$b.$t" > "$work/$name.diff" 2>&1 || differ="$differ $t workers under TEQ_SHAKE=$s ($(head -1 "$work/$name.diff" | cut -c1-100));"
      at_the_lock "$work/$name.shaken" && gave="$gave $t workers under TEQ_SHAKE=$s;"
    done
  done
  [ -z "$differ" ] && ok || bad "${name}_counts: the module's products are not one worker's at$differ"
  [ -z "$gave" ] && ok || bad "${name}_waits_under_lock: a wait under the loader's lock gave the module's build to one worker at$gave"
}
# over_products_withheld <fixture> <reason>: a module with one body its pickle cannot hold:
# tests/workers/<fixture>/a built to products at one worker, tests/workers/<fixture>/b over them at
# one worker, which succeeds; the program tests/workers/<fixture>/main over both is refused for the
# body withheld, with the reason; and b's products at each count of COUNTS under seeds 1 to 12 of the
# shaker are one worker's file by file.
over_products_withheld() {
  local name=$1 reason=$2 dir=tests/workers/$1 a=$work/$1_a b=$work/$1_b s t differ=""
  rm -rf "$a" "$b"
  timeout 120 "$TEQ" compiler check --products "$a" --sourceroot "$dir" "$dir"/a/*.scala --threads 1 > /dev/null 2>&1
  if timeout 120 "$TEQ" compiler check --products "$b" --sourceroot "$dir" "$dir"/b/*.scala --classpath "$a" --threads 1 > "$work/$name.built" 2>&1; then
    ok
  else
    bad "${name}_built: one worker does not build the module: $(grep -m1 -E 'error|never written' "$work/$name.built" | cut -c1-120)"
    return
  fi
  one "${name}_run" 1 run "$dir"/main/*.scala --classpath "$b:$a" > "$work/${name}_run.one" 2>&1
  if grep -q 'is withheld from the products of ' "$work/${name}_run.one" && grep -qF "$reason" "$work/${name}_run.one"; then
    ok
  else
    bad "${name}_withheld: over the module's products the program is not refused for the body withheld ($reason): $(head -3 "$work/${name}_run.one" | tr '\n' ' ' | cut -c1-160)"
  fi
  for s in $(seq 1 12); do
    for t in $COUNTS; do
      rm -rf "$b.$t"
      TEQ_SHAKE="$s:item,claimed,computed" timeout 120 "$TEQ" compiler check --products "$b.$t" --sourceroot "$dir" "$dir"/b/*.scala --classpath "$a" --threads $t > "$work/$name.shaken" 2>&1
      diff -rq "$b" "$b.$t" > "$work/$name.diff" 2>&1 || differ="$differ $t workers under TEQ_SHAKE=$s ($(head -1 "$work/$name.diff" | cut -c1-100));"
    done
  done
  [ -z "$differ" ] && ok || bad "${name}_counts: the module's products are not one worker's at$differ"
}
# The anonymous class of the method's body declares a class and a trait, and the caller expands the
# method twice. The pickle cannot hold the caller's body yet (the writer lists each copy's nested
# class as another copy's): the body alone is withheld, with its reason, and the module builds
# (before, its build stopped: "references to definitions never written"), at every count the same.
over_products_withheld product_body_nested_class "the body does not define"
# The class overrides a member of its parent (before, above one worker a program over the module's
# products printed the parent's `rod abc`), and implements its parent's abstract members (before, such
# a program stopped: the class had no `label`).
over_products_at_counts product_body_member_override "got abc/rod b1"
over_products_at_counts product_body_members_implemented "got abc/rod b1"
# rebuilt_in_part <fixture> <scalac's lines...>: tests/workers/<fixture>'s Stock.scala and
# Counter.scala built to products at one worker, then Stock.scala and Use.scala over them: the check
# under the points the typing rows shake, seeds 1 to 12 at two and at eight workers, none of them given
# to one worker by a wait under the lock, and the program the part build makes, which prints scalac's
# lines at every count.
rebuilt_in_part() {
  local name=$1 dir=tests/workers/$1 products=$work/$1_products
  shift
  rm -rf "$products"
  timeout 120 "$TEQ" compiler check --products "$products" --sourceroot "$dir" "$dir/Stock.scala" "$dir/Counter.scala" --threads 1 > /dev/null 2>&1
  local part=("$dir/Stock.scala" "$dir/Use.scala" --classpath "$products") s t stopped="" gave=""
  for s in $(seq 1 12); do
    for t in 2 8; do
      TEQ_SERIAL_TRACE=1 TEQ_SHAKE="$s:item,claimed,computed" timeout 120 "$TEQ" compiler check "${part[@]}" --threads $t > "$work/$name.shaken" 2>&1 ||
        stopped="$stopped $t workers under TEQ_SHAKE=$s ($(grep -m1 -E 'error|panicked' "$work/$name.shaken" | cut -c1-80));"
      at_the_lock "$work/$name.shaken" && gave="$gave $t workers under TEQ_SHAKE=$s;"
    done
  done
  [ -z "$stopped" ] && ok || bad "${name}_shaken: the part build fails at$stopped"
  [ -z "$gave" ] && ok || bad "${name}_waits_under_lock: a wait under the loader's lock gave the part build to one worker at$gave"
  same_output "${name}_run" 2 run "${part[@]}"
  if [ "$(cat "$work/${name}_run.one")" = "$(printf '%s\n' "$@")" ]; then
    ok
  else
    bad "${name}_printed: one worker prints $(head -3 "$work/${name}_run.one" | tr '\n' ' ' | cut -c1-120), scalac $*"
  fi
}
# Forwarders of two vals whose types are inferred.
rebuilt_in_part partial_rebuild_forwarders stock-init p12
# A val that stands for an object: its forwarder read as the object, the object given where a
# products method takes the val's singleton, and a member type through a products val declared as it.
rebuilt_in_part partial_rebuild_object_stand_in stock-init inner-init 364
# The singleton type of an inherited val in the body of a products class's transparent method, which
# is converted while the program is typed.
rebuilt_in_part partial_rebuild_path_in_body 3
# An export's forwarder of an object keeps the object's type where a pickle names it.
rebuilt_in_part partial_rebuild_forwarded_object 1
# A member the products name as a val's path which the sources built again write as a def of a
# singleton result is a path all the same (dotty's `Types.isStable`: `tp.info.isStable`): the part
# build is accepted and prints scalac's lines. At one worker, where no other worker is computing the
# def's signature when the pickle is read.
val_now_def=tests/workers/partial_rebuild_val_now_def
rm -rf "$work/partial_rebuild_val_now_def_products"
timeout 120 "$TEQ" compiler check --products "$work/partial_rebuild_val_now_def_products" --sourceroot "$val_now_def" "$val_now_def/Stock.scala" "$val_now_def/Counter.scala" --threads 1 > /dev/null 2>&1
one partial_rebuild_val_now_def 1 run "$val_now_def/rebuilt/Stock.scala" "$val_now_def/Use.scala" --classpath "$work/partial_rebuild_val_now_def_products" > "$work/partial_rebuild_val_now_def.one" 2>&1
if [ "$(cat "$work/partial_rebuild_val_now_def.one")" = "$(printf '%s\n' stock-init shelf-init 33)" ]; then
  ok
else
  bad "partial_rebuild_val_now_def: one worker prints $(head -3 "$work/partial_rebuild_val_now_def.one" | tr '\n' ' ' | cut -c1-160), scalac stock-init shelf-init 33"
fi

# The result of a rebuilt def that returns an instance's nested object is seen through the
# products path to that instance: Holder.inner.n has the type of Holder.inner.N.
nested_def=tests/workers/partial_rebuild_nested_def
rm -rf "${work:?}/partial_rebuild_nested_def_products"
timeout 120 "$TEQ" compiler check --products "$work/partial_rebuild_nested_def_products" --sourceroot "$nested_def" "$nested_def/Stock.scala" "$nested_def/Counter.scala" --threads 1 > /dev/null 2>&1
one partial_rebuild_nested_def 1 run "$nested_def/rebuilt/Stock.scala" "$nested_def/Use.scala" --classpath "$work/partial_rebuild_nested_def_products" > "$work/partial_rebuild_nested_def.one" 2>&1
if [ "$(cat "$work/partial_rebuild_nested_def.one")" = "$(printf '%s\n' holder-init n-init 55)" ]; then
  ok
else
  bad "partial_rebuild_nested_def: one worker prints $(head -3 "$work/partial_rebuild_nested_def.one" | tr '\n' ' ' | cut -c1-160), scalac holder-init n-init 55"
fi

# A given class the products hold whose type names a val of the sources built again, searched from that
# val's own initialiser: the whole build sets the candidate aside there, its class being under
# completion (dotty's `TempClassInfo`: the class has no parents yet), and the part build answers as
# the whole does: the candidate, whose comparison reads the val's signature in progress on the same
# thread, does not fit and nothing is reported (before, "recursive value alias needs type"). scalac's
# pickle reader has the same state for what it is reading (`TreeUnpickler`: a class's `TempClassInfo`,
# an alias's empty bounds).
# rebuilt_by_contract <fixture> <scalac's lines...>: the module built in part as a build does it:
# tests/workers/<fixture>'s three sources built to products at one worker, then Stock.scala and
# Use.scala built again into and over a copy of that directory (`--products P --classpath P`: the
# build's own, read without its entries of the two sources). The part build is accepted at one worker
# and under the points the typing rows shake, seeds 1 to 12 at two and at eight workers; the directory
# it leaves is each time the whole build's, file for file; and the whole build's program prints
# scalac's lines.
rebuilt_by_contract() {
  local name=$1_by_contract dir=tests/workers/$1 whole=$work/$1_whole own=$work/$1_own
  shift
  rm -rf "$whole"
  timeout 120 "$TEQ" compiler check --products "$whole" --sourceroot "$dir" "$dir/Stock.scala" "$dir/Counter.scala" "$dir/Use.scala" --threads 1 > /dev/null 2>&1
  local part=(compiler check --products "$own" --sourceroot "$dir" --classpath "$own" "$dir/Stock.scala" "$dir/Use.scala")
  local run s t at accepted stopped="" other="" runs="0:1"
  for s in $(seq 1 12); do
    runs="$runs $s:2 $s:8"
  done
  for run in $runs; do
    s=${run%:*} t=${run#*:}
    rm -rf "$own"
    cp -r "$whole" "$own"
    if [ $s = 0 ]; then
      at="one worker"
      timeout 120 "$TEQ" "${part[@]}" --threads $t > "$work/$name.shaken" 2>&1
    else
      at="$t workers under TEQ_SHAKE=$s"
      TEQ_SHAKE="$s:item,claimed,computed" timeout 120 "$TEQ" "${part[@]}" --threads $t > "$work/$name.shaken" 2>&1
    fi
    accepted=$?
    if [ $accepted = 0 ]; then
      diff -r "$whole" "$own" > "$work/$name.diff" 2>&1 || other="$other $at ($(head -1 "$work/$name.diff" | cut -c1-80));"
    else
      stopped="$stopped $at ($(grep -m1 -E 'error|panicked' "$work/$name.shaken" | cut -c1-80));"
    fi
  done
  [ -z "$stopped" ] && ok || bad "${name}_shaken: the part build fails at$stopped"
  [ -z "$other" ] && ok || bad "${name}_published: the part build leaves another directory than the whole build's at$other"
  one "$name" 1 run "$dir/Stock.scala" "$dir/Counter.scala" "$dir/Use.scala" > "$work/$name.whole" 2>&1
  if [ "$(cat "$work/$name.whole")" = "$(printf '%s\n' "$@")" ]; then
    ok
  else
    bad "${name}_whole: the whole build prints $(head -3 "$work/$name.whole" | tr '\n' ' ' | cut -c1-120), scalac $*"
  fi
}
# The given's type names the val through a products type alias.
rebuilt_by_contract partial_rebuild_given_through_alias stock-init shelf-init int13
# The same with the directory on the class path alone: another module's products whose object the
# program defines again, where a pickle names the program's val in the same way. scalac's own build
# of the two sources over the classes accepts this one.
rebuilt_in_part partial_rebuild_given_through_alias stock-init shelf-init int13
# The given's type names the val itself.
rebuilt_by_contract partial_rebuild_given_of_val stock-init shelf-init int13
# The val is no object: a String.
rebuilt_by_contract partial_rebuild_given_of_plain_val stock-init int1int3p
# The same given is found where its val is complete: a later search for the val's own instance.
rebuilt_by_contract partial_rebuild_given_wanted_later stock-init shelf-init alias3int2
# The given is an implicit object, whose class is under completion in the whole build in the same way.
rebuilt_by_contract partial_rebuild_given_object stock-init shelf-init int13
# The search stands in a local method of the val's initialiser: the method's own signature is
# completed inside the val's, and the val is still the one in whose initialiser the search stands.
rebuilt_by_contract partial_rebuild_given_in_local_method stock-init shelf-init 3

# That rule stands for one state of the whole build, the given's class under completion while the val
# its parents name is typed; where the whole build has no such state the part build is refused as the
# whole is.
# refused_by_contract <fixture> <words>: tests/workers/<fixture>'s three sources (Stock.scala before
# its edit) copied to a tree and built to products at one worker, then the tree's Stock.scala
# replaced by <fixture>/rebuilt/Stock.scala and built again with Use.scala into and over a copy of
# the directory, at one worker and at eight: refused, the words among what it prints.
refused_by_contract() {
  local name=$1_by_contract dir=tests/workers/$1 tree=$work/$1_tree whole=$work/$1_whole own=$work/$1_own t
  rm -rf "$tree" "$whole"
  mkdir -p "$tree"
  cp "$dir/Stock.scala" "$dir/Counter.scala" "$dir/Use.scala" "$tree/"
  timeout 120 "$TEQ" compiler check --products "$whole" --sourceroot "$tree" "$tree/Stock.scala" "$tree/Counter.scala" "$tree/Use.scala" --threads 1 > /dev/null 2>&1
  cp "$dir/rebuilt/Stock.scala" "$tree/Stock.scala"
  for t in 1 8; do
    rm -rf "$own"
    cp -r "$whole" "$own"
    if timeout 120 "$TEQ" compiler check --products "$own" --sourceroot "$tree" --classpath "$own" "$tree/Stock.scala" "$tree/Use.scala" --threads $t > "$work/$name.$t" 2>&1; then
      bad "$name: the part build is accepted at $t workers"
      return
    fi
    if ! grep -qF "$2" "$work/$name.$t"; then
      bad "$name: $t workers refuse with other words: $(head -1 "$work/$name.$t" | cut -c1-160)"
      return
    fi
  done
  ok
}
# Two vals, a given class of the products typed by each, each val's initialiser searching: the search
# in the second's initialiser meets the given of the first, a val in progress further out. A crossing
# of two vals, which the whole build refuses (scalac: E124).
refused_by_contract partial_rebuild_two_vals_crossing "error: recursive value first needs type"
# The products' given is an alias given, which has no class: in the whole build its own signature is
# in progress there, and the build is refused (scalac: E124).
refused_by_contract partial_rebuild_alias_given "error: recursive value alias needs type"

# A higher-kinded type parameter's kind and its written bound where the class is applied before it is complete: in
# the file typed before the class's, inside the class's own definition, in a block before the class. The parameter
# has its clause's kind from the start and the application's bound is read once it is resolved, at one worker,
# where a class's parameters are made before the class is completed, as at two, four, eight and sixteen, where a
# worker completes the class whole: each program's run or check at those counts is one worker's (without, a
# block's class applied before its definition was refused at one worker and accepted above it, and an argument of
# another kind or outside the bound the other way round). The last of each list applies a class inside its own
# parameter's bound.
saved_counts=$COUNTS
COUNTS="2 4 8 16"
for early in tests/cases/early_param_kind tests/cases/early_param_kind_defined_first tests/cases/early_param_kind_one_file.scala \
  tests/cases/early_param_kind_inner_class tests/cases/early_param_kind_own_bound.scala; do
  same_output "$(basename "$early" .scala)" 2 run "$early"
done
for early in tests/errors/early_param_kind_bound tests/errors/early_param_kind_bound_defined_first tests/errors/early_param_kind_wrong \
  tests/errors/early_param_kind_wrong_defined_first tests/errors/early_param_kind_bound_one_file.scala tests/errors/early_param_kind_wrong_block.scala \
  tests/errors/early_param_kind_own_bound.scala; do
  same_lines "$(basename "$early" .scala)" '.*' 2 compiler check "$early"
done
COUNTS=$saved_counts

# A class that mixes in a trait nested in a class defines the trait's outer accessor unless the trait is a pure
# interface (dotty's `ExplicitOuter.needsOuterIfReferenced`): its members deferred, no parameter with a default,
# which is read from what the trait's methods are written as (`TreeInfo.defKind`) and asks no signature. The
# class's check holds the loader's lock there, and a method's signature that another worker was completing was
# waited for under it ("a wait on a cell under the loader's lock": a check of the first program stopped in about
# half of a hundred schedules at eight workers, and in some with no shaking). Each program's check under twenty
# schedules at eight and at sixteen workers is one worker's, and its run prints scalac's lines.
# As above, each shaken check also runs under `TEQ_SERIAL_TRACE=1`, and none may say that a wait under the lock
# gave way (`at_the_lock`).
shaken_as_one() {
  local name=$1 program=$2
  shift 2
  timeout 120 "$TEQ" compiler check "$program" --threads 1 > "$work/$name.one" 2>&1
  local s t differ="" gave=""
  for s in $(seq 1 20); do
    for t in 8 16; do
      TEQ_SERIAL_TRACE=1 TEQ_SHAKE=$s timeout 120 "$TEQ" compiler check "$program" --threads $t > "$work/$name.traced" 2>&1
      at_the_lock "$work/$name.traced" && gave="$gave $t workers under TEQ_SHAKE=$s;"
      untraced "$work/$name.traced" > "$work/$name.$t"
      cmp -s "$work/$name.one" "$work/$name.$t" || differ="$differ $t workers under TEQ_SHAKE=$s ($(grep -m1 -E 'error|panicked' "$work/$name.$t" | cut -c1-80));"
    done
  done
  [ -z "$differ" ] && ok || bad "${name}_shaken: the check differs from one worker's at$differ"
  [ -z "$gave" ] && ok || bad "${name}_waits_under_lock: a wait under the loader's lock gave the check to one worker at$gave"
  one "$name" 1 run "$program" > "$work/$name.run" 2>&1
  if [ "$(cat "$work/$name.run")" = "$(printf '%s\n' "$@")" ]; then
    ok
  else
    bad "${name}_run: prints $(head -3 "$work/$name.run" | tr '\n' ' ' | cut -c1-120), scalac $*"
  fi
}
shaken_as_one nested_trait_abstract_defs tests/workers/nested_trait_abstract_defs.scala hammer1
shaken_as_one nested_trait_method_names_val tests/workers/nested_trait_method_names_val.scala true true
shaken_as_one nested_trait_inferred_prefix tests/workers/nested_trait_inferred_prefix.scala 2
shaken_as_one nested_trait_two_files tests/workers/nested_trait_two_files 1
# An abstract var of such a trait has a setter, a member without a definition whose signature is the var's: it is
# read as the def of one parameter without a default that it stands for (dotty's `Desugar.valDef`).
shaken_as_one nested_trait_abstract_vars tests/workers/nested_trait_abstract_vars.scala hammer1
shaken_as_one nested_trait_abstract_var_inferred_prefix tests/workers/nested_trait_abstract_var_inferred_prefix.scala 2
# The member of an intersection whose two parts overload one name is the parts' overloads met (dotty's
# `Denotation.meet`): each alternative of the second part compared with the first's by their signatures, the
# unmatched ones joining them in a set every worker shares. The comparison runs before the loader's lock is taken,
# where a signature another worker is completing is waited for, and the set is published under it; made under the
# lock, the wait stopped the build ("a wait on a cell under the loader's lock": the first program in nearly every
# schedule at eight workers, and in four checks of five with no shaking). Each program's check under twenty
# schedules at eight and at sixteen workers is one worker's, and its run prints scalac's lines.
shaken_as_one meet_overloads_arity_first tests/workers/meet_overloads_arity_first k6t
shaken_as_one meet_overloads_generic_owner tests/workers/meet_overloads_generic_owner k6t
# A cycle through the signature of an alternative the meet compares, across two files (scalac: E044): the wait
# that would close it gives the build to one worker, which reports the recursive use; every schedule ends with one
# worker's error.
shaken_refusal() {
  local name=$1 program=$2 text=$3
  timeout 120 "$TEQ" compiler check "$program" --threads 1 > "$work/$name.one" 2>&1
  grep -qF -- "$text" "$work/$name.one" && ok || bad "${name}_refused: one worker does not report $text: $(head -2 "$work/$name.one" | tr '\n' ' ' | cut -c1-120)"
  local s t differ="" gave=""
  for s in $(seq 1 20); do
    for t in 8 16; do
      TEQ_SERIAL_TRACE=1 TEQ_SHAKE=$s timeout 120 "$TEQ" compiler check "$program" --threads $t > "$work/$name.traced" 2>&1
      at_the_lock "$work/$name.traced" && gave="$gave $t workers under TEQ_SHAKE=$s;"
      untraced "$work/$name.traced" > "$work/$name.$t"
      cmp -s "$work/$name.one" "$work/$name.$t" || differ="$differ $t workers under TEQ_SHAKE=$s ($(grep -m1 -E 'error|panicked' "$work/$name.$t" | cut -c1-80));"
    done
  done
  [ -z "$differ" ] && ok || bad "${name}_shaken: the check differs from one worker's at$differ"
  [ -z "$gave" ] && ok || bad "${name}_waits_under_lock: a wait under the loader's lock gave the check to one worker at$gave"
}
shaken_refusal meet_overloads_cycle tests/workers/meet_overloads_cycle "recursive use of at needs an explicit result type"

# A library's data that names the program: the products of a module some of whose sources are built again into and
# over them (`--products P --classpath P`) hold classes of the sources left alone, and what those classes name of
# the sources built again is the program's. The thread that reads such a class holds the loader's lock, and what it
# asks for (the signature of a val on a parent's path, a class's check) another worker may be typing. A wait there
# would keep the lock from the worker waited for, so it is refused as a wait that would close a cycle is, and the
# build is typed again by one worker (before, the build stopped: "a wait on a cell under the loader's lock").
# part_products <name> <dir> "<products' sources>" "<sources built again>": the first sources of <dir> built to
# products at one worker, then the second built again into and over a copy of that directory at one worker: the
# exit, the text and the directory every part build of the scenario is held to, the same command into the same path.
part_products() {
  local name=$1 dir=$2 f first=()
  part_whole=$work/$name.products part_own=$work/$name.own part_one=$work/$name.own.one part_kept=0
  part=(compiler check --products "$part_own" --sourceroot "$dir" --classpath "$part_own")
  for f in $3; do first+=("$dir/$f.scala"); done
  for f in $4; do part+=("$dir/$f.scala"); done
  rm -rf "${part_whole:?}" "${part_own:?}" "${part_one:?}"
  timeout 120 "$TEQ" compiler check --products "$part_whole" --sourceroot "$dir" "${first[@]}" --threads 1 > "$work/$name.products.out" 2>&1 || return 1
  cp -r "$part_whole" "$part_own"
  timeout 120 "$TEQ" "${part[@]}" --threads 1 > "$work/$name.one" 2>&1
  part_exit=$?
  mv "$part_own" "$part_one"
}
# part_build <name> <workers> <VAR=value...>: one part build at the count, with the variables and the trace, into a
# fresh copy of the products, its text in $work/<name>.traced. It fails unless its exit, its text without the
# trace's lines and the directory it leaves are one worker's: what differs is in $part_differs, and the first three
# such builds' directories and texts are kept beside the scenario's files ($work/<name>.unequal.<n>).
part_build() {
  local name=$1 t=$2 code
  shift 2
  rm -rf "${part_own:?}"
  cp -r "$part_whole" "$part_own"
  env TEQ_SERIAL_TRACE=1 "$@" timeout 120 "$TEQ" "${part[@]}" --threads "$t" > "$work/$name.traced" 2>&1
  code=$?
  untraced "$work/$name.traced" > "$work/$name.shaken"
  part_differs=""
  if [ $code != "$part_exit" ]; then
    part_differs="exit $code, one worker's $part_exit: $(grep -m1 -E 'error|panicked' "$work/$name.traced" | cut -c1-80)"
  elif ! cmp -s "$work/$name.one" "$work/$name.shaken"; then
    part_differs="another text: $(diff "$work/$name.one" "$work/$name.shaken" | grep -m1 '^[<>]' | cut -c1-80)"
  elif ! diff -r "$part_one" "$part_own" > "$work/$name.diff" 2>&1; then
    part_differs="another directory: $(head -1 "$work/$name.diff" | cut -c1-80)"
  else
    return 0
  fi
  part_kept=$((part_kept + 1))
  if [ $part_kept -le 3 ]; then
    cp -r "$part_own" "$work/$name.unequal.$part_kept"
    cp "$work/$name.traced" "$work/$name.unequal.$part_kept.text"
  fi
  return 1
}
# part_as_one <name> <dir> <least> "<products' sources>" "<sources built again>" [refused]: one worker accepts the
# part build (with the word, refuses it), and under the seeds 1 to PART_SEEDS of the shaker at eight and at sixteen
# workers it is each time one worker's; how many of those builds a wait under the lock gave to one worker is
# printed, and is <least> at least: a scenario that only compares passes without one such wait, so those in which
# the wait is frequent say that there was one.
PART_SEEDS=${PART_SEEDS:-20}
part_as_one() {
  local name=$1 dir=$2 least=$3 s t differ="" gave=0 runs=0 want=0
  [ "$6" = refused ] && want=1
  if ! part_products "$name" "$dir" "$4" "$5"; then
    bad "$name: the products' build failed: $(head -1 "$work/$name.products.out" | cut -c1-120)"
    return
  fi
  if [ "$part_exit" != $want ]; then
    bad "$name: one worker's part build exits $part_exit, not $want: $(head -1 "$work/$name.one" | cut -c1-120)"
    return
  fi
  for s in $(seq 1 "$PART_SEEDS"); do
    for t in 8 16; do
      part_build "$name" $t TEQ_SHAKE=$s || differ="$differ $t workers under TEQ_SHAKE=$s ($part_differs);"
      runs=$((runs + 1))
      at_the_lock "$work/$name.traced" && gave=$((gave + 1))
    done
  done
  echo "workers: $name: a wait under the loader's lock gave $gave of $runs part builds to one worker"
  [ -z "$differ" ] && ok || bad "$name: the part build is not one worker's at$differ"
  [ "$least" = 0 ] && return
  [ $gave -ge "$least" ] && ok || bad "${name}_gave_way: a wait under the loader's lock gave $gave of $runs part builds to one worker, fewer than $least"
}
# padded <fixture> [declared]: the fixture's sources copied to $work/<fixture>.src with its two large ones written
# beside them (tests/support/padded_part.py); the directory's name.
padded() {
  local src=$work/$1.src
  rm -rf "${src:?}"
  mkdir -p "$src"
  cp tests/workers/$1/*.scala "$src/"
  python3 tests/support/padded_part.py "$src" $2
  echo "$src"
}
# What the products name of the sources built again, by what holds the lock when it is asked for (the three
# sources are Stock, Counter and Use, the products all three's and Stock and Use built again, but where said).
# A class's parent on a path through a val, read as the class is completed: `class Sub extends Stock.api.Request`.
part_as_one partial_rebuild_parent_through_val tests/workers/partial_rebuild_parent_through_val 0 "Stock Counter Use" "Stock Use"
# A method's parameter and result on such a path, read as its signature is: `def make(n: Int): Stock.api.Request`.
part_as_one partial_rebuild_member_type_through_val tests/workers/partial_rebuild_member_type_through_val 0 "Stock Counter Use" "Stock Use"
# An alias's right-hand side: `type Key = Stock.api.Request`.
part_as_one partial_rebuild_alias_through_val tests/workers/partial_rebuild_alias_through_val 0 "Stock Counter Use" "Stock Use"
# A type parameter's bound: `class Box[T <: Stock.api.Request]`.
part_as_one partial_rebuild_bound_through_val tests/workers/partial_rebuild_bound_through_val 0 "Stock Counter Use" "Stock Use"
# A transparent inline method's body that calls a method of the sources built again with a using clause, read as
# the products' class is converted for the call.
part_as_one partial_rebuild_inline_using tests/workers/partial_rebuild_inline_using 0 "Stock Counter Use" "Stock Use"
# Overloads on the singleton types of two vals, compared as the class is named.
part_as_one partial_rebuild_overloads_on_singleton tests/workers/partial_rebuild_overloads_on_singleton 0 "Stock Counter Use" "Stock Use"
# An object of the products that extends a trait of the sources built again: the trait's members, merged into the
# object's as its inherited alternatives are.
part_as_one partial_rebuild_class_of_rebuilt_trait tests/workers/partial_rebuild_class_of_rebuilt_trait 0 "Stock Counter Use" "Stock Use"
# A macro of the products whose implementation calls a method of the sources built again: the method's inferred
# result, asked for as the implementation's body is read for the macro's run. Such a wait is frequent in this
# scenario and in the next two, whose holder asks for more than a hundred signatures: the three say that at least
# one of their builds had one.
part_as_one partial_rebuild_macro_calls_rebuilt tests/workers/partial_rebuild_macro_calls_rebuilt 1 "Stock Counter" "Stock Use"
# The same from the initialiser of the val a products class's parent is on the path of: the thread that completes
# the class types the initialiser under the lock, the macro runs there, and the checks of the classes its run
# reaches are another worker's.
part_as_one partial_rebuild_macro_in_initialiser "$(padded partial_rebuild_macro_in_initialiser declared)" 1 "Stock Helper Counter Rack" "Stock Helper Use"
# The initialiser calls 120 methods of another source built again, their results inferred: the lock's holder types
# the program on the way, and asks for signatures the workers are inferring.
part_as_one partial_rebuild_initialiser_reads_files "$(padded partial_rebuild_initialiser_reads_files)" 1 "Stock Helper Counter" "Stock Helper Use"
# The part build one worker refuses (`def wrong: String = Stock.seed`): every schedule refuses it with one
# worker's text.
part_as_one partial_rebuild_refused_use tests/workers/partial_rebuild_refused_use 0 "Stock Counter" "Stock Use" refused

# After a refused wait the lock's holder goes on as after a recursion, to the end of an attempt nothing of which
# stands. A schedule puts it there at the reads where another worker happens to hold the signature; with
# `TEQ_REFUSE_READ=<k>` (src/shake.rs) the k-th read of a program's signature under the lock is refused whatever
# the schedule, so that the path after each read named is walked in every run of the suite. How many such reads a
# build makes before it is given to one worker is its schedule's: the first wait under the lock hands it over, and a
# traced build says how many it counted, given to one worker or typed in parallel to its end. In
# partial_rebuild_macro_in_initialiser the hand-over comes at read 774, a read of Helper's signature, where the worker
# typing Helper (a source built again) has not finished it, else at read 2,728: fewer CPUs and a shared host make 774
# likelier (the gate's machines meet it in every build), so a read past it is not reached there. So each k is built
# up to five times, each held to one worker's, stopping at the first that refuses it, and tests/support/refused_reads.py
# judges the records: the property (a refused read reads as one worker's build) at every k a build reaches; a k past
# every build's count said, with the counts, and no failure; red where a build is not one worker's, a refused read is
# not typed again, a build counted k or more reads and refused none of them, five builds said no count, or no k was
# reached in any build. Each k's line says how many of its builds reached it.
# refused_reads_as_one <name> <dir> "<products' sources>" "<sources built again>" <k...>: one worker accepts the
# part build, and the part builds at two workers with each k-th such read refused are judged as above.
REFUSED_READ_BUILDS=5
refused_reads_as_one() {
  local name=$1_refused dir=$2 k n counted refused again one records code
  if ! part_products "$name" "$dir" "$3" "$4"; then
    bad "$name: the products' build failed: $(head -1 "$work/$name.products.out" | cut -c1-120)"
    return
  fi
  if [ "$part_exit" != 0 ]; then
    bad "$name: one worker's part build exits $part_exit: $(head -1 "$work/$name.one" | cut -c1-120)"
    return
  fi
  shift 4
  records=$work/$name.records
  : > "$records"
  : > "$work/$name.differs"
  for k in "$@"; do
    for n in $(seq 1 $REFUSED_READ_BUILDS); do
      one=yes
      part_build "$name" 2 TEQ_REFUSE_READ=$k || { one=no; echo "read $k, build $n: $part_differs" >> "$work/$name.differs"; }
      refused=no
      grep -q "^teq: a read under the loader's lock refused: read $k, " "$work/$name.traced" && refused=yes
      again=no
      grep -q "^teq: typed again by one worker: " "$work/$name.traced" && again=yes
      counted=$(sed -n "s/^teq: reads under the loader's lock counted: //p" "$work/$name.traced" | head -1)
      [[ $counted =~ ^[0-9]+$ ]] || counted=none
      printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$name" "$k" "$n" "$refused" "$counted" "$again" "$one" >> "$records"
      # the k's builds end at the first that refuses it, is not one worker's, or counted it and refused none
      [ $refused = yes ] || [ $one = no ] || { [ "$counted" != none ] && [ "$counted" -ge "$k" ]; } && break
    done
  done
  python3 tests/support/refused_reads.py "$records" > "$work/$name.judged" 2>&1
  code=$?
  sed -n 's/^\(read \|not reached \)/workers: &/p' "$work/$name.judged"
  if [ $code = 0 ]; then
    ok
  else
    bad "$name: $(grep -m1 '^red ' "$work/$name.judged" | cut -c1-300)$([ -s "$work/$name.differs" ] && echo " ($(head -1 "$work/$name.differs" | cut -c1-120))")"
  fi
}
refused_reads_as_one partial_rebuild_initialiser_reads_files "$work/partial_rebuild_initialiser_reads_files.src" "Stock Helper Counter" "Stock Helper Use" 1 2 3 5 8 13 21 34 55 89 144 233 377 610 987
refused_reads_as_one partial_rebuild_macro_in_initialiser "$work/partial_rebuild_macro_in_initialiser.src" "Stock Helper Counter Rack" "Stock Helper Use" 1 2 3 5 8 13 21 34 55 89 144 233 377 610 987
refused_reads_as_one partial_rebuild_member_type_through_val tests/workers/partial_rebuild_member_type_through_val "Stock Counter Use" "Stock Use" 1 2 3

# An assignment operator's first try that is dropped gives back what it advanced (the count of the classes made
# at a position, which names the next one; the numbers of the JVM's lazy fields): the class the assignment form
# makes has one name whether a kept answer of the worker's spared the try or not, so the files are one worker's
# at every count, on JavaScript and on the JVM, and those under the memo's check (TEQ_CHECK_OPMEMO=1: every
# kept answer's try typed again and dropped) are the files without it.
same_build assign_op_dropped_count 3 tests/workers/assign_op_dropped_count
one_jar assign_op_dropped_count "29 4" 3
TEQ_CHECK_OPMEMO=1 timeout 120 "$TEQ" compiler build tests/workers/assign_op_dropped_count --threads 1 -o "$work/assign_op_dropped_count.checked" > /dev/null 2>&1
if diff -rq "$work/assign_op_dropped_count.one" "$work/assign_op_dropped_count.checked" > /dev/null 2>&1; then
  ok
else
  bad "assign_op_dropped_count_checked: the files under the memo's check are not the files without it"
fi
# The same of the JVM's jars, and of a lazy val of an object nested in a class a dropped try made (the object is
# owned by the dropped class and carries no mark of its own): one jar at every count and under the check.
one_jar assign_op_dropped_nested_lazy 3 3
for dropped in assign_op_dropped_count assign_op_dropped_nested_lazy; do
  jars_of tests/workers/$dropped jvm
  TEQ_CHECK_OPMEMO=1 timeout 120 "$TEQ" compiler build tests/workers/$dropped --target jvm --classpath "$JARS_CP" --threads 1 -o "$work/$dropped.checked.jar" > /dev/null 2>&1
  if cmp -s "$work/$dropped.one.jar" "$work/$dropped.checked.jar"; then
    ok
  else
    bad "${dropped}_checked_jar: the jar under the memo's check is not the jar without it"
  fi
done

echo "workers: $pass passed, $fail failed, $known known$([ $skipped = 0 ] || echo ", $skipped not run")"
pending_fails_end $fail $pass
