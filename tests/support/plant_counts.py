"""The last self-test line binds the number run to every required kind of plant."""
import re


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
