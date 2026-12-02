"""The plants of the stamp's witness (tests/support/record_inputs.py, Witness), run in a process of their own whose
code is no file of the tree: a module of the tree that the record's header does not digest, run only on a worker
thread while the witness watches; a file of the tree it does not digest, opened, or named in the arguments of a
process started; a module of the tree whose only running function was entered before the witness started; each
refuses the stamp by name. Reading a digested file is the control."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from program_observation import bounded
import record_inputs

LISTED = "stamp refused: undigested module on a worker thread"
OPENED = "stamp refused: undigested file opened"
NAMED = "stamp refused: undigested file named in a started process's arguments"
LAUNCHER = "stamp refused: the table's launcher opened"
BEFORE = "stamp refused: undigested module running at the start"
CONTROL = "stamp control"
KINDS = (LISTED, OPENED, NAMED, LAUNCHER, BEFORE, CONTROL)
# The gate's line runs the cheapest.
LINE = (OPENED,)

CHILD = r"""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
support, tree, record, version, unlisted, digested, launcher = sys.argv[1:8]
sys.path[:0] = [support]
import pending, record_inputs, witness_plants
version = json.loads(Path(version).read_text())

def stamped(action):
    witness = record_inputs.Witness(tree).start()
    try:
        action()
    finally:
        witness.stop()
    try:
        return [None, record_inputs.stamp(witness.inputs(), version, record)]
    except ValueError as error:
        return [str(error), None]

def on_a_worker():
    with ThreadPoolExecutor(1) as pool:
        pool.submit(pending.clean, "a note").result()

plants = {
    witness_plants.LISTED: lambda: stamped(on_a_worker),
    witness_plants.OPENED: lambda: stamped(Path(tree, unlisted).read_bytes),
    witness_plants.NAMED: lambda: stamped(lambda: subprocess.run([sys.executable, "-c", "", str(Path(tree, unlisted))],
                                                                 check=True, timeout=60)),
    witness_plants.LAUNCHER: lambda: stamped(Path(tree, launcher).read_bytes),
    witness_plants.BEFORE: lambda: witness_plants.holding(lambda: stamped(lambda: None)),
    witness_plants.CONTROL: lambda: stamped(Path(tree, digested).read_bytes),
}
print(json.dumps({kind: plants[kind]() for kind in sys.argv[8:]}))
"""


def holding(action):
    """A function of this module (undigested) that is running while `action` starts the witness."""
    return action()


def seen(refusal, path):
    """How a refusal says the recording read `path`: the parenthesis after its name, or nothing."""
    start = refusal.find(path + " (")
    return refusal[start + len(path) + 2:refusal.index(")", start)].split(", ") if start >= 0 else []


def plants(suite, version, sample=False, record="scalac.jsonl", digested="generate.py"):
    """`version`: the table's header, whose inputs the stamp checks; `record` and `digested`, a file of the table that
    it digests, by their names in the table's directory."""
    support = Path(__file__).resolve().parent
    tree = support.parents[1]
    record = f"tests/{suite}/{record}"
    listed, unlisted, digested = "tests/support/pending.py", f"tests/{suite}/known.tsv", f"tests/{suite}/{digested}"
    me = Path(__file__).resolve().relative_to(tree).as_posix()
    launcher = record_inputs.declared(tree / "tests" / suite)["launcher"][0]
    for path in (listed, unlisted, me, launcher):
        if path in version["inputs"]:
            raise ValueError(f"witness plant: {path} is digested")
    kinds = LINE if sample else KINDS
    with TemporaryDirectory() as scratch:
        header = Path(scratch) / "version.json"
        header.write_text(json.dumps(version))
        status, timed_out, stdout, stderr = bounded(
            [sys.executable, "-c", CHILD, str(support), str(tree), record, str(header), unlisted, digested, launcher,
             *kinds], 120)
    if status or timed_out or stderr:
        raise ValueError(f"witness plants: exit {status}{', timed out' if timed_out else ''}: {stderr.decode()[-2000:]}")
    results = json.loads(stdout)
    expected = {LISTED: (listed, "a function of it ran"), OPENED: (unlisted, "opened"),
                NAMED: (unlisted, "named in a started process's arguments"), LAUNCHER: (launcher, "opened"),
                BEFORE: (me, "a function of it ran")}
    for kind in kinds:
        refusal, count = results[kind]
        if kind == CONTROL:
            if refusal is not None:
                raise ValueError(f"witness control: {refusal}")
            print(f"plant {CONTROL}: the stamp accepts {count} observed inputs, each digested")
        else:
            path, how = expected[kind]
            if refusal is None or not refusal.startswith(f"the stamp of {record} is refused") or how not in seen(refusal, path):
                raise ValueError(f"witness plant {kind}: expected the stamp refused naming {path} ({how}), got {refusal}")
            print(f"plant {kind}: {refusal}")
        yield kind
