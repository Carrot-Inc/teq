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
(recorded_stderr.py's limit).

The tables' own runs that measure (`Census`, through `judge`) count the same over that run's streams, on scalac's
side as on this compiler's: a stream that holds such a line is red with the cells whose observations hold it,
unless the table's census.tsv lists the cell by name with its reason; a listed cell the census measured and no
longer names is red too, and so is a census that read no stream."""
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
import json
from pathlib import Path
import re
import sys
import threading

import program_observation
import recorded_stderr as R

# The compiler's report of its panic is its own stream's, no copy of an engine's line.
PANIC = "panic thread or site"
FRAME = re.compile(r"^(?:\tat |\t\.\.\. \d+ more$|    at )")
LOOK = re.compile(r"^(?:[ \t]+at |\t+\.\.\. \d+ more$|Node\.js v|thread '[^'\n]*')|0x[0-9a-f]{6,}|@[0-9a-f]{5,8}\b")
OUTSIDE = "outside a trace"
TABLE_HEADER = ("cell", "reason")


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


class Census:
    """While `installed`: every stream a stage records, read before and after the normaliser."""

    def __init__(self):
        self.counts = Counter()
        self.examples = defaultdict(list)
        # A recorded stream, by its text, and the forms its lines had: a row's stages hold the recorded text.
        self.forms_of = {}
        self.streams = 0
        self.outside = 0
        self.lock = threading.Lock()

    def note(self, text, recorded, roots, program, caller):
        where = caller.f_locals if caller.f_code.co_name == "run_stage" else {}
        stream = "stdout" if text is where.get("stdout") else "stderr" if text is where.get("stderr") else "?"
        process = Path(str(where.get("args", ["?"])[0])).name
        named = text
        for token, directory in roots.items():
            named = named.replace(str(directory) + "/", token + "/")
        found = Counter()
        examples = defaultdict(list)
        lines = named.splitlines()
        for i, line in enumerate(lines):
            if LOOK.search(line):
                form = re.sub(r"\d+", "<n>", line)[:160]
                done = fate(line, named, program)
                trace = "-" if done in ("kept", PANIC) else "in a trace" if in_trace(lines, i) else OUTSIDE
                key = (where.get("name", "?"), process, stream, str(program), done, trace, form)
                found[key] += 1
                examples[key].append(line)
        with self.lock:
            self.streams += 1
            self.counts.update(found)
            for key, written in examples.items():
                self.examples[key] += written[:3 - len(self.examples[key])]
            if found:
                self.forms_of.setdefault(recorded, set()).update(found)
                self.outside += any(key[5] == OUTSIDE for key in found)

    @contextmanager
    def installed(self):
        original = program_observation.recorded_stderr

        def recorded_stderr(text, roots, program):
            recorded = original(text, roots, program)
            self.note(text, recorded, roots, program, sys._getframe(1))
            return recorded

        program_observation.recorded_stderr = recorded_stderr
        try:
            yield self
        finally:
            program_observation.recorded_stderr = original

    def keys(self, row):
        """The forms the recorded streams of one row's stages had."""
        return {key for stage in row.get("stages", []) for name in ("stdout", "stderr")
                for key in self.forms_of.get(stage[name], ()) if key[2] == name}

    def outside_cells(self, rows):
        """Each cell whose observation holds a stream with a line changed outside an engine's trace, with those
        lines' forms."""
        named = {}
        for cell, row in rows.items():
            forms = sorted(key for key in self.keys(row) if key[5] == OUTSIDE)
            if forms:
                named[cell] = forms
        return named


def listed(path, inventory):
    """census.tsv: the cells whose streams hold a line of an engine's form outside an engine's trace, each with its
    reason, read closed; the table may be empty."""
    with Path(path).open(newline="") as source:
        lines = list(csv.reader(source, delimiter="\t", quoting=csv.QUOTE_NONE))
    if not lines or tuple(lines[0]) != TABLE_HEADER:
        raise ValueError(f"{path}: expected the columns {TABLE_HEADER}")
    cells = {}
    for line in lines[1:]:
        if len(line) != 2 or not all(line) or line[0] in cells or line[0] not in inventory:
            raise ValueError(f"{path}: malformed, duplicate or unknown line {line}")
        cells[line[0]] = line[1]
    return cells


def judge(census, rows, table, side):
    """The FAIL lines of a run's census over its `rows` (cell: row with its stages), and the line it prints."""
    if not census.streams:
        return [f"census: {side}: read no stream"], f"census {side}: no stream read"
    named = census.outside_cells(rows)
    problems = [f"census: {side}: {cell} holds a line of an engine's form outside an engine's trace: "
                f"{key[0]} {key[1]} {key[2]}: {json.dumps(key[6])}"
                for cell, forms in sorted(named.items()) if cell not in table for key in forms[:3]]
    problems += [f"census: {side}: {cell} is listed ({table[cell]}) and holds no such line"
                 for cell in sorted(table) if cell in rows and cell not in named]
    if census.outside and not named:
        problems.append(f"census: {side}: {census.outside} streams of no cell hold such a line")
    return problems, (f"census {side}: {census.streams} streams read, {census.outside} with a line of an engine's form "
                      f"outside an engine's trace, {len(named)} cells ({len(named.keys() & table.keys())} listed)")


def main():
    table, out = sys.argv[1], Path(sys.argv[2]).resolve()
    size = sys.argv[3] if len(sys.argv) > 3 else "--whole"
    out.mkdir(parents=True)
    sys.path[:0] = [str(Path.cwd() / "tests" / table)]
    census = Census()
    import run
    from matrix_records import parse

    # The judge's plants are not the measured run's streams.
    setattr(run, "selftest" if table == "array-classes" else "self_tested", lambda *args, **kwargs: None)
    with census.installed():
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
        cells.update(census.keys(row))
    with (out / "census.tsv").open("w") as f:
        f.write("stage\tprocess\tstream\tprogram\tfate\ttrace\tform\tlines\tcells\n")
        for key, n in sorted(census.counts.items()):
            f.write("\t".join((*key[:6], json.dumps(key[6]), str(n), str(cells[key]))) + "\n")
    with (out / "examples.jsonl").open("w") as f:
        for key, lines in sorted(census.examples.items()):
            f.write(json.dumps({"form": key, "lines": lines}) + "\n")
    fates = Counter()
    for key, n in census.counts.items():
        fates[key[4]] += n
    print(f"normaliser census: {len(rows)} rows, run exit {status}; lines of an engine's look: "
          + (", ".join(f"{fate} {n}" for fate, n in sorted(fates.items())) or "none")
          + f"; {census.outside} streams hold a changed frame or closing line outside an engine's trace")
    sys.exit(status)


if __name__ == "__main__":
    main()
