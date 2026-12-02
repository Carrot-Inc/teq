#!/usr/bin/env bash
# bench/app/export-identity.sh <build.json> <teq> <master teq> <out dir>: the application's export (the build file
# sbt-teq's teqExport writes) built by <teq> into <out dir> with bench/app/export-build.mjs, and compared file by
# file with master's build of the same inputs. Master's build is saved in out/app-export/<key> of this checkout, the
# key naming master's revision and a digest of the build file and of every source file it names, so it is built
# once per master and inputs and reused by every later comparison; <out dir>.saved names that build's directory for
# bench/app/export-accept.sh. Reads the application's checkout, never writes there.
#
# A REFUSAL LISTED: APP_EXPECTED_REFUSALS names a list of the refusals the build is expected to meet (a file outside
# the tree, written from a build's whole output by bench/app/refusals.py write: what it names is the application's).
# Unset, or a list of none, and a build that fails fails here as ever. With refusals listed, a side whose build fails
# is read by teq's own account of it (export-build.mjs's EXPORT_BUILD_DIAGNOSTICS, teq's `--diagnostics` beside the
# out dir: a record a diagnostic and the outcome with its count), every error of it held to the list
# (bench/app/refusals.py check): exactly the list's, and the head's refused so with master's built or refused the
# same, the line's state is its own, exit 4, its last line `export-identity: REFUSED AS LISTED: <k> members, <n>
# errors: <member> (<n>), ...; <the list's note>`, no comparison made; another refusal, one missing, a count the
# account does not hold, another exit, or the head's build succeeding while the list names refusals: exit 1, naming
# it. Each side's earlier output and account are removed before its build starts, the removal checked: an account
# read is this run's, and a build whose compiler never started (no account) is FAILED by name, whatever any file says. A variable naming no file, or a list
# of a line given twice or malformed: exit 1, by name. Master's refused build keeps nothing under its key: a later
# comparison builds it again.
[ $# = 4 ] || { echo "usage: bench/app/export-identity.sh <build.json> <teq> <master teq> <out dir>" >&2; exit 2; }
absolute() { case $1 in /*) echo "$1" ;; *) echo "$PWD/$1" ;; esac; }
file=$(absolute "$1") teq=$(absolute "$2") master=$(absolute "$3") out=$(absolute "$4")
here=$(cd "$(dirname "$0")" && pwd)
cd "$here/../.."
mkdir -p out/app-export "$(dirname "$out")"
key=$(python3 - "$file" "$("$master" --version)" <<'PY'
import hashlib, json, os, sys
file, version = sys.argv[1], sys.argv[2]
d = json.load(open(file))
root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(file)), d.get("root", "../../..")))
h = hashlib.sha256(version.encode() + b"\0" + open(file, "rb").read())
for src in d["sources"]:
    base = os.path.join(root, src)
    for cur, dirs, files in os.walk(base):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(cur, f)
            h.update(os.path.relpath(p, root).encode() + b"\0" + open(p, "rb").read())
print(version.split()[2] + "-" + h.hexdigest()[:16])
PY
) || { echo "export-identity: cannot read $file or its sources"; exit 1; }
expected=${APP_EXPECTED_REFUSALS:-}
listed=0
if [ -n "$expected" ]; then
  [ -f "$expected" ] || { echo "export-identity: APP_EXPECTED_REFUSALS names $expected, which is no file"; exit 1; }
  listed=$(python3 "$here/refusals.py" count "$expected") || { echo "export-identity: APP_EXPECTED_REFUSALS: $listed"; exit 1; }
fi
root=$(python3 -c 'import json, os, sys; f = sys.argv[1]; print(os.path.normpath(os.path.join(os.path.dirname(f), json.load(open(f)).get("root", "../../.."))))' "$file")
# fresh <file>...: each removed, and none left (a file that stays would be read as this run's)
fresh() {
  local f
  for f in "$@"; do
    rm -f "$f"
    [ ! -e "$f" ] || { echo "export-identity: $f could not be removed before the build: no reading of it would be this run's"; exit 1; }
  done
}
# refused <side> <account> <exit> <launch mark>: the side's failed build read by its own account against the list, the
# reading in $reading; 1 unless exactly the list's refusals. No account: the compiler never started, or wrote none;
# an account no newer than the mark made just before the launch: not this run's.
refused() {
  if [ ! -s "$2" ]; then
    reading="the build ended with $3 and teq wrote no account of it ($2): the compiler never started, or never ran to its end"
    return 1
  fi
  if [ ! "$2" -nt "$4" ]; then
    reading="the account $2 is no newer than this build's launch: not this run's"
    return 1
  fi
  reading=$(python3 "$here/refusals.py" check "$expected" "$2" "$3" --root "$root")
}
saved=out/app-export/$key
master_side=built
if [ ! -d "$saved" ]; then
  rm -rf "$saved.partial"
  fresh "$PWD/$saved.output" "$PWD/$saved.diagnostics"
  : > "$PWD/$saved.launch"
  EXPORT_BUILD_OUTPUT=$PWD/$saved.output EXPORT_BUILD_DIAGNOSTICS=$PWD/$saved.diagnostics node "$here/export-build.mjs" "$file" "$master" "$saved.partial" > "$saved.log" 2>&1
  code=$?
  if [ $code != 0 ]; then
    [ "$listed" != 0 ] || { echo "export-identity: master's build failed: $(tail -1 "$saved.log")"; exit 1; }
    refused master "$PWD/$saved.diagnostics" $code "$PWD/$saved.launch" || { echo "export-identity: master's build failed, not as $expected lists: $reading"; exit 1; }
    master_side="refused as listed"
    rm -rf "$saved.partial"
  else
    mv "$saved.partial" "$saved"
  fi
fi
rm -rf "$out"
echo "$PWD/$saved" > "$out.saved"
fresh "$out.output" "$out.diagnostics"
: > "$out.launch"
EXPORT_BUILD_OUTPUT=$out.output EXPORT_BUILD_DIAGNOSTICS=$out.diagnostics node "$here/export-build.mjs" "$file" "$teq" "$out" > "$out.build.log" 2>&1
code=$?
if [ $code != 0 ]; then
  [ "$listed" != 0 ] || { echo "export-identity: the build failed: $(tail -1 "$out.build.log")"; exit 1; }
  refused head "$out.diagnostics" $code "$out.launch" || { echo "export-identity: the build failed, not as $expected lists: $reading"; exit 1; }
  echo "export-identity: REFUSED AS LISTED: $reading (master's build: $master_side)"
  exit 4
fi
if [ "$listed" != 0 ]; then
  echo "export-identity: the build succeeds while $expected lists $listed refusals (master's build: $master_side): the list ends where the refusals do"
  exit 1
fi
n=$(find "$saved" -type f | wc -l | tr -d ' ')
if diff -rq "$saved" "$out" > "$out.diff" 2>&1; then
  echo "export-identity: $n files identical to master's build ($saved)"
else
  head -20 "$out.diff"
  echo "export-identity: $(wc -l < "$out.diff" | tr -d ' ') of $n files differ from master's build ($saved; the list in $out.diff)"
  exit 1
fi
