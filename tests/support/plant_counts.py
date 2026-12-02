"""The last self-test line binds the number run to every required kind of plant."""
from io import StringIO
import re
from time import monotonic

# `--timings`: a self-test prints the seconds of each plant's line before its own output.
TIMINGS = False


class TimedLines(StringIO):
    """A self-test's output, each line with the seconds since the line before it."""

    def __init__(self):
        super().__init__()
        self.last, self.partial, self.times = monotonic(), "", []

    def write(self, text):
        written = super().write(text)
        self.partial += text
        while "\n" in self.partial:
            line, self.partial = self.partial.split("\n", 1)
            now = monotonic()
            self.times.append((now - self.last, line))
            self.last = now
        return written

    def report(self):
        return "".join(f"timing {seconds:.2f} s: {line[:140]}\n" for seconds, line in self.times
                       if line.startswith(("plant ", "option drop", "fails closed", "bound record control")))


def captured():
    return TimedLines() if TIMINGS else StringIO()


def shown(output):
    print((output.report() if isinstance(output, TimedLines) else "") + output.getvalue(), end="")


def summary(suite, ran, counts, kinds):
    fields = ", ".join(f"{name}={counts[name]}" for name in kinds)
    return f"{suite} self-test: {sum(counts.values())} of {ran} plants passed; {fields}"


def check_summary(suite, output, kinds):
    groups = ", ".join(re.escape(name) + r"=([1-9][0-9]*)" for name in kinds)
    line = (output.splitlines() or [""])[-1]
    match = re.fullmatch(re.escape(suite) + r" self-test: ([1-9][0-9]*) of \1 plants passed; " + groups, line)
    if not match or int(match[1]) != sum(map(int, match.groups()[1:])):
        raise ValueError(f"{suite} self-test: missing or zero plant count or inconsistent total")
    return int(match[1])


def empty_kind_plant(suite, kinds, empty):
    counts = dict.fromkeys(kinds, 1)
    counts[empty] = 0
    line = summary(suite, len(kinds) - 1, counts, kinds)
    try:
        check_summary(suite, line, kinds)
    except ValueError:
        return
    raise AssertionError(f"accepted self-test summary with {empty}=0")
