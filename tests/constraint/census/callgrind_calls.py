"""callgrind_calls.py <callgrind.out>: the calls from the subtype check into the bound additions, read from a callgrind
profile (its compressed names expanded): every caller named `<teq::typer::Worker>::is_sub` (with callgrind's `'N`
recursion suffixes) against every callee `...::add_lower` and `...::add_upper`, a line per pair and the total."""
import re
import sys
from collections import Counter

names = {}


def name(field):
    m = re.match(r"\((\d+)\)(?:\s+(.*))?$", field.strip())
    if not m:
        return field.strip()
    if m.group(2):
        names[m.group(1)] = m.group(2)
    return names.get(m.group(1), field)


calls = Counter()
fn = cfn = None
with open(sys.argv[1], errors="replace") as fh:
    for line in fh:
        if line.startswith("fn="):
            fn = name(line[3:])
        elif line.startswith("cfn="):
            cfn = name(line[4:])
        elif line.startswith("calls="):
            calls[(fn, cfn)] += int(line[6:].split()[0])
caller = re.compile(r"<teq::typer::Worker>::is_sub(?:'\d+)?$")
callee = re.compile(r"<teq::typer::Worker>::add_(?:lower|upper)(?:'\d+)?$")
total = 0
for (a, b), n in sorted(calls.items()):
    if a and b and caller.search(a) and callee.search(b):
        print(f"{a} -> {b}: {n}")
        total += n
print(f"total subtype-to-bound-addition calls: {total}")
