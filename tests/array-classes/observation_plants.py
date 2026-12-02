"""Change a real process at one stage and check the listed cell through the runner."""
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "support"))
import census_plants  # noqa: E402
import stderr_plants  # noqa: E402

WAITS = ("compiler's descendant at the bound", "JVM's descendant at the bound", "runner ended at an outer bound")
# The runner of the outer bound's plant: this table's measuring of one program.
RUNNER = """import os, sys
from pathlib import Path
sys.path.insert(0, {here!r})
from generate import Cell
from observe import measure
work = Path.cwd() / "measure"
work.mkdir()
cell = Cell("M00", "C000", "Array.apply", "method parameter", "Array[Int]", "array")
measure(work, {{}}, {{"P00_00": cell}}, False, os.environ["TEQ"], os.environ["SL"], {{}})
"""
# What only an engine writes changes and the cell stays green: each form of tests/support/recorded_stderr.py the
# table's streams hold.
ENGINE = ("JDK frame line number", "panic thread number")
KINDS = ("panic exit", "panic site", "panic message", "second diagnostic", "stdout to stderr", "class marker position",
         "added stderr", "engine frame", "build directory", "machine directory", "another program's diagnostic",
         "listed scalac digest", "listed teq digest", *WAITS, *ENGINE, *stderr_plants.KINDS, *census_plants.KINDS)
# The gate's line runs one waiting plant (each waits its bound out), and no plant of a form of the recorded stream
# or of its census that adds a build of its own.
WHOLE_ONLY = (*WAITS[1:], *ENGINE, *stderr_plants.KINDS, *census_plants.KINDS)
# The changes of the program's JVM, which leave every other launch of java alone.
JVM = ("channel", "marker", "stderr", "home", "frames", "lines", "texts", "frame")


def forward(tool, change, args):
    if args == ["--version"] or (change.partition(":")[0] in JVM and "Launch" not in args):
        os.execv(tool, [tool, *args])
    proc = subprocess.run([tool, *args], capture_output=True)
    stdout, stderr, status = proc.stdout, proc.stderr, proc.returncode
    if change in ("101", "1", "site", "message", "thread"):
        if status:
            raise ValueError("panic control did not compile")
        # A recorded stream names no site and no thread's number: the same panic from another line of the
        # compiler's source, or on another thread, is the same observation, and another message is another.
        site = b"fixture.rs:2:7" if change == "site" else b"fixture.rs:1:1"
        thread = b"(2)" if change == "thread" else b"(1)"
        message = b"another message" if change == "message" else b"the message"
        stderr += b"thread 'main' " + thread + b" panicked at " + site + b":\n" + message + b"\n"
        status = int(change) if change.isdigit() else 101
    elif change == "diagnostic" and status == 1:
        path = Path(args[args.index("--diagnostics") + 1])
        records = [json.loads(line) for line in path.read_text().splitlines()]
        error = next((r for r in records if r["severity"] == "error"), None)
        if error is None:
            raise ValueError("the refusal control's build recorded no error")
        second = error | {"message": "second error\nsecond line", "shown": "second error\nsecond line"}
        records.insert(records.index(error) + 1, second)
        path.write_text("".join(json.dumps(r) + "\n" for r in records))
    elif change == "frames":
        # What the JDK's version decides in a trace: one more frame of its own, its own frames' line numbers.
        lines = stderr.decode().splitlines(keepends=True)
        frames = [i for i, line in enumerate(lines) if line.startswith("\tat ")]
        if not status or not frames:
            raise ValueError("the control did not fail with a trace")
        lines.insert(frames[0] + 1, "\tat java.base/java.lang.Thread.run(Thread.java:1)\n")
        stderr = re.sub(r"(?m)^(\tat [\w.]+/[^\n(]*\([^\n:)]*:)\d+\)$", r"\g<1>1)", "".join(lines)).encode()
    elif change == "lines":
        # The JDK's own frames at other lines of its sources, and nothing else.
        text = stderr.decode()
        changed = re.sub(r"(?m)^(\tat java\.base/[^\n(]*\([^\n:)]*:)\d+\)$", r"\g<1>1)", text)
        if not status or changed == text:
            raise ValueError(f"the control's trace has no frame of the JDK: {text}")
        stderr = changed.encode()
    elif change.startswith("texts"):
        if status or stderr:
            raise ValueError("unexpected control JVM streams")
        stderr = stderr_plants.written(change.partition(":")[2], tool)
    elif change == "frame":
        # A frame of java.base above the trace of a program that fails, outside the trace: the normaliser takes it,
        # the compared output leaves out a failing run's frames, and the census sees it.
        if not status or not stderr:
            raise ValueError("the control did not fail with a trace")
        stderr = b"\tat java.base/java.lang.Thread.run(Thread.java:1)\n" + stderr
    elif change in ("channel", "marker", "stderr", "home"):
        marker, payload = stdout.splitlines(keepends=True)
        if status or not marker.startswith(b"class=") or not payload or stderr:
            raise ValueError("unexpected control JVM streams")
        if change == "channel":
            stdout, stderr = marker, payload
        elif change == "marker":
            stdout = payload + marker
        elif change == "home":
            stderr = str(Path.home()).encode() + b"\n"
        else:
            stderr = b"additional stderr\n"
    sys.stdout.buffer.write(stdout)
    sys.stderr.buffer.write(stderr)
    return status


