"""The class paths from jars.sh for runners that build cases in Python."""
import subprocess
from pathlib import Path


def jars_of(src, target, maven=None):
    command = (
        '. tests/support/jars.sh; M2=${3:-$M2}; jars_of "$1" "$2"; '
        '{ jars_require "$1" || :; } >&2; '
        'printf "%s\\n" "$JARS_COMMON_CP" "$JARS_CP" "$JARS_MISSING"'
    )
    root = Path(__file__).resolve().parents[2]
    output = subprocess.check_output(
        ["bash", "-c", command, "_", src, target, maven or ""], cwd=root, text=True, timeout=60)
    common, selected, missing = output.splitlines()
    return common, selected, missing.strip()
