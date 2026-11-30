#!/usr/bin/env bash
# tests/ref-form.sh [--workers 1|8] [--no-client] [--update] [--relist CASE/CELL ...] | --record | --self-test
# --record captures Scala 3.8.4 fixtures. --update writes the board from a full run.
# --workers selects the typer thread count for structure and clients, and the number of concurrent cases.
# Product bytes are always compared across both typer thread counts.
# A limit until its row lands: the trees dump prints a name's text, not its kind, so a Simple and a Unique name of
# one text read alike.
cd "$(dirname "$0")/.." || exit 2
mkdir -p out/ref-form || exit 2
TMPDIR="$PWD/out/ref-form" source tests/support/jars.sh || exit 2
exec python3 -B tests/ref-form/run.py "${TEQ:-target/release/teq}" "$(scala_library_jar)" "$@"
