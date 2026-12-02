#!/usr/bin/env bash
# The memory of a resident session: `teq compiler watch` kept open over edits (tests/watch-memory/driver.mjs),
# its memory sampled after every build, against the budgets of tests/watch-memory/budgets.txt.
# The sessions: the split JavaScript build, the resident check and the JVM build over the core
# corpus (bench/gen.py, 51 files of 22 modules), each under body edits alone (`body`), with a
# definition added every tenth edit (`tenth`) and under the edits of a day (`day`: body edits, a
# text saved twice, a type error, parse errors with and without new names, their fixes, a
# definition added under a new name, its signature changed, the definition and a file added and
# removed); the development loop's shape, `--split --module-per-file --hot`, under the day's
# edits, and under full builds alone (`full`: a signature changed with every edit, half as many
# edits as the others, which is what a `dev` session grows by where it grows); the resident
# check with the navigation index (`--check --index`), asked its queries
# between the builds, and asked besides the references of a std definition, which demand every std
# file (`index-std-day`); the language server (`teq lsp`) over the corpus as a workspace, the
# edits the texts of open documents, its own process and its child measured each; and the
# frontend of the application corpus (bench/app) in the loop's shape, under the day's edits
# and under full builds alone, and under `--check`, its edits going round files that expand
# macros as well, its catalogue of class names declared to hold cacheable state as the
# application's is, left out without its jars in the coursier cache; and a JVM session over the
# core corpus started as a build tool starts one, its arguments in an argument file whose class
# path is one line of more than 32 KB (`LONGCP`: 600 empty directories), under full builds at one
# worker and at eight (`cp-jvm-full@1`, `@8`), which passes only when it mapped its requests over
# 32 KB and keeps no mapping at idle (WATCH_MEMORY_MAPS, the driver's).
#
# The parallel typer's rows: a session without a count and `@1` type
# with one worker (`TEQ_SESSION_WORKERS=1`), the count their budgets were recorded at; a session
# named `<session>@<n>` types its first and every full build with n workers through the merge, its
# retypes one worker's (`TEQ_SESSION_WORKERS`, which the language server's child inherits), and
# passes only when each of those builds logged its n workers joined (`TEQ_SESSION_WORKERS_LOG`, the
# driver's check): the application's frontend under full builds and under the day's edits with
# `--check`, and the language server, at 2, 8 and 16 workers, and its full builds at 12, judged as
# the others are; and
# `frontend-hot-full@auto` at the automatic count, which passes only when every full build logged
# the one count of two or more it chose, held to the budget of `@<that count>` (on both platforms
# the cap's, 8). A build whose only errors are
# master's race of several workers (`MirroredElemLabels` rejected at an inline `derived`)
# counts as its edit's answer and is printed with the row, as known. A peak row,
# `peak-<corpus>@<w>`, is a fresh process's full build of the application's frontend or the core
# corpus with `--check`, no edit made, its peak through the typing and the merge (the physical
# footprint's lifetime peak on macOS, the resident size's high-water mark on Linux): `@1` the
# plain build, `@fork` one worker through the fork, `@8`, `@12` and `@16` workers; its ceiling is in
# MB, or at 8, 12 and 16 the parallel typer's memory aim as a ratio of the same run's plain
# build (twice, 2.5 times, provisional while the cap stays 8, and three times), where the recording
# measured it to hold. The fix rows, `peak-fix-frontend@<w>`, are a fresh `teq compiler fix --check`'s peak over the
# frontend with the shipped rules, its typing and its rules over w workers (`--threads`, both counts), both phases: a
# one-shot process the driver does not run, measured by the child's `ru_maxrss` (the resident size's high-water mark,
# `VmHWM`), their rows Linux's alone (`only`), `@8` and `@16` held as ratios of `@1`.
# Selecting a ratio row runs its baseline too.
#
# The memory is the physical footprint on macOS and, on Linux, every mapping's anonymous pages, a
# shared writable mapping's resident pages and the swap of all (Anonymous+SharedWritable+Swap), every
# process's: the rest of a process's resident size is the binary's own file pages, which follow
# the filesystem the binary is on and not the revision (the driver's header; the resident size and
# those pages are printed beside it). A peak on Linux, the resident size's high-water mark, carries
# them: a peak's row names the filesystem it was recorded at (`placement`), a ratio row its
# baseline's, and a peak session whose binary is on another kind fails before it starts, naming
# both, while the other sessions run (judge.py's `accepts`, by PLACEMENT, the binary's
# filesystem read here). The two-placements plant (`placements`, below) holds the metric to that:
# one binary copied fresh to a tmpfs and to a filesystem of another kind, a resident check over
# forty body edits run from each in turn, twice, whose larger memory at the end of each has to
# agree within judge.py's PLACEMENT_BOUND_MB, run again once after the load falls where it does
# not; skipped by name where the machine has no such two places, and on macOS,
# whose footprint counts no clean file page. A budget holds two numbers per session and platform
# in the metric its row names: the growth per edit (least squares over the samples once the
# session is warm) and the memory at the end. A session fails when its memory at the end is more
# than TOLERANCE percent (default 15) over its budget, when its growth is more than GROWTH_SLACK KB
# per edit (default 1500) and more than TOLERANCE percent over its budget, when it has no budget,
# and when its line's metric is not its row's. A session that fails its budget runs again alone,
# no other session of the suite running and the machine's load fallen first where it falls
# (WATCH_MEMORY_QUIET_LOAD, WATCH_MEMORY_QUIET_SECONDS, below the sessions' list), and is judged by
# that run, the first failure printed; and one run of the suite at a time holds the machine
# (WATCH_MEMORY_LOCK, there too). The tolerances are what four runs of the
# suite spread over on the reference machine, which recorded the budgets: the memory at the end by 1 to 10%
# of a session's, the growth over forty edits by up to 1,030 KB per edit in the sessions that
# emit, whose arrays of a build are mapped and unmapped around the samples. The allocator this
# suite was written against grew the split sessions by 20 to 25 MB per edit and the others, with
# full builds, by 3.6 to 7 MB. WATCH_MEMORY_RECORD=1 rewrites the budgets of the sessions it
# runs on this platform and keeps the others; WATCH_MEMORY_RECORD=max raises a session's budget
# to the run's numbers where they are larger, which the rows at 2, 8 and 16 workers took from
# eight runs: a parallel full build's footprint moves with its workers' mappings, and their growth
# over twenty edits spread from 0.5 to 6.9 MB per edit with the live heap flat (a worker's heap left
# behind each build was 8 MB per worker, 64 MB per edit at eight). RECORD=max raises only inside
# one recording: a RECORD=1 run leaves a mark, out/watch-memory-recording (the platform, the
# binary's placement and version, the sessions it ran), a judging run removes it, and a RECORD=max
# of any session the mark's RECORD=1 did not run, by another binary, at another placement or with
# no mark, records nothing and starts no session (judge.py's `recording`). WATCH_MEMORY_EDITS sets the edits per session (default 40; 3000 is the long run; a session
# of full builds runs half of them). A session is judged by its own count
# (tests/watch-memory/judge.py): at the count its budget was recorded at its memory at the end
# is held to the budget; at 200 edits and more to the memory after its hundredth edit, which
# it may exceed by WATCH_MEMORY_FACTOR (default 1.5); any other count is refused before a
# session starts, since nothing would hold its memory at the end. A session's time is bounded
# by its edits. A session whose budget the reference machine recorded on its platform alone is
# declared so beside its row (an `only` line, judge.py's header) and is not run on another
# platform, which says so: `index-std-day`, recorded on Linux. WATCH_MEMORY_ONLY limits the
# sessions (a space-separated list), WATCH_MEMORY_JOBS the sessions running at once (default 4).
#
# The budgets are a gate against a regression and no proof of a bound: a growth of 1,000 KB
# per edit passes a budget of forty edits. The proof is the long run, whose factor holds the
# memory after 3,000 edits to the memory after the first hundred.
#
# What the numbers cannot see: memory the session freed and the system's allocator has not
# given back is counted as the session's (its 4 MB chunks, which it never returns, and on Windows
# its requests over 32 KB, which it does not map itself); a leak under the slack per edit passes
# the short run and shows in the long one, as memory at the end against the hundredth edit's.
cd "$(dirname "$0")/.."
TEQ=${TEQ:-./target/release/teq}
TEQ=$(cd "$(dirname "$TEQ")" && pwd)/$(basename "$TEQ")
. tests/support/jars.sh
edits=${WATCH_MEMORY_EDITS:-40}
jobs=${WATCH_MEMORY_JOBS:-4}
budgets=tests/watch-memory/budgets.txt
platform=$(uname -s)-$(uname -m)
work=$(mktemp -d)
# The plant's copies of the binary, outside the work directory (`placements`).
place_dirs=()
trap 'rm -rf "$work" "${place_dirs[@]}"' EXIT
# The filesystem a path is on, one word (`stat -f -c %T`, its last newlines dropped and every other white space
# character made `_`; `unread` where stat answers nothing), as the driver spells a binary's `placement`.
fs_of() {
  local t
  t=$(stat -f -c %T "$1" 2> /dev/null)
  t=${t//[[:space:]]/_}
  echo "${t:-unread}"
}
placement=""
[ "$(uname -s)" = Linux ] && placement=$(fs_of "$TEQ")
version=$("$TEQ" --version)
# A recording's mark (judge.py's `recording`): left by RECORD=1, read by RECORD=max, removed by a judging run as the
# run starts, before anything else, whatever its own end.
mark=$PWD/out/watch-memory-recording
[ -n "$WATCH_MEMORY_RECORD" ] || rm -f "$mark"
# One run of the suite at a time on the machine, from its start: a second run, of another gate or by hand, waits
# for the first to end (an exclusive lock on WATCH_MEMORY_LOCK, by default /tmp/teq-watch-memory.lock, which the
# sessions do not inherit), at most WATCH_MEMORY_LOCK_SECONDS (default 900), and then a judging run runs beside it and
# says so, while a recording (RECORD=1 or max) records nothing: a recording runs alone.
lock=${WATCH_MEMORY_LOCK:-/tmp/teq-watch-memory.lock}
if exec 9>> "$lock"; then
  python3 -c '
import fcntl, sys, time
end = time.time() + float(sys.argv[1])
while True:
    try:
        fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
        sys.exit(0)
    except BlockingIOError:
        if time.time() > end:
            sys.exit(1)
        time.sleep(1)' "${WATCH_MEMORY_LOCK_SECONDS:-900}" ||
    if [ -n "$WATCH_MEMORY_RECORD" ]; then
      echo "watch-memory: nothing recorded: another run of the suite held $lock for ${WATCH_MEMORY_LOCK_SECONDS:-900} s, and a recording runs alone"
      exit 1
    else
      echo "watch-memory: another run of the suite held $lock for ${WATCH_MEMORY_LOCK_SECONDS:-900} s; running beside it"
    fi
else
  if [ -n "$WATCH_MEMORY_RECORD" ]; then
    echo "watch-memory: nothing recorded: no lock at $lock, and a recording runs alone"
    exit 1
  fi
  echo "watch-memory: no lock at $lock; running beside any other run of the suite"
fi
# RECORD=max raises only inside a recording: its mark is read under the lock, which this run holds to its end, so a
# judging run that removed it while this one waited leaves nothing to raise; the sessions it names are held to the
# mark's again once chosen.
if [ "$WATCH_MEMORY_RECORD" = max ] && ! why=$(PLATFORM=$platform PLACEMENT=$placement TEQ_VERSION=$version python3 tests/watch-memory/judge.py recording raise "$mark"); then
  echo "watch-memory: nothing recorded, RECORD=max raises only inside one recording begun by RECORD=1 ($mark): $why"
  exit 1
fi

timeout 60 python3 bench/gen.py "$work/core" 51 22 > /dev/null || { echo "FAIL the core corpus"; exit 1; }
cp=""
for name in scala-library cats-kernel cats-core sourcecode; do
  path=$(jar_of "$name")
  [ -e "$path" ] || cp=missing
  [ "$cp" = missing ] || cp="$cp:$path"
done
cp=${cp#:}
if [ "$cp" != missing ]; then
  timeout 120 python3 bench/app/gen.py "$work/app" > /dev/null || { echo "FAIL the application corpus"; exit 1; }
fi

export BUDGETS=$budgets PLATFORM=$platform PLACEMENT=$placement RECORD=$WATCH_MEMORY_RECORD TOLERANCE=${TOLERANCE:-15} GROWTH_SLACK=${GROWTH_SLACK:-1500} FACTOR=${WATCH_MEMORY_FACTOR:-1.5}
pass=0
fail=0
# The judge first: whether it fails what it has to.
if judged=$(python3 tests/watch-memory/judge.py self-test); then pass=$((pass + 1)); else
  echo "$judged"
  fail=$((fail + 1))
fi

# The shipped rules with DisableSyntax's settings on, the configuration of the fix peaks (`fixpeak`).
fix_conf='rules = [DisableSyntax, CatsImplicitsImport, TypelevelAs, EmptyCollectionsUnified, NoUnusedImports]
DisableSyntax.keywords = [implicit, lazy]
DisableSyntax.noVars = true
DisableSyntax.noNulls = true
DisableSyntax.noReturns = true
DisableSyntax.noWhileLoops = true
DisableSyntax.noAsInstanceOf = true
DisableSyntax.noIsInstanceOf = true
DisableSyntax.noSemicolons = true
DisableSyntax.noUniversalEquality = true
DisableSyntax.noDefaultArgs = true
lint.error.includes = ".*"'

# The sessions: name, workload, corpus and the watch arguments, SRC and OUT standing for the
# session's copy of the corpus and its output directory.
sessions=()
session() { sessions+=("$*"); }
for workload in body tenth day; do
  session split-$workload $workload core SRC --split OUT
  session check-$workload $workload core --check SRC
  session jvm-$workload $workload core SRC --target jvm -o OUT
done
session hot-day day core SRC --split OUT --module-per-file bench --hot
for n in 1 8; do
  session cp-jvm-full@$n full core SRC --target jvm -o OUT --classpath LONGCP
done
session hot-full full core SRC --split OUT --module-per-file bench --hot
session index-day day core --check --index SRC
session index-std-day day core --check --index SRC
session lsp-day day core lsp SRC
session frontend-hot-day day app SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog --split OUT --module-per-file meridian.frontend --hot
session frontend-hot-full full app SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog --split OUT --module-per-file meridian.frontend --hot
session frontend-check-day day app --check SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog
session frontend-hot-full@auto full app SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog --split OUT --module-per-file meridian.frontend --hot
for n in 2 8 16; do
  session frontend-hot-full@$n full app SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog --split OUT --module-per-file meridian.frontend --hot
  session frontend-check-day@$n day app --check SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog
  session lsp-day@$n day core lsp SRC
done
session frontend-hot-full@12 full app SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog --split OUT --module-per-file meridian.frontend --hot
for w in 1 fork 8 12 16; do
  session peak-frontend@$w peak app --check SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog
  session peak-core@$w peak core --check SRC
done
# `teq fix`'s peak (fix-speed's table, row 3.6): a fresh `teq compiler fix --check` over the application corpus's
# frontend with every shipped rule (`fix_conf`, below), its typing and its rules over 1, 4, 8 and 16 workers (`--threads`).
for w in 1 4 8 16; do
  session peak-fix-frontend@$w fixpeak app SRC/shared SRC/frontend --classpath "$cp" --cacheable-state meridian.web.css.Catalog --threads $w
done

# The edits of a session and the seconds it may take: a build of the frontend that is full
# takes eight seconds with an unoptimised binary.
edits_of() {
  case $1 in
    full) echo $((edits / 2)) ;;
    peak | fixpeak) echo 0 ;;
    *) echo "$edits" ;;
  esac
}
# The settings a session's name asks for: its workers, and the log their joins are checked by. A
# session without a count and `@1` type with one worker, the count of their budgets.
settings_of() {
  case $1 in
    *@fork) echo "TEQ_FORK=1 TEQ_SESSION_WORKERS=1 TEQ_SESSION_WORKERS_LOG=$2/workers.log" ;;
    *@auto) echo "WATCH_MEMORY_WORKERS=auto TEQ_SESSION_WORKERS_LOG=$2/workers.log" ;;
    *@1) echo "TEQ_SESSION_WORKERS=1" ;;
    *@*) echo "TEQ_SESSION_WORKERS=${1##*@} TEQ_SESSION_WORKERS_LOG=$2/workers.log" ;;
    *) echo "TEQ_SESSION_WORKERS=1" ;;
  esac
}
# What a session's name asks for besides: `-std-` the references of a std definition, which demand
# every std file, its documents written under the session's own cache.
extra_of() {
  case $1 in
    *-std-*) echo "WATCH_MEMORY_STD=1 TEQ_CACHE_DIR=$2/cache" ;;
    cp-*) echo "WATCH_MEMORY_ARGS_FILE=$2/session.args WATCH_MEMORY_MAPS=1" ;;
  esac
}
# A ratio row's baseline runs with it.
only=$WATCH_MEMORY_ONLY
for name in $WATCH_MEMORY_ONLY; do
  base=$(python3 tests/watch-memory/judge.py baseline "$name")
  [ -n "$base" ] && [[ " $only " != *" $base "* ]] && only="$only $base"
