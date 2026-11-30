#!/usr/bin/env bash
# TEQ=/path/to/teq tests/super-accessors/run.sh [--record] [--only producer/kind | --sample]
# NOT YET HELD: E1 may fall only by verified replacement once the compiler reports each binding's mechanism.
# On JVM product builds --time's workers section tells one worker from several; it does not tell eight from two.
# NOT YET HELD: interpreter worker counts at one and eight, since its timing report gives phases alone.
set -eu
exec python3 -B "$(dirname "$0")/suite.py" "$@"
