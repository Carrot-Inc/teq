#!/usr/bin/env bash
# Regression suite over Scala 3's tests/run, held to the list of the tests expected to fail (tests/pending/scala3-run.txt
# and its fellows; run.py): a listed test that passes and an unlisted one that fails both fail it.
# Needs a scala/scala3 checkout in $SCALA3 (see run.py); fails without one, as it does when it finds no test.
cd "$(dirname "$0")/../.."
exec python3 tests/scala3/run.py "$@"
