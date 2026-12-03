#!/usr/bin/env bash
# tests/lifted-members/run.sh [--whole] [--self-test] [--list FILE] [--count --master BIN]: what lifting leaves in a
# class file, this compiler's ($TEQ) against scalac 3.8.4's record (run.py). `--oracle [--capture DIR]` records
# scalac's side again.
cd "$(dirname "$0")/../.."
exec python3 -I -B tests/lifted-members/run.py "$@"
