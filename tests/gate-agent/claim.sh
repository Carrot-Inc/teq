#!/usr/bin/env bash
# claim.sh <label> <machine>: the machine's handle, or a failure when it is claimed or not free.
. "$(dirname "$0")/common.sh"
# the real script's contract: a task name of letters, digits, dot, underscore and dash
[ -n "$1" ] || { echo "usage: claim.sh <task name> [agent|auto]" >&2; exit 2; }
case $1 in *[!A-Za-z0-9._-]*) echo "claim (stand-in): a task name may hold letters, digits and . _ - alone, here '$1'" >&2; exit 2 ;; esac
grep -q "^$2 free" "$GATE_AGENT_ROOT/pool" || { echo "claim: $2 is not free" >&2; exit 1; }
mkdir -p "$GATE_AGENT_ROOT/claims"
( set -o noclobber; echo "$2/$1-$$" > "$GATE_AGENT_ROOT/claims/$2" ) 2> /dev/null || { echo "claim: $2 is claimed" >&2; exit 1; }
mkdir -p "$GATE_AGENT_ROOT/machines/$2/rw"
echo "$2/$1-$$"
