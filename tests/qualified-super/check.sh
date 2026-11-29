#!/usr/bin/env bash
dir=$(dirname "$0")
status=0
"$dir/run.py" --check || status=$?
"$dir/products.py" --check || status=$?
python3 "$dir/library.py" --check || status=$?
exit "$status"
