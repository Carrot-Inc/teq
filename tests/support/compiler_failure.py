"""Process endings and time bounds for the generated compiler comparisons."""
import re
import subprocess

from recorded_stderr import COLOUR
from refusals import check_success


# Seconds per batch build and per program execution.
LIMITS = {"build": 240, "cell": 30}


class CompilerFailure(Exception):
    def __init__(self, kind, detail):
        super().__init__(detail)
        self.kind = kind


def failure_kind(status, text):
    if status == 0:
        return None
    if re.search(r"^thread .* panicked at ", text, re.M):
        return "panic"
    if re.search(r"^thread .* has overflowed its stack$", text, re.M):
        return "stack overflow"
    if status < 0:
        return f"signal {-status}"
    return None


def valid_failure(kind):
    return isinstance(kind, str) and (kind in ("panic", "stack overflow", "timed out")
                                     or bool(re.fullmatch(r"signal [1-9][0-9]*", kind)))


def command(args, limit):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=limit)
    return p.returncode, COLOUR.sub("", p.stdout)


def compiler(args, oracle, limit, diagnostics=None):
    try:
        status, text = command(args, limit)
    except subprocess.TimeoutExpired as error:
        if oracle:
            raise
        raise CompilerFailure("timed out", str(error)) from error
    failure = failure_kind(status, text)
    if failure:
        if oracle:
            raise ValueError(f"compiler exit {status} ({failure}): {text}")
        raise CompilerFailure(failure, text)
    if status not in (0, 1):
        raise ValueError(f"compiler exit {status}: {text}")
    if status == 0:
        check_success(text, diagnostics)
    return status, text
