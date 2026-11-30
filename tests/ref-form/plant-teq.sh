#!/usr/bin/env bash
set -eu
if [[ $1 == compiler && $2 == check ]]; then
  matched=false
  threads=
  previous=
  for arg in "$@"; do
    if [[ $arg == */cases/"$PLANT_CASE"/*.scala ]]; then matched=true; fi
    if [[ $previous == --threads ]]; then threads=$arg; fi
    previous=$arg
  done
  if [[ $matched == true && $threads == "$PLANT_THREADS" ]]; then
    case "$PLANT_MODE" in
      panic) echo "thread 'main' panicked at planted" >&2; exit 101 ;;
      signal) kill -SEGV "$$" ;;
      timeout) exec sleep 65 ;;
      error-zero) "$REAL_TEQ" "$@"; echo 'C.scala:1:1: error: planted' >&2; exit 0 ;;
      silent-one) exit 1 ;;
    esac
  fi
fi
exec "$REAL_TEQ" "$@"
