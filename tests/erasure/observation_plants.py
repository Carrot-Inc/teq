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

WAITS = ("compiler's descendant at the bound", "JVM's descendant at the bound", "node's descendant at the bound",
         "runner ended at an outer bound")
# The runner of the outer bound's plant: this table's runner judging one program that its compiler checks.
RUNNER = """import sys
from argparse import Namespace
from pathlib import Path
sys.path.insert(0, {here!r})
from run import run
args = Namespace(check=None, measure=None, oracle=False, tenth=False, write_known=None, write_oracle=None, bound=True)
run(args, [("planted", ("row", "check", 0, "row"), "class Probe\\n")], Path.cwd(), Path.cwd())
"""
# What only an engine writes changes and the cell stays green: each form of tests/support/recorded_stderr.py the
# table's streams hold.
ENGINE = ("node internal frame", "node version", "panic thread number")
PICKLE_WAIT = "pickle reader's descendant at the bound"
KINDS = ("panic exit", "panic site", "panic message", "second diagnostic", "added stderr", "engine frames",
         "program's own error", "machine directory", "another program's diagnostic", "listed scalac digest",
         "listed teq digest", "pickle read while listed", "pickle refusal changed", "pickle verdict outside its form",
         PICKLE_WAIT, *WAITS, *ENGINE, *stderr_plants.KINDS, *stderr_plants.COPIES, *census_plants.KINDS)
# The gate's line runs one waiting plant (each waits its bound out), and no plant of a form of the recorded stream
# or of its census that adds a build of its own.
WHOLE_ONLY = (*WAITS[1:], *ENGINE, *stderr_plants.KINDS, *stderr_plants.COPIES, *census_plants.KINDS)


def forward(tool, change, args):
    if change.startswith("pickle ") and "gate" in args:
        # In the place of the reader of pickles alone (its main class is `gate`): a verdict for its one job.
        name = Path(args[-1]).read_text().split("\t")[1]
        sys.stdout.write({"pickle read": f"ok {name}\n", "pickle line": f"FAIL {name}\nanother refusal\n",
                          "pickle form": "neither verdict\n"}[change])
        return 0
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
    elif change == "stderr":
        stderr += b"additional stderr\n"
    elif change == "home":
        stderr += str(Path.home()).encode() + b"\n"
    elif change == "frame":
        stderr += b"\tat java.base/java.lang.Thread.run(Thread.java:1)\n"
    elif change in ("engine", "node frames", "node version", "program"):
        text = changed = stderr.decode()
        if change in ("engine", "node frames"):
            # What node's version decides: its own frames' positions, one frame fewer, its closing line.
            changed = re.sub(r"(\(node:[^)\n]*?):\d+:\d+\)", r"\1:1:1)", changed)
            changed = re.sub(r"\n    at [^\n]*\(node:[^\n]*\)", "", changed, count=1)
        if change in ("engine", "node version"):
            changed = re.sub(r"Node\.js v[\d.]+", "Node.js v0.0.0", changed)
        if change == "program":
            changed = re.sub(r"(?m)^(\w*Error: .*)$", r"\1 (planted)", text, count=1)
        if changed == text:
            raise ValueError(f"the control's stderr has nothing of the {change} to change: {text}")
        stderr = changed.encode()
    elif change.startswith("texts"):
        if status or stderr:
            raise ValueError("unexpected control JVM streams")
        stderr = stderr_plants.written(change.partition(":")[2], tool)
    elif change.startswith("copies"):
        if status or stderr:
            raise ValueError("unexpected control JVM streams")
        stderr = stderr_plants.copied(change.partition(":")[2])
    sys.stdout.buffer.write(stdout)
    sys.stderr.buffer.write(stderr)
    return status