done
seconds_of() {
  local each=2
  [ "$2" = app ] && each=4
  [ "$1" = full ] && each=$((each * 3))
  local bound=$((60 + $3 * each))
  [ $bound -lt 300 ] && bound=300
  echo $bound
}
chosen=()
refused=0
for line in "${sessions[@]}"; do
  set -- $line
  if [ -n "$only" ] && [[ " $only " != *" $1 "* ]]; then continue; fi
  if [ "$3" = app ] && [ "$cp" = missing ]; then continue; fi
  why=$(python3 tests/watch-memory/judge.py accepts "$1" "$(edits_of "$2")")
  case $? in
    0) ;;
    2)
      # By design, not for want of anything the machine should hold: the gate allows the line.
      echo "skipped (a budget of one platform): $why"
      continue
      ;;
    3)
      # A peak whose binary is on another filesystem than its row's: it fails here, naming both, and the other
      # sessions run.
      echo "FAIL $why"
      refused=$((refused + 1))
      continue
      ;;
    *)
      echo "FAIL $why"
      fail=$((fail + 1))
      continue
      ;;
  esac
  chosen+=("$line")
done
if [ $fail -gt 0 ]; then
  echo "$pass passed, $((fail + refused)) failed (no session started)"
  exit 1
fi
fail=$refused
chosen_names=()
for line in "${chosen[@]}"; do
  chosen_names+=("${line%% *}")
