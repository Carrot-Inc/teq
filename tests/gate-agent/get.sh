#!/usr/bin/env bash
# get.sh <handle> <project> <path> <local path>: a file or a directory of the project's mirror copied here.
. "$(dirname "$0")/common.sh"
m=$(machine_of "$1")
claimed "$m" "$1" || { echo "get: $1 holds no claim" >&2; exit 1; }
# the real script's contract: both paths given; the remote one relative, of plain components, without a newline
[ -n "$3" ] && [ -n "$4" ] || { echo "usage: get.sh <agent>/<claim> <project> <remote path> <local path>" >&2; exit 2; }
case $3 in /*|*$'\n'*|*$'\r'*) echo "get (stand-in): an absolute remote path, or one with a line break: '$3'" >&2; exit 2 ;; esac
rest=$3/
while [ -n "$rest" ]; do
  c=${rest%%/*} rest=${rest#*/}
  case $c in ''|.|..) echo "get (stand-in): a remote path with an empty, . or .. part: '$3'" >&2; exit 2 ;; esac
done
# GATE_AGENT_WATCH_GET=<machine>:<file>:<seconds>: a fetch of that machine's out/gate (the gate's collection of a
# shard) takes that many seconds, and marks <machine>-dealt-in-collect in $GATE_AGENT_ROOT/marks if <file> appears
# meanwhile (the comparison dealt while the shard was still being collected)
if [ "${GATE_AGENT_WATCH_GET%%:*}" = "$m" ] && [ "$3" = out/gate ]; then
  w=${GATE_AGENT_WATCH_GET#*:}
  for i in $(seq 0 "${w##*:}"); do
    [ ! -e "${w%:*}" ] || { mkdir -p "$GATE_AGENT_ROOT/marks" && echo dealt > "$GATE_AGENT_ROOT/marks/$m-dealt-in-collect"; break; }
    sleep 1
  done
fi
src=$GATE_AGENT_ROOT/machines/$m/rw/$2/$3
[ -e "$src" ] || { echo "get: no $3 on $m" >&2; exit 1; }
if [ -d "$src" ]; then mkdir -p "$4" && cp -R "$src/." "$4/"; else cp "$src" "$4"; fi
