#!/usr/bin/env bash
# TEQ=/path/to/teq reporter-contract.sh --record|--check|--update [empty output directory]
# The reporter's executable contract (tests/reporter-contract/README.md): the design reader's 69 programs held to
# scalac 3.8.4's ordered record, this compiler's observation at one and eight workers listed where it differs, the
# three mutation controls in the self-test.
set -eu
case ${1:-} in
  --record|--check|--update) ;;
  *) echo "usage: $0 --record|--check|--update [empty output directory]" >&2; exit 2 ;;
esac
. "$(dirname "$0")/recorded-table.sh"
cd "$here/../.."
# The jars before TMPDIR moves into the run directory: a built jar lives under TMPDIR's scratch of the checkout, where
# the gate's jars job hands it on (bench/actions/jars.sh), so that --check runs no scalac and reaches no network.
. tests/support/jars.sh
RC_LIBRARY=$(jar_of scala-library)
RC_SEPARATE=$(jar_of reportercontract-lib)
[[ -f $RC_LIBRARY ]] || { echo "reporter-contract: missing $RC_LIBRARY" >&2; exit 2; }
[[ -f $RC_SEPARATE ]] || { echo "reporter-contract: the separate library was not built: $RC_SEPARATE" >&2; exit 2; }
export RC_TEQ=$base RC_LIBRARY RC_SEPARATE
export TMPDIR=$out TEQ_CACHE_DIR=$out/cache LC_ALL=C
table_judge selftest
python3 -B tests/support/reporter_ledgers.py --check
table_judge "$table_mode"