def plants(root, run, sample=False, pickles=True):
    """`sample`: the gate's line, which runs one waiting plant. `pickles`: the plants of scalac's reader of pickles
    too; they compile the reader."""
    from matrix_records import parse, write_table
    from observe import LIMITS
    from program_observation import sha256 as digest
    from row_cases import audit_rows, cases, collect
    import row_cases
    from run import HERE, LIST_HEADER, VERSION, known_line, payload
    import waiting_plant

    root.mkdir()
    command = os.environ.get("TEQ", str(HERE.parents[1] / "target/release/teq"))
    binary = shutil.which(command)
    if not binary:
        raise FileNotFoundError(command)
    binary = str(Path(binary).resolve())
    library = os.environ["SL"]
    real = {name: shutil.which(name) for name in ("java", "node")}
    probes = {case[0]: case for case in cases()}
    audit = audit_rows(HERE / "rows.tsv")
    with (HERE / "scalac.jsonl").open() as record:
        next(record)
        scalac = {row.pop("id"): row for row in map(parse, record)}

    def wrapper(directory, name, change, executable):
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / name
        cmd = shlex.join([sys.executable, str(Path(__file__).resolve()), executable, change])
        path.write_text('#!/bin/sh\nexec ' + cmd + ' "$@"\n')
        path.chmod(0o755)
        return str(path)

    module = None if sample else stderr_plants.module(root / "module")

    def tools(directory, name, change):
        """The environment in which `name` (teq, java or node) is the real one with `change`."""
        if name == "teq":
            return {"TEQ": wrapper(directory, "teq", change, binary)}
        wrapper(directory, name, change, real[name])
        named = {stderr_plants.MODULE: module} if change.startswith("texts") else {}
        return {"PATH": str(directory) + os.pathsep + os.environ["PATH"], **named}

    def judged(suite, keys, work, env, census=False):
        args = Namespace(check=None, measure=None, oracle=False, tenth=False, write_known=None, write_oracle=None,
                         bound=True, census=census)
        output = StringIO()
        with patch.dict(os.environ, env), redirect_stdout(output):
            status = run(args, [probes[key] for key in keys], suite, work)
        return status, output.getvalue()

    # Each control is the first listed row of its kind, listed again in a scratch table with scalac's own row of it.
    listed = [(fields[0], probes[fields[0]][1][1].split()[0], json.loads(fields[7]))
              for fields in (line.split("\t") for line in (HERE / "known.tsv").read_text().splitlines()[1:])
              if fields[0] in probes]

    def first_listed(kind, wanted):
        key = next((key for key, engine, row in listed if wanted(engine, row)), None)
        if key is None:
            raise ValueError(f"no listed row is {kind}: its plants have no control")
        return key

    runs = first_listed("a JVM program that ends well",
                   lambda engine, row: engine == "jvm" and row.get("build") == "built" and row.get("status") == 0)
    refused = first_listed("a JVM program this compiler refuses",
                      lambda engine, row: engine == "jvm" and isinstance(row.get("build"), dict))
    throws = first_listed("a JavaScript program that ends with an error",
                     lambda engine, row: engine == "js" and row.get("build") == "built" and row.get("status"))
    unread = first_listed("a program whose pickles scalac refuses to read",
                          lambda engine, row: engine == "fromtasty" and isinstance(row.get("pickles"), list))
    print(f"observation controls: {runs} ends well, {refused} is refused, {throws} throws on JavaScript"
          + (f", {unread} is a pickle scalac refuses" if pickles else ""))
    controls = {}
    for group, key, name, change in (("panic", runs, "teq", "101"), ("refusal", refused, None, None),
                                     ("runtime", runs, None, None), ("node", throws, None, None),
                                     ("pickles", unread, None, None), ("texts", runs, "java", "texts"),
                                     ("copies", runs, "java", "copies")):
        if (group == "pickles" and not pickles) or (group in ("texts", "copies") and sample):
            continue
        suite = root / group
        suite.mkdir()
        env = tools(suite / "tools", name, change) if name else {}
        with patch.dict(os.environ, env):
            row = collect(suite / "control" / "rows", [probes[key]], False, library, env.get("TEQ", binary), {})[key]
        ref = scalac[key]
        write_table(suite / "scalac.jsonl", VERSION, {key: ref})
        line = known_line(key, payload(ref), payload(row), audit, (digest(ref), digest(row)))
        (suite / "known.tsv").write_text(LIST_HEADER + "\n" + line + "\n")
        shutil.copy(HERE / "rows.tsv", suite / "rows.tsv")
        status, output = judged(suite, [key], suite / "green", env)
        if status:
            raise ValueError(f"{group}: the control is not green: {output}")
        if group == "copies" and row["stages"][-1]["stderr"] != stderr_plants.COPIED:
            raise ValueError(f"the copies were not written or not normalised: {row['stages'][-1]['stderr']!r}")
        controls[group] = suite, key

    stale = "{}: stale teq observation"
    for kind, group, name, change, red in (
            ("panic exit", "panic", "teq", "1", True),
            ("panic site", "panic", "teq", "site", False),
            ("panic message", "panic", "teq", "message", True),
            ("second diagnostic", "refusal", "teq", "diagnostic", True),
            ("added stderr", "runtime", "java", "stderr", True),
            ("engine frames", "runtime", "java", "frame", False),
            ("engine frames", "node", "node", "engine", False),
            ("program's own error", "node", "node", "program", True),
            ("node internal frame", "node", "node", "node frames", False),
            ("node version", "node", "node", "node version", False),
            ("panic thread number", "panic", "teq", "thread", False),
            # What a program writes in the forms an engine also writes: the cell listed with every first text of
            # tests/support/stderr_plants.py reads stale with any one second text.
            *((kind, "texts", "java", "texts:" + kind, True) for kind in stderr_plants.KINDS),
            # The limit: a program's own copy of an engine's line, changed in its varying part, is not seen.
            *((kind, "copies", "java", "copies:" + kind, False) for kind in stderr_plants.COPIES)):
        if sample and kind in WHOLE_ONLY:
            continue
        suite, key = controls[group]
        # A directory of PATH names no colon.
        work = root / f"{group} {change}".replace(":", "-")
        status, output = judged(suite, [key], work / "run", tools(work / "tools", name, change))
        failures = [line for line in output.splitlines() if line.startswith("FAIL ")]
        # Only the listed digest sees these: every compared field of the cell is as it was.
        if status != int(red) or len(failures) != int(red) or (red and stale.format(key) not in failures[0]):
            raise ValueError(f"{kind}: unexpected judge exit {status}: {output}")
        print(f"plant {kind} ({name}): {output.splitlines()[-1]} (exit {status})")
        yield kind

    # scalac reading this compiler's pickles: the reader's verdict is the observation, and it has two forms.
    suite, key = controls["pickles"] if pickles else (None, None)
    for kind, change, reason in (("pickle read while listed", "pickle read", "became equal while listed"),
                                 ("pickle refusal changed", "pickle line", "unexpected ['pickles']"),
                                 ("pickle verdict outside its form", "pickle form", "outside its two verdicts")
                                 ) if pickles else ():
        work = root / change
        status, output = judged(suite, [key], work / "run", tools(work / "tools", "java", change))
        if status != 1 or reason not in output or key not in output:
            raise ValueError(f"{kind}: unexpected judge exit {status}: {output}")
        print(f"plant {kind}: {reason} (exit {status})")
        yield kind
    # The reader of pickles leaving a descendant that holds both its streams: its run's bound bounds.
    if pickles:
        kind = PICKLE_WAIT
        directory = root / kind
        waiting_plant.lingering(directory / "tools", "java", real["java"], only="gate")
        env = {"PATH": str(directory / "tools") + os.pathsep + os.environ["PATH"]}
        with patch.object(row_cases, "READ_SECONDS", 1), waiting_plant.timed_stages() as seen:
            status, output = judged(suite, [key], directory / "run", env)
        if status != 1 or "timed out after 1 seconds" not in output:
            raise ValueError(f"{kind}: unexpected judge exit {status}: {output}")
        seconds = waiting_plant.waited(kind, seen, directory / "tools", "java")
        print(f"plant {kind}: timed out after {seconds:.2f} s at a bound of 1 s, its descendant gone (exit {status})")
        yield kind

    # A stream that names a directory of this machine is not recorded: the run stops on it.
    suite, key = controls["runtime"]
    work = root / "runtime home"
    try:
        status, output = judged(suite, [key], work / "run", tools(work / "tools", "java", "home"))
        refusal = output if status else ""
    except ValueError as error:
        refusal = str(error)
    if "an observed stage names" not in refusal:
        raise ValueError(f"{key}: a stream naming the home directory was recorded")
    print("plant machine directory: refused")
    yield "machine directory"

    # The census of the recorded streams (tests/support/normaliser_census.py), as the suite's own runs take it.
    if not sample:
        yield from census_plants.plants(root / "census", lambda suite, key, work, env: judged(suite, [key], work, env, True),
                                        controls["runtime"], tools)

    # A compiler, and the program's JVM or node, that leave a descendant holding both streams: the stage's bound
    # bounds.
    timed_out = "unexpected ['compiler_failure']: {'compiler_failure': 'timed out'"
    for kind, group, name, limit, reason in (
            (WAITS[0], "runtime", "teq", "build", timed_out),
            (WAITS[1], "runtime", "java", "cell", "timed out after 1 seconds"),
            (WAITS[2], "node", "node", "cell", "timed out after 1 seconds")):
        if sample and kind in WHOLE_ONLY:
            continue
        suite, key = controls[group]
        directory = root / kind
        planted = waiting_plant.lingering(directory / "tools", name, binary if name == "teq" else real[name])
        env = {"TEQ": planted} if name == "teq" else {"PATH": str(directory / "tools") + os.pathsep + os.environ["PATH"]}
        with patch.dict(LIMITS, {limit: 1}), waiting_plant.timed_stages() as seen:
            status, output = judged(suite, [key], directory / "run", env)
        if status != 1 or reason not in output:
            raise ValueError(f"{kind}: unexpected judge exit {status}: {output}")
        seconds = waiting_plant.waited(kind, seen, directory / "tools", name)
        print(f"plant {kind}: timed out after {seconds:.2f} s at a bound of 1 s, its descendant gone (exit {status})")
        yield kind
    # The runner ended by an outer bound, as the gate ends a line: the stage it started goes with it.
    if not sample:
        seconds = waiting_plant.outer_bound(WAITS[3], root / WAITS[3], RUNNER.format(here=str(HERE)))
        print(f"plant {WAITS[3]}: the runner ended {seconds:.2f} s after the outer bound's signal, its stage gone")
        yield WAITS[3]

    # Two programs built together, where programs still share a build (a batch of the matrix): an error added to one's
    # diagnostics changes that program's observation alone.
    from generate import cases as matrix_cases
    from observe import measure
    matrix = list(matrix_cases())
    known_cells = {line.split("\t")[0]: json.loads(line.split("\t")[7])
                   for line in (HERE / "known.tsv").read_text().splitlines()[1:]}
    refused_cell = next(case for case in matrix if isinstance(known_cells.get(case[0], {}).get("build"), dict))
    built_cell = next(case for case in matrix if case[0] not in known_cells)
    together = {}
    for label, env in (("plain", {}), ("changed", tools(root / "pair tools", "teq", "diagnostic"))):
        rows = measure(root / ("pair " + label), [refused_cell, built_cell], False, env.get("TEQ", binary), library,
                       library, {})
        if rows[built_cell[0]].get("build") != "built" or not isinstance(rows[refused_cell[0]].get("build"), dict):
            raise ValueError(f"the pair's controls are not one built and one refused program: {rows}")
        together[label] = {key: digest(row) for key, row in rows.items()}
    if (together["plain"][built_cell[0]] != together["changed"][built_cell[0]]
            or together["plain"][refused_cell[0]] == together["changed"][refused_cell[0]]):
        raise ValueError(f"a program's observation follows another program's diagnostic: {together}")
    print(f"plant another program's diagnostic: in one batch of the matrix, {refused_cell[0]}'s observation changed, "
          f"its neighbour {built_cell[0]}'s did not")
    yield "another program's diagnostic"

    suite, key = controls["runtime"]
    lines = (suite / "known.tsv").read_text().splitlines()
    for column, side, value, reason in ((5, "scalac", None, "stale listed scalac observation"),
                                        (6, "teq", "not a digest", "invalid listed teq observation digest")):
        fields = lines[1].split("\t")
        fields[column] = value or ("0" if fields[column][0] != "0" else "1") + fields[column][1:]
        changed = root / ("listed " + side)
        shutil.copytree(suite, changed, ignore=shutil.ignore_patterns("control", "green", "tools"))
        (changed / "known.tsv").write_text(lines[0] + "\n" + "\t".join(fields) + "\n")
        status, output = judged(changed, [key], changed / "run", {})
        if status != 1 or f"{reason} for {key}" not in output:
            raise ValueError(f"{key}: accepted a changed listed {side} digest: {output}")
        print(f"plant listed {side} digest: refused")
        yield f"listed {side} digest"


if __name__ == "__main__":
    sys.exit(forward(sys.argv[1], sys.argv[2], sys.argv[3:]))
