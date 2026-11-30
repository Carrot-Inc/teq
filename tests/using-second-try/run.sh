#!/usr/bin/env bash
# tests/using-second-try/run.sh [--update|--add] [--only <prefix>]...: a using clause's failed search tried again
# (tests/using-second-try/run.py), with TEQ (default ./target/release/teq) and scala-library's jar
# (tests/support/jars.sh). Writes under out/using-second-try.
cd "$(dirname "$0")/../.."
TEQ=${TEQ:-./target/release/teq}
. tests/support/jars.sh
SL=$(scala_library_jar)
[ -f "$SL" ] || { echo "using-second-try: no scala-library jar"; exit 2; }
exec python3 tests/using-second-try/run.py "$TEQ" "$SL" out/using-second-try "$@"
