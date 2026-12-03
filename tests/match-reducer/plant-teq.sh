#!/usr/bin/env bash
# plant-teq.sh: teq with one planted misbehaviour ($PLANT), for the suite's self-test; $PLANT_TEQ is the real teq. The
# constraint suite's plants (tests/constraint/plant-teq.sh: exit, diagnostics, a type's String), and one of this suite's:
#   type   `tasty --full` of a file outside expected/ prints Nothing for every Int (the green plant's types are Int's:
#          a String is an alias in scalac's pickle and none in teq's, which no green cell can hold)
set -u
case "${PLANT:-}:${1:-}:${2:-}:${3:-}" in
  type:tasty:--full:*/expected/*) exec "${PLANT_TEQ:?}" "$@" ;;
  type:tasty:--full:*) "${PLANT_TEQ:?}" "$@" | sed 's/scala\.Int\b/scala.Nothing/g'; exit "${PIPESTATUS[0]}" ;;
  *) exec "$(dirname "$0")/../constraint/plant-teq.sh" "$@" ;;
esac