done
if [ "$WATCH_MEMORY_RECORD" = max ] && ! why=$(TEQ_VERSION=$version python3 tests/watch-memory/judge.py recording raise "$mark" "${chosen_names[@]}"); then
  echo "watch-memory: nothing recorded, RECORD=max raises only inside one recording begun by RECORD=1 ($mark): $why"
  exit 1
fi


# start <session> <directory>: the session started in the background, on a copy of its corpus under the
# directory, its line and its errors there.
start() {
  local dir=$2 name workload corpus count a roots args
  set -- $1
  name=$1 workload=$2 corpus=$3
  shift 3
  rm -rf "$dir"
  mkdir -p "$dir"
  cp -R "$work/$corpus" "$dir/src"
  roots=("$dir/src")
  args=()
  [ "$corpus" = app ] && roots=("$dir/src/frontend")
  for a in "$@"; do
    if [ "$a" = LONGCP ]; then
      local i entries=()
      for i in $(seq -w 1 600); do
        mkdir -p "$dir/cp/entry-$i-of-a-class-path-longer-than-a-small-block"
        entries+=("$dir/cp/entry-$i-of-a-class-path-longer-than-a-small-block")
      done
      a=$(IFS=:; echo "${entries[*]}")
    fi
    a=${a//SRC/$dir/src}
    args+=("${a//OUT/$dir/out}")
  done
  count=$(edits_of "$workload")
  if [ "$workload" = fixpeak ]; then
    # A one-shot process, which the driver (resident sessions alone) does not run: its peak resident size, the child's
    # `ru_maxrss` (the kernel's `VmHWM` on Linux, in KB, the binary's file pages included), written as the driver
    # writes a peak session's line, with the binary's filesystem (`placement`).
    printf '%s\n' "$fix_conf" > "$dir/fix.conf"
    env -u TEQ_THREADS -u TEQ_SESSION_WORKERS -u TEQ_FORK TEQ_NO_CACHE=1 timeout 600 python3 - "$name" "$TEQ" "$placement" "$dir/fix.conf" "${args[@]}" > "$dir/line" 2> "$dir/err" 9>&- <<'EOF' &
import resource, subprocess, sys, time
name, teq, placement, conf, args = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]
placed = f" placement {placement}" if placement else ""
start = time.time()
r = subprocess.run([teq, "compiler", "fix", *args, "--config", conf, "--check"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
ms = (time.time() - start) * 1000
if r.returncode not in (0, 1):
    sys.stderr.write(r.stderr.decode(errors="replace")[-2000:])
    sys.exit(1)
peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
print(f"{name} workload peak edits 0 metric VmHWM memory_first_mb {peak:.1f} memory_metric VmHWM peak_mb {peak:.1f}{placed} first_build_ms {ms:.1f}")
EOF
    return
  fi
  env -u TEQ_THREADS -u TEQ_SESSION_WORKERS -u TEQ_SESSION_THREADS -u TEQ_FORK -u TEQ_SESSION_WORKERS_LOG -u WATCH_MEMORY_WORKERS $(settings_of "$name" "$dir") $(extra_of "$name" "$dir") WATCH_MEMORY_WORKLOAD=$workload TEQ_NO_CACHE=1 timeout "$(seconds_of "$workload" "$corpus" "$count")" node tests/watch-memory/driver.mjs "$name" "$TEQ" "$count" "${roots[@]}" -- "${args[@]}" > "$dir/line" 2> "$dir/err" 9>&- &
}

running=0
names=()
for line in "${chosen[@]}"; do
  set -- $line
  names+=("$1")
  start "$line" "$work/$1"
  running=$((running + 1))
  if [ $running -ge "$jobs" ]; then
    wait
    running=0
  fi
done
wait

: > "$work/lines"
for name in "${names[@]}"; do
  if [ -s "$work/$name/line" ]; then
    cat "$work/$name/line" >> "$work/lines"
  else
    echo "FAIL $name: $(tail -2 "$work/$name/err" | tr '\n' ' ')"
    fail=$((fail + 1))
  fi
done

# A session that fails its budget runs again alone, nothing else of the suite running, and is judged by
# that run, its first failure printed: a parallel build's memory moves with the load beside it, which
# `frontend-hot-full@12` grows past its budget under (3.1 and 3.4 MB per edit where its builds took 1.35 s,
# against 0.3 to 1.2 MB at 0.82 to 0.87 s). So a run again first waits, at most WATCH_MEMORY_QUIET_SECONDS
# (default 120), for the machine's load over the last minute to fall under WATCH_MEMORY_QUIET_LOAD (default
# half its cores), and says what it waited and at what load it ran. A ratio row's baseline runs again with
# it. A recording runs nothing again.
quiet() {
  python3 - "${WATCH_MEMORY_QUIET_SECONDS:-120}" "${WATCH_MEMORY_QUIET_LOAD:-}" <<'EOF'
import os, sys, time
bound, limit = float(sys.argv[1]), float(sys.argv[2]) if sys.argv[2] else (os.cpu_count() or 2) / 2
start = time.time()
while os.getloadavg()[0] >= limit and time.time() - start < bound:
    time.sleep(5)
load = os.getloadavg()[0]
print(f"after {time.time() - start:.0f} s for the load to fall under {limit:g}, at {load:.1f}" + ("" if load < limit else ", over it"))
EOF
}
if [ -z "$WATCH_MEMORY_RECORD" ]; then
  again=""
  while IFS=$'\t' read -r name why; do
    [ -n "$name" ] || continue
    name=${name%-child}
    [[ "$again" == *" $name "* ]] || again="$again $name $(python3 tests/watch-memory/judge.py baseline "$name") "
    echo "watch-memory: $name runs again alone, after: $why"
  done <<< "$(python3 tests/watch-memory/judge.py failing "$work/lines")"
  for line in "${chosen[@]}"; do
    set -- $line
    name=$1
    [[ "$again" == *" $name "* ]] || continue
    echo "watch-memory: $name runs again $(quiet)"
    start "$line" "$work/$name.again"
    wait
    # The first run's lines go either way: a run again that gives none fails the session, and a
    # ratio row whose baseline it was is then held to no baseline, which fails it too.
    awk -v n="$name" '$1 != n && $1 != n "-child"' "$work/lines" > "$work/lines.kept"
    if [ -s "$work/$name.again/line" ]; then
      cat "$work/lines.kept" "$work/$name.again/line" > "$work/lines"
    else
      echo "FAIL $name, run again alone: $(tail -2 "$work/$name.again/err" | tr '\n' ' ')"
      mv "$work/lines.kept" "$work/lines"
      fail=$((fail + 1))
    fi
  done
fi
# The two-placements plant (judge.py placements): one binary copied fresh to a tmpfs and to a filesystem of another
# kind (the worktree's out/, or the user's cache directory), a resident check over the core corpus's forty body edits
# run from each in turn, twice (A B A B), once the suite's sessions and their runs again have ended. Each placement's
# larger end agrees with the other's within the judge's bound; their resident size, which counts the binary's own
# pages, ended 10.1 to 13.7 MB apart on a zfs (1 Dec, 22 pairs). A session's end dips under load, so a plant that fails
# runs again once, as a session past its budget does: after the load falls (quiet), judged by that run.
placements() {
  local tmpfs="" disk="" d f round
  for d in /dev/shm /tmp ${TMPDIR:+"$TMPDIR"}; do
    if [ -d "$d" ] && [ -w "$d" ] && [ "$(fs_of "$d")" = tmpfs ]; then tmpfs=$d; break; fi
  done
  for d in "$PWD/out" "${XDG_CACHE_HOME:-$HOME/.cache}"; do
    mkdir -p "$d" 2> /dev/null
    f=$(fs_of "$d")
    if [ -d "$d" ] && [ -w "$d" ] && [ "$f" != tmpfs ] && [ "$f" != unread ]; then disk=$d; break; fi
  done
  if [ -z "$tmpfs" ] || [ -z "$disk" ]; then
    echo "skipped (no two placements here): the two-placements plant, a tmpfs ${tmpfs:-not found} and a filesystem of another kind ${disk:-not found}"
    return 0
  fi
  place_dirs=()
  for d in "$tmpfs" "$disk"; do
    d=$(mktemp -d "$d/teq-placement.XXXXXX") || return 1
    place_dirs+=("$d")
    cp "$TEQ" "$d/teq" || return 1
  done
  : > "$work/placements"
  for round in 1 2; do
    for d in "${place_dirs[@]}"; do
      rm -rf "${work:?}/placement-src"
      cp -R "$work/core" "$work/placement-src"
      env -u TEQ_THREADS -u TEQ_SESSION_WORKERS -u TEQ_SESSION_THREADS -u TEQ_FORK -u TEQ_SESSION_WORKERS_LOG -u WATCH_MEMORY_WORKERS TEQ_SESSION_WORKERS=1 WATCH_MEMORY_WORKLOAD=body TEQ_NO_CACHE=1 \
        timeout 300 node tests/watch-memory/driver.mjs "placement-$(fs_of "$d")" "$d/teq" 40 "$work/placement-src" -- --check "$work/placement-src" >> "$work/placements" 2> "$work/placements.err" 9>&- ||
        { echo "FAIL the two-placements plant's session from $d: $(tail -2 "$work/placements.err" | tr '\n' ' ')"; return 1; }
    done
  done
  rm -rf "${place_dirs[@]}"
  place_dirs=()
  python3 tests/watch-memory/judge.py placements "$work/placements"
}
if [ "$(uname -s)" = Linux ]; then
  placements > "$work/placements.out" 2>&1
  code=$?
  cat "$work/placements.out"
  if [ $code != 0 ] && ! grep -q '^FAIL the two-placements plant.s session' "$work/placements.out"; then
    echo "watch-memory: the two-placements plant runs again $(quiet)"
    placements > "$work/placements.out" 2>&1
    code=$?
    cat "$work/placements.out"
  fi
  if [ $code != 0 ]; then
    fail=$((fail + 1))
  elif ! grep -q '^skipped' "$work/placements.out"; then
    pass=$((pass + 1))
  fi
else
  echo "skipped (another system's): the two-placements plant is Linux's, whose resident size counts the binary's own file pages"
fi
# The measurement's own plants (Linux, the driver's smaps). A session that keeps 5 MB per build in each of two shared
# kinds, anonymous memory and a file written through its mapping (tests/watch-memory/allocating.py, which runs teq
# as its child), is seen growing by both, 10240 KB per edit, at least 9000 read; and with the Anonymous field missing
# from every smaps it reads (tests/watch-memory/without-field.mjs) the driver fails, naming the field, never measuring
# a zero.
measured() {
  local o=$work/measured grown
  mkdir -p "$o"
  printf 'object Main {\n  def main(args: Array[String]): Unit = println("hello")\n}\n' > "$o/Main.scala"
  ALLOCATING_TEQ=$TEQ ALLOCATING_KIND="shared file" ALLOCATING_MB=5 WATCH_MEMORY_WORKLOAD=body WATCH_MEMORY_STATS_EVERY=0 \
    timeout 120 node tests/watch-memory/driver.mjs check-body "$PWD/tests/watch-memory/allocating.py" 8 "$o/Main.scala" -- --check "$o/Main.scala" > "$o/grown.line" 2> "$o/grown.err" 9>&-
  grown=$(sed -n 's/.* growth_kb_per_edit \([0-9.]*\) .*/\1/p' "$o/grown.line")
  if [ -n "$grown" ] && python3 -c 'import sys; sys.exit(0 if float(sys.argv[1]) >= 9000 else 1)' "$grown"; then
    echo "the measurement's plant: 10 MB kept per build in shared memory and a shared file's pages read as $grown KB per edit"
  else
    echo "FAIL the measurement's plant: 10 MB kept per build in shared memory and a shared file's pages read as ${grown:-no growth} KB per edit: $(tail -2 "$o/grown.err" | tr '\n' ' ')"
    return 1
  fi
  NODE_OPTIONS="--import=$PWD/tests/watch-memory/without-field.mjs" ALLOCATING_TEQ=$TEQ ALLOCATING_KIND=private ALLOCATING_MB=5 WATCH_MEMORY_WORKLOAD=body WATCH_MEMORY_STATS_EVERY=0 \
    timeout 120 node tests/watch-memory/driver.mjs check-body "$PWD/tests/watch-memory/allocating.py" 8 "$o/Main.scala" -- --check "$o/Main.scala" > "$o/missing.line" 2> "$o/missing.err" 9>&-
  if [ $? != 0 ] && grep -q "holds no Anonymous: its memory in .* cannot be measured" "$o/missing.err" && [ ! -s "$o/missing.line" ]; then
    echo "the measurement's plant: a smaps without its Anonymous field fails the session by name"
  else
    echo "FAIL the measurement's plant: a smaps without its Anonymous field: $(cat "$o/missing.line") $(tail -2 "$o/missing.err" | tr '\n' ' ')"
    return 1
  fi
}
if [ "$(uname -s)" = Linux ]; then
  if measured; then pass=$((pass + 1)); else fail=$((fail + 1)); fi
else
  echo "skipped (another system's): the measurement's plant reads Linux's smaps"
fi
[ -n "$WATCH_MEMORY_KEEP" ] && cp "$work/lines" "$WATCH_MEMORY_KEEP"
FAILED=$fail PASSED=$pass TEQ_VERSION=$version python3 tests/watch-memory/judge.py lines "$work/lines"
code=$?
if [ -z "$WATCH_MEMORY_RECORD" ]; then
  rm -f "$mark"
elif [ "$WATCH_MEMORY_RECORD" != max ] && [ $code = 0 ]; then
  mkdir -p "$(dirname "$mark")"
  TEQ_VERSION=$version python3 tests/watch-memory/judge.py recording begin "$mark" "${chosen_names[@]}" || code=1
  echo "watch-memory: a recording begun, RECORD=max may raise these sessions until a judging run ($mark)"
fi
exit $code
