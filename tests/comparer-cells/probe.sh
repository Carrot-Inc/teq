#!/usr/bin/env bash
# tests/comparer-cells/probe.sh <dir>: the comparer cells' plants' binary. A worktree of this checkout's HEAD is made at
# <dir> (a new directory), tests/comparer-cells/plants.patch is applied to it and the release binary built there (in
# CARGO_TARGET_DIR's target where it is set); the binary's path is the last line printed. The patch is measuring code, never landed: each plant removes one state
# operation when TEQ_PLANT_RESTORE names it. When the patch no longer applies to the checkout's sources the script fails
# with git's own message: the patch is made again against the new sources, never forced.
set -u
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
dir=${1:?usage: probe.sh <a new directory>}
[ ! -e "$dir" ] || { echo "probe: $dir exists; name a new directory" >&2; exit 2; }
git -C "$root" worktree add --detach "$dir" HEAD > /dev/null || exit 2
if ! msg=$(git -C "$dir" apply --check "$here/plants.patch" 2>&1); then
  echo "probe: the plants' patch no longer applies to $(git -C "$root" rev-parse --short HEAD): $msg" >&2
  exit 1
fi
git -C "$dir" apply "$here/plants.patch" || exit 1
(cd "$dir" && cargo build --release) || { echo "probe: the patched build failed" >&2; exit 1; }
echo "${CARGO_TARGET_DIR:-$dir/target}/release/teq"
