"""Measure the lines of an engine's look that a table's streams hold, and what tests/support/recorded_stderr.py does
with each. From the tree's root, with TEQ and SL set and the JDK and node to measure first on PATH:

    python3 tests/support/normaliser_census.py array-classes|erasure OUT [--tenth]

The table runs as its run.sh runs it (the whole by default) but for its self-test, whose plants plant streams.
Every line of a stream a stage records that looks like an engine's (a frame of the JVM or of node, a count of shared
frames, node's version line, a panic's line, a hexadecimal address or identity) is counted in OUT/census.tsv by its
form (digits as <n>, a stage's directories as their tokens), with the stage, the process, the stream, whether the
stream is a program's, what the normaliser did (the rule that changed the line, or "kept"), how many times and in
how many cells' observations; OUT/examples.jsonl holds three lines of each form as they were written. A line a
rule changed is in an engine's trace when the lines above it are frames up to the trace's first line, a line that
does not start with a blank (node's closing line: the frame two lines above it); the last line counts the streams
that hold a frame or node's closing line changed outside a trace: a program's copy of an engine's line
(recorded_stderr.py's limit)."""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

table, out = sys.argv[1], Path(sys.argv[2]).resolve()
size = sys.argv[3] if len(sys.argv) > 3 else "--whole"
out.mkdir(parents=True)
root = Path.cwd()
sys.path[:0] = [str(root / "tests" / table), str(root / "tests/support")]
import program_observation  # noqa: E402
import recorded_stderr as R  # noqa: E402

# The compiler's report of its panic is its own stream's, no copy of an engine's line.
PANIC = "panic thread or site"
FRAME = re.compile(r"^(?:\tat |\t\.\.\. \d+ more$|    at )")
LOOK = re.compile(r"^(?:[ \t]+at |\t+\.\.\. \d+ more$|Node\.js v|thread '[^'\n]*')|0x[0-9a-f]{6,}|@[0-9a-f]{5,8}\b")
counts = Counter()
outside = Counter()
examples = defaultdict(list)
# A recorded stream, by its text, and the forms its lines had: a row's stages hold the recorded text.
forms_of = {}


def fate(line, text, program):
    """The rule that changes `line` of the stream `text` (after its directories are named), or "kept"."""
    jdk = R.JDK_FRAME.match(line + "\n")
    if jdk and R.jdk_frame(jdk) == "":
        return "JDK frame"
    node = R.NODE_FRAME.match(line + "\n")
    if node and R.node_frame(node) == "":
        return "node frame"
    version = R.NODE_VERSION.search(text)
    if version and line.startswith("Node.js v") and text.endswith(line + "\n") and version.end() == len(text):
        return "node's version line"
    if not program and (R.THREAD.match(line) or R.PANIC_SITE.match(line)):
        return PANIC
    return "kept"


def in_trace(lines, i):
    j = i - 2 if lines[i].startswith("Node.js v") else i
    if j < 0 or not FRAME.match(lines[j]):
        return False
    while j >= 0 and FRAME.match(lines[j]):
        j -= 1
    return j >= 0 and lines[j] != "" and not lines[j][0].isspace()


def census(text, roots, program):
    recorded = original(text, roots, program)
    frame = sys._getframe(1)
    where = frame.f_locals if frame.f_code.co_name == "run_stage" else {}
    stream = "stdout" if text is where.get("stdout") else "stderr" if text is where.get("stderr") else "?"
    process = Path(str(where.get("args", ["?"])[0])).name
    named = text
    for token, directory in roots.items():
        named = named.replace(str(directory) + "/", token + "/")
    found = set()
    lines = named.splitlines()
    for i, line in enumerate(lines):
        if LOOK.search(line):
            form = re.sub(r"\d+", "<n>", line)[:160]
            done = fate(line, named, program)
            trace = "-" if done in ("kept", PANIC) else "in a trace" if in_trace(lines, i) else "outside a trace"
            key = (where.get("name", "?"), process, stream, str(program), done, trace, form)
            counts[key] += 1
            if len(examples[key]) < 3:
                examples[key].append(line)
            found.add(key)
    if found:
        forms_of.setdefault(recorded, set()).update(found)
        outside["streams"] += any(key[5] == "outside a trace" for key in found)
    return recorded


original = program_observation.recorded_stderr
program_observation.recorded_stderr = census

import run  # noqa: E402

run.selftest = lambda *args, **kwargs: None
from matrix_records import parse  # noqa: E402

if table == "array-classes":
    sys.argv = ["run.py", size, "--results", str(out / "results")]
    status = run.main()
    rows = {}
    for shard in sorted((out / "results").glob("s*.json")):
        with shard.open() as f:
            f.readline()
            rows.update({f"{shard.stem}/{n}": row for n, row in parse(f.read()).items()})
else:
    sys.argv = ["run.py", size, "--measure", str(out / "teq.jsonl"), "--work", str(out / "work")]
    status = run.main()
    with (out / "teq.jsonl").open() as f:
        f.readline()
        rows = {row.pop("id"): row for row in map(parse, f)}
cells = Counter()
for row in rows.values():
    cells.update({key for stage in row.get("stages", []) for name in ("stdout", "stderr")
                  for key in forms_of.get(stage[name], ()) if key[2] == name})
with (out / "census.tsv").open("w") as f:
    f.write("stage\tprocess\tstream\tprogram\tfate\ttrace\tform\tlines\tcells\n")
    for key, n in sorted(counts.items()):
        f.write("\t".join((*key[:6], json.dumps(key[6]), str(n), str(cells[key]))) + "\n")
with (out / "examples.jsonl").open("w") as f:
    for key, lines in sorted(examples.items()):
        f.write(json.dumps({"form": key, "lines": lines}) + "\n")
fates = Counter()
for key, n in counts.items():
    fates[key[4]] += n
print(f"normaliser census: {len(rows)} rows, run exit {status}; lines of an engine's look: "
      + (", ".join(f"{fate} {n}" for fate, n in sorted(fates.items())) or "none")
      + f"; {outside['streams']} streams hold a changed frame or closing line outside an engine's trace")
sys.exit(status)
