#!/usr/bin/env bash
# run.sh <handle> <project> -t <seconds> <command>: the command in the project's mirror on the machine, in an
# environment of the machine's own, as a login shell's: this machine's PATH, locale, temporary directory, coursier
# cache and JDK and the stand-ins' own variables, then the machine's env file; nothing else of the caller's (the
# variables a machine that holds a project's checkout exports, GATE_LILA_CHECKOUT and the like, among them). As the
# remote agent's, it exports to the command, and so to each of its descendants, REMOTE_CLAIM=<the handle> and
# REMOTE_RUN=<the handle>-<n>, n counted on the machine, one for each command.
. "$(dirname "$0")/common.sh"
m=$(machine_of "$1")
claimed "$m" "$1" || { echo "run: $1 holds no claim" >&2; exit 1; }
# The real script's argument contract (tests/gate-agent/contract.txt): -t optional, a whole number of seconds from 1 to
# 340 (300 by default), and an EMPTY command refused with its usage, exit 2; the arguments then set as the rest
# reads them.
handle=$1 proj=$2 t=300
shift 2
if [ "$1" = -t ]; then t=$2; shift 2; fi
case $t in ''|*[!0-9]*|0*) echo "run (stand-in): -t wants whole seconds, 1 to 340, here '$t'" >&2; exit 2 ;; esac
[ "$t" -le 340 ] || t=340
[ -n "$1" ] || { echo "usage: run.sh <agent>/<claim> <project> [-t seconds] '<command>'" >&2; exit 2; }
set -- "$handle" "$proj" -t "$t" "$1"
home=$GATE_AGENT_ROOT/machines/$m
mkdir -p "$home/rw/$2"
# each read of a shard's status stamped, in the order made (tests/gate-scripts.sh reads their spacing)
[ "$5" != 'cat out/gate/status 2> /dev/null' ] || date +%s >> "$home/polls"
if [ -n "$GATE_AGENT_STALE_DONE" ]; then
  dir=$home/rw/$2/out/compare
  if [ "$5" = 'cat out/compare/status 2> /dev/null' ]; then
    mapfile -t lines 2> /dev/null < "$dir/status" || exit 1
    [ "${#lines[@]}" -gt 0 ] || exit 0
    if [ "${lines[-1]}" = done ]; then
      now=$(date +%s)
      [ -f "$dir/done-seen" ] || echo "$now" > "$dir/done-seen"
      if [ $((now - $(cat "$dir/done-seen"))) -lt "$GATE_AGENT_STALE_DONE" ]; then unset 'lines[-1]'; fi
    fi
    [ "${#lines[@]}" -eq 0 ] || printf '%s\n' "${lines[@]}"
    exit 0
  elif [ -f "$dir/done-seen" ]; then
    echo "$5" >> "$dir/after-done"
  fi
fi
keep=()
for v in USER LOGNAME LANG LC_ALL TERM TMPDIR COURSIER_CACHE JAVA_HOME GATE_AGENT_ROOT GATE_AGENT_TEQ; do
  [ -z "${!v+x}" ] || keep+=("$v=${!v}")
done
n=$(flock "$home/runs.lock" bash -c 'n=$(($(cat "$1" 2> /dev/null || echo 0) + 1)); echo $n > "$1"; echo $n' - "$home/runs") || exit 1
cd "$home/rw/$2" && exec env -i "${keep[@]}" HOME="$home" PATH="$GATE_AGENT_ROOT/bin:$PATH" REMOTE_CLAIM="$1" REMOTE_RUN="$1-$n" \
  timeout "$4" bash -c "[ ! -f '$home/env' ] || . '$home/env'; $5"
