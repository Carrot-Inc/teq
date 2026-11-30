#!/usr/bin/env bash
set -eu
args=" $* "
if [[ $args != *"/clients/$PLANT_CASE.scala "* || $args != *" $PLANT_OPTION "* ]]; then
  exec "$REAL_TEQ" "$@"
fi
case $PLANT_MODE in
  panic) echo "thread 'main' panicked at planted" >&2; exit 101 ;;
  signal) kill -TERM "$$" ;;
  timeout) exec sleep 60 ;;
  error-zero|silent-one)
    while [[ $1 != --diagnostics ]]; do shift; done
    if [[ $PLANT_MODE == silent-one ]]; then : > "$2"; exit 1; fi
    echo '{"severity":"error","message":"planted"}' > "$2"
    ;;
esac
