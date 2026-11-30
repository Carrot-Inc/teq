#!/usr/bin/env bash
# Run all member cases. --capture [adaptation] records scalac 3.8.4.
# --add and --update hold the pending list. --relist CASE/LEG ... refreshes the named differences.
# --self-test exercises the runner and recorder with changed records and compilers.
set -eu
cd "$(dirname "$0")/../.."
export PYTHONDONTWRITEBYTECODE=1
mkdir -p out/members/tmp
export TMPDIR=$PWD/out/members/tmp
if [[ ${1:-} == --capture ]]; then
  shift
  exec python3 tests/members/capture.py "$@"
fi
export TEQ_CACHE_DIR=${TEQ_CACHE_DIR:-$PWD/out/members/cache}
export TEQ_THREADS=${TEQ_THREADS:-1}
exec python3 tests/members/run.py "$@"
