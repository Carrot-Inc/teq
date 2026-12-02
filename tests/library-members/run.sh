#!/usr/bin/env bash
# The commands (README.md says what each records and reads):
#   run.sh                     the gate's line: every record file against its fixture's inputs and the recorder's stamp,
#                              its sample judged (the named and audit fixtures, the suite's rows, every 256th recorded
#                              module in sorted order), the first plant of each self-test group and the first option
#                              drop of each leg
#   run.sh --whole            every recorded fixture and every plant (tests/all.sh library-members): before a change
#                              to this suite's tools or to the helpers it reads under tests/support is handed over
#   run.sh --record FIXTURE... the named fixtures alone, after a case is added to cases/ or rows/, after a recorded
#                              fixture's inputs change, or after its directory is removed
#   run.sh --record-new        every case under tests/modules without a record file, after cases are added there
#   run.sh --oracle --check --stamp
#                              every recorded fixture recompiled by scalac and compared with its record file, after a
#                              change to an input of the recorder; recorder.json written where no row moved (--sample
#                              without --stamp: the line's fixtures)
#   run.sh --oracle --measure --stamp
#                              every record file written again from fresh scalac products, then recorder.json
#   run.sh --verify-record     recorder.json against the recorder's inputs as they are, alone
set -eo pipefail
cd "$(dirname "$0")/../.."
. tests/support/jars.sh
LIBRARY_MEMBERS_SL=${LIBRARY_MEMBERS_SL:-$M2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar}
test -f "$LIBRARY_MEMBERS_SL" || { echo "FAIL library-members: missing scala-library 3.8.4 at $LIBRARY_MEMBERS_SL"; exit 1; }
# The jar's one spelling: the suite compares the class paths it builds with this path.
LIBRARY_MEMBERS_SL=$(realpath "$LIBRARY_MEMBERS_SL")
export LIBRARY_MEMBERS_SL
export PYTHONDONTWRITEBYTECODE=1
if [ "${1:-}" = --self-test ]; then
  shift
  exec python3 tests/library-members/selftest.py "$@"
fi
exec python3 tests/library-members/run.py "$@"