def plants(root, run, sample=False):
    """`sample`: the gate's line, which leaves out the kinds of WHOLE_ONLY."""
    from check import HERE, VERSION, parse, read_known, read_oracle, write_list
    from generate import generate, shapes
    from matrix_records import write_table
    from observe import BUILT, LIMITS, measure
    from transcript import digest, observation
    import waiting_plant

    root.mkdir()
    command = os.environ.get("TEQ", str(HERE.parents[1] / "target/release/teq"))
    binary = shutil.which(command)
    if not binary:
        raise FileNotFoundError(command)
    binary = str(Path(binary).resolve())
    library = Path(os.environ["SL"]).resolve()
    java = shutil.which("java")
    all_cells = {f"s{i:02d}/{n}": c for i, shape in enumerate(shapes) for n, c in generate(shape)[1].items()}
    scalac_digests = {}
    oracle = read_oracle(HERE / "scalac.jsonl", all_cells, scalac_digests)
    # Each control is the first listed cell of its kind: this compiler's fields are scalac's with the line's own
    # over them.
    listed = [(fields[0], parse(fields[-1]))
              for fields in (line.split("\t") for line in (HERE / "known.tsv").read_text().splitlines()[1:])]

    def first_listed(kind, wanted, shard=""):
        key = next((key for key, own in listed if key.startswith(shard) and wanted(oracle[key] | own, own)), None)
        if key is None:
            raise ValueError(f"no listed cell is {kind}: its plants have no control")
        return key

    def well(row, own):
        return row["build"] == BUILT and row["status"] == 0 and row["output"]

    runs = first_listed("a program that ends well", well)
    refused = first_listed("a program this compiler refuses", lambda row, own: isinstance(row["build"], dict))
    # Its trace is real: the JVM ends this compiler's program with an error and scalac's otherwise.
    failing = first_listed("a program this compiler builds and the JVM ends with an error",
                      lambda row, own: row["build"] == BUILT and own.get("status"))
    print(f"observation controls: {runs} ends well, {refused} is refused, {failing} fails at its run")

    def wrapper(directory, name, change, executable):
        path = directory / name
        cmd = shlex.join([sys.executable, str(Path(__file__).resolve()), executable, change])
        path.write_text('#!/bin/sh\nexec ' + cmd + ' "$@"\n')
        path.chmod(0o755)
        return str(path)

    controls = {}
    for group, key in (("panic", runs), ("refusal", refused), ("runtime", runs), ("failing", failing)):
        directory = root / group
        work = directory / "control"
        work.mkdir(parents=True)
        shard, n = key.split("/")
        shape_sources, shape_cells = generate(shapes[int(shard[1:])])
        cell = shape_cells[n]
        tool = wrapper(directory, "teq", "101", binary) if group == "panic" else binary
        row = measure(work, shape_sources, {n: cell}, False, tool, library, {}, complete=True)[n]
        # The scratch table holds scalac's own row of the cell, stages and all.
        with (HERE / "scalac.jsonl").open() as record:
            next(record)
            reference, = (parsed for parsed in map(parse, record) if parsed["id"] == key)
        del reference["id"]
        write_table(directory / "scalac.jsonl", VERSION, {key: reference})
        if write_list(directory / "known.tsv", {key: cell}, oracle, scalac_digests, {key: row}) != 1:
            raise ValueError(f"{key}: the control cell is not a listed one")
        controls[group] = directory, shard, shape_sources, cell, n, key, row

    cases = [
        ("panic exit", "panic", "1", {("build", "exit")}),
        ("panic site", "panic", "site", set()),
        ("panic message", "panic", "message", {("build", "stderr")}),
        ("second diagnostic", "refusal", "diagnostic", {("build", "diagnostics")}),
        ("stdout to stderr", "runtime", "channel", {("program", "stdout"), ("program", "stderr")}),
        ("class marker position", "runtime", "marker", {("program", "stdout")}),
        ("added stderr", "runtime", "stderr", {("program", "stderr")}),
        ("engine frame", "failing", "frames", set()),
        ("build directory", "runtime", None, set()),
        ("JDK frame line number", "failing", "lines", set()),
        ("panic thread number", "panic", "thread", set()),
    ]
    for name, group, change, fields in cases:
        if sample and name in WHOLE_ONLY:
            continue
        directory, shard, shape_sources, cell, n, key, control = controls[group]
        tools = root / name
        tools.mkdir()
        env = {}
        if group in ("panic", "refusal"):
            env["TEQ"] = wrapper(tools, "teq", change, binary)
        elif change:
            wrapper(tools, "java", change, java)
            env["PATH"] = str(tools) + os.pathsep + os.environ["PATH"]
        args = Namespace(bound=True, list=None, measure=None, claim=None, oracle=False, tenth=False, check=False)
        results = tools / "results"
        output = StringIO()
        with patch.dict(os.environ, env), redirect_stdout(output):
            status = run(args, results, directory, {shard: (shape_sources, {n: cell})})
        reason = f"{key}: stale teq observation"
        if status != int(bool(fields)) or (fields and reason not in output.getvalue()):
            raise ValueError(f"{name}: unexpected judge exit {status}: {output.getvalue()}")
        with (results / (shard + ".json")).open() as stream:
            next(stream)
            actual = parse(stream.read())[n]
        before = control
        changed = {(a["stage"], k) for a, b in zip(before["stages"], actual["stages"], strict=True)
                   for k in a if a[k] != b[k]}
        if changed != fields or observation(before)["rendering"] != observation(actual)["rendering"]:
            raise ValueError(f"{name}: expected {fields}, observed {changed}")
        if change == "1":
            if (before["stages"][0]["exit"], actual["stages"][0]["exit"]) != (101, 1):
                raise ValueError("panic exit changed without recording 101 and 1")
        if change == "diagnostic":
            for stages, count in ((before["stages"], 1), (actual["stages"], 2)):
                failed, = [s for s in stages if s["exit"] == 1]
                if sum(d["severity"] == "error" for d in failed["diagnostics"]) != count:
                    raise ValueError(f"expected {count} structured errors")
        print(f"plant {name}: {output.getvalue().splitlines()[-1]} (exit {status})")
        yield name

    # A stream that names a directory of this machine is not recorded: the run stops on it.
    directory, shard, shape_sources, cell, n, key, _ = controls["runtime"]
    tools = root / "machine directory"
    tools.mkdir()
    wrapper(tools, "java", "home", java)
    args = Namespace(bound=True, list=None, measure=None, claim=None, oracle=False, tenth=False, check=False)
    output = StringIO()
    try:
        with patch.dict(os.environ, {"PATH": str(tools) + os.pathsep + os.environ["PATH"]}), redirect_stdout(output):
            status = run(args, tools / "results", directory, {shard: (shape_sources, {n: cell})})
        refusal = output.getvalue() if status else ""
    except ValueError as error:
        refusal = str(error)
    if "an observed stage names" not in refusal:
        raise ValueError(f"{key}: a stream naming the home directory was recorded: {output.getvalue()}")
    print("plant machine directory: refused")
    yield "machine directory"

    # The census of the recorded streams (tests/support/normaliser_census.py), as the suite's own runs take it.
    if not sample:
        directory, shard, shape_sources, cell, n, key, _ = controls["failing"]

        def judged(suite, cell_key, work, env):
            args = Namespace(bound=True, list=None, measure=None, claim=None, oracle=False, tenth=False, check=False,
                             census=True)
            output = StringIO()
            with patch.dict(os.environ, env), redirect_stdout(output):
                status = run(args, work / "results", suite, {shard: (shape_sources, {n: cell})})
            return status, output.getvalue()

        def tools(work, name, change):
            work.mkdir(parents=True)
            wrapper(work, name, change, java)
            return {"PATH": str(work) + os.pathsep + os.environ["PATH"]}

        yield from census_plants.plants(root / "census", judged, (directory, key), tools)

    # A compiler, and the program's JVM, that leave a descendant holding both streams: the stage's bound bounds.
    directory, shard, shape_sources, cell, n, key, _ = controls["runtime"]
    for kind, name, limit, real, only, reason in (
            (WAITS[0], "teq", "build", binary, "build", "unexpected classification timed out"),
            (WAITS[1], "java", "cell", java, "Launch", "timed out after 1 seconds")):
        if sample and kind in WHOLE_ONLY:
            continue
        tools = root / kind
        planted = waiting_plant.lingering(tools, name, real, only)
        env = {"TEQ": planted} if name == "teq" else {"PATH": str(tools) + os.pathsep + os.environ["PATH"]}
        args = Namespace(bound=True, list=None, measure=None, claim=None, oracle=False, tenth=False, check=False)
        output = StringIO()
        with patch.dict(os.environ, env), patch.dict(LIMITS, {limit: 1}), waiting_plant.timed_stages() as seen, \
                redirect_stdout(output):
            status = run(args, tools / "results", directory, {shard: (shape_sources, {n: cell})})
        if status != 1 or reason not in output.getvalue():
            raise ValueError(f"{kind}: unexpected judge exit {status}: {output.getvalue()}")
        seconds = waiting_plant.waited(kind, seen, tools, name)
        print(f"plant {kind}: \"{reason}\", the stage {seconds:.2f} s at a bound of 1 s, its descendant gone "
              f"(exit {status})")
        yield kind
    # The runner ended by an outer bound, as the gate ends a line: the stage it started goes with it.
    if not sample:
        seconds = waiting_plant.outer_bound(WAITS[2], root / WAITS[2], RUNNER.format(here=str(HERE)))
        print(f"plant {WAITS[2]}: the runner ended {seconds:.2f} s after the outer bound's signal, its stage gone")
        yield WAITS[2]

    # What a program writes in the forms an engine also writes: the cell listed with every first text of
    # tests/support/stderr_plants.py reads stale with any one second text.
    if not sample:
        directory, shard, shape_sources, cell, n, key, _ = controls["runtime"]
        texts = root / "program texts"
        module = stderr_plants.module(texts / "module")

        def written(change, work):
            tools = work / "tools"
            tools.mkdir(parents=True)
            wrapper(tools, "java", change, java)
            return patch.dict(os.environ, {"PATH": str(tools) + os.pathsep + os.environ["PATH"],
                                           stderr_plants.MODULE: module})

        with written("texts", texts / "control"):
            row = measure(texts / "control", shape_sources, {n: cell}, False, binary, library, {}, complete=True)[n]
        shutil.copy(directory / "scalac.jsonl", texts / "scalac.jsonl")
        if write_list(texts / "known.tsv", {key: cell}, oracle, scalac_digests, {key: row}) != 1:
            raise ValueError(f"{key}: the control cell is not a listed one")
        args = Namespace(bound=True, list=None, measure=None, claim=None, oracle=False, tenth=False, check=False)
        for i, kind in enumerate(("", *stderr_plants.KINDS)):
            work = texts / f"plant {i}"
            output = StringIO()
            with written(("texts:" + kind).rstrip(":"), work), redirect_stdout(output):
                status = run(args, work / "results", texts, {shard: (shape_sources, {n: cell})})
            if not kind:
                if status:
                    raise ValueError(f"the control of a program's texts is not green: {output.getvalue()}")
                continue
            # The compared output holds the program's stderr as it was written, beside the digest.
            failures = [line for line in output.getvalue().splitlines() if line.startswith("FAIL ")]
            reasons = (f"FAIL {key}: stale teq observation", f"FAIL {key} output: expected")
            if status != 1 or len(failures) != 2 or not all(any(f.startswith(r) for f in failures) for r in reasons):
                raise ValueError(f"{kind}: unexpected judge exit {status}: {output.getvalue()}")
            print(f"plant {kind}: {key}: stale teq observation (exit {status})")
            yield kind

    # A program compiled beside another: an error added to the other's source changes the other's observation alone.
    shard = refused.split("/")[0]
    beside = first_listed("a program that ends well in the shape of the refused control", well, shard + "/")
    pair_sources, pair_cells = generate(shapes[int(shard[1:])])
    near, far = beside.split("/")[1], refused.split("/")[1]
    tools = root / "pair tools"
    tools.mkdir()
    together = {}
    for label, tool in (("plain", binary), ("changed", wrapper(tools, "teq", "diagnostic", binary))):
        work = root / ("pair " + label)
        work.mkdir()
        rows = measure(work, pair_sources, {near: pair_cells[near], far: pair_cells[far]}, False, tool, library, {},
                       complete=True)
        together[label] = {n: digest(row) for n, row in rows.items()}
    if together["plain"][near] != together["changed"][near] or together["plain"][far] == together["changed"][far]:
        raise ValueError(f"a program's observation follows another program's diagnostic: {together}")
    print("plant another program's diagnostic: the refused program's observation changed, its neighbour's did not")
    yield "another program's diagnostic"

    directory, *_, key, _ = controls["runtime"]
    lines = (directory / "known.tsv").read_text().splitlines()
    for column, side, value, reason in ((5, "scalac", None, "stale listed scalac observation"),
                                        (6, "teq", "not a digest", "invalid listed teq observation digest")):
        fields = lines[1].split("\t")
        fields[column] = value or ("0" if fields[column][0] != "0" else "1") + fields[column][1:]
        stale = root / (side + ".tsv")
        stale.write_text(lines[0] + "\n" + "\t".join(fields) + "\n")
        try:
            read_known(stale, {key}, oracle, scalac_digests, {})
        except ValueError as error:
            if f"{reason} for {key}" not in str(error):
                raise
        else:
            raise ValueError(f"{key}: accepted a changed listed {side} digest")
        yield f"listed {side} digest"


if __name__ == "__main__":
    sys.exit(forward(sys.argv[1], sys.argv[2], sys.argv[3:]))
