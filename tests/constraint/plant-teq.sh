#!/usr/bin/env bash
# plant-teq.sh: teq with one planted misbehaviour ($PLANT), for the suite's self-test; $PLANT_TEQ is the real teq.
#   exit         a build that succeeds exits 1 (its products kept)
#   diagnostics  a build prints one more warning
#   type         `tasty --full` of a file outside expected/ prints Nothing for every String
# Anything else runs the real teq unchanged.
set -u
teq=${PLANT_TEQ:?}
case "${PLANT:-}:${1:-}:${2:-}" in
  exit:compiler:build)
    "$teq" "$@"; code=$?; [ $code -eq 0 ] && exit 1; exit $code ;;
  diagnostics:compiler:build)
    "$teq" "$@"; code=$?; echo "Probe.scala:1:1: warning: planted" >&2; exit $code ;;
  type:tasty:--full)
    case "${3:-}" in
      */expected/*) exec "$teq" "$@" ;;
      *) "$teq" "$@" | sed 's/java\.lang\.String/scala.Nothing/g; s/scala\.Predef\.String/scala.Nothing/g'; exit "${PIPESTATUS[0]}" ;;
    esac ;;
  *) exec "$teq" "$@" ;;
esac
