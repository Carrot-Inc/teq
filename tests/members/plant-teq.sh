#!/usr/bin/env bash
set -eu
args=" $* "
case "$args" in
  *"/$PLANT_CASE/"*) ;;
  *) exec "$REAL_TEQ" "$@" ;;
esac
case "$args" in
  *" $PLANT_OPTION "*) ;;
  *) exec "$REAL_TEQ" "$@" ;;
esac
case "$PLANT_MODE" in
  panic) echo "thread 'main' panicked at planted" >&2; exit 101 ;;
  signal) kill -SEGV "$$" ;;
  timeout) exec sleep 65 ;;
  error-zero|silent-one)
    while [[ $1 != --diagnostics ]]; do shift; done
    if [[ $PLANT_MODE == silent-one ]]; then
      : > "$2"
      exit 1
    fi
    echo '{"severity":"error","file":"Main.scala","line":1,"col":1,"message":"planted"}' > "$2"
    ;;
esac
