#!/usr/bin/env bash
# release.sh <handle>: a claim ended. The real script also takes `<agent> --force [--stop]`, which the gate never
# sends; this one takes the handle alone.
. "$(dirname "$0")/common.sh"
[ -n "$1" ] || { echo "usage: release.sh <agent>/<claim> | <agent> --force [--stop]" >&2; exit 2; }
m=$(machine_of "$1")
claimed "$m" "$1" || { echo "release: $1 holds no claim" >&2; exit 1; }
rm -f "$GATE_AGENT_ROOT/claims/$m"
