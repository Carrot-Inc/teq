#!/usr/bin/env bash
# tests/mill-export/no-network.sh <command> [args...]: runs the command with no network, in a network namespace of
# its own (`unshare --user --map-current-user --keep-caps --net`) as the same user, so Java's home and every cache stay
# the user's, its loopback alone up. Where no such namespace can be made, or the one made has an interface up besides
# its loopback, it runs nothing: it prints `no network namespace: <why>` on stdout and exits 1. tests/mill-export.sh
# --offline, the gate's line, runs itself so, after its check of Mill's files.
[ $# -gt 0 ] || { echo "usage: tests/mill-export/no-network.sh <command> [args...]"; exit 2; }
# shellcheck disable=SC2016 # the namespace's shell expands these
inner='ip link set lo up || { echo "no network namespace: its loopback could not be brought up"; exit 1; }
up=$(ip -o link show up | cut -d: -f2 | tr -d " " | tr "\n" " ")
[ "$up" = "lo " ] || { echo "no network namespace: interfaces up besides its loopback: $up"; exit 1; }
[ "$1" = --probe ] && exit 0
exec "$@"'
if ! why=$(timeout 30 unshare --user --map-current-user --keep-caps --net sh -c "$inner" sh --probe 2>&1); then
  why=$(printf '%s' "$why" | tr '\n' ' ' | sed 's/ *$//')
  case $why in
    "no network namespace: "*) echo "$why" ;;
    *) echo "no network namespace: unshare --user --map-current-user --keep-caps --net: ${why:-refused, saying nothing}" ;;
  esac
  exit 1
fi
exec unshare --user --map-current-user --keep-caps --net sh -c "$inner" sh "$@"
