#!/usr/bin/env bash
# tests/constraint/census/probe.sh <dir>: the constraint census's probe binary. A worktree of this checkout's HEAD is
# made at <dir> (a new directory), census/counters.patch is applied to it and the release binary built there; the
# binary's path is the last line printed. The patch is measuring code, never landed (the counters a census reads). When
# it no longer applies to the checkout's sources the script fails with git's own message: the patch is made again
# against the new sources before a census is run, never forced.
set -u
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../../.." && pwd)
dir=${1:?usage: probe.sh <a new directory>}
[ ! -e "$dir" ] || { echo "probe: $dir exists; name a new directory" >&2; exit 2; }
git -C "$root" worktree add --detach "$dir" HEAD > /dev/null || exit 2
if ! msg=$(git -C "$dir" apply --check "$here/counters.patch" 2>&1); then
  echo "probe: the counters patch no longer applies to $(git -C "$root" rev-parse --short HEAD): $msg" >&2
  exit 1
fi
git -C "$dir" apply "$here/counters.patch" || exit 1
(cd "$dir" && cargo build --release) || { echo "probe: the patched build failed" >&2; exit 1; }
echo "$dir/target/release/teq"
