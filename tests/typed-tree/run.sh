#!/usr/bin/env bash
# tests/typed-tree/run.sh --sample | --whole | --write-expected | --self-test: the typed tree's dump, under the
# compiler TEQ names (target/release/teq by default); run.py's header says what each runs. No JVM and no Node.
cd "$(dirname "$0")/../.." || exit 1
exec python3 -B tests/typed-tree/run.py "$@"
