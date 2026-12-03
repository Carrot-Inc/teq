#!/usr/bin/env bash
# tests/match-reducer/probe/probe.sh <dir>: the match reducer's probe binary. A worktree of this checkout's HEAD is made
# at <dir> (a new directory), counters.patch is applied to it and the release binary built there (CARGO_TARGET_DIR, where
# set, is where cargo builds); the binary's path is the last line printed. The patch is measuring code, never landed: the
# baseline counters (TEQ_MATCH_COUNTERS=1), the disjointness mutation's switch (TEQ_MATCH_DISJOINT_FALSE=1) and the
# raised caps of the stack's number (TEQ_MATCH_MAX_DEPTH=<n>, TEQ_MATCH_DISJOINT_CAPS=off); unset, each costs one
# relaxed load and moves no product. When the patch no longer applies to the checkout's sources the script fails with
# git's own message: the patch is made again against the new sources, never forced.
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
echo "${CARGO_TARGET_DIR:-$dir/target}/release/teq"
