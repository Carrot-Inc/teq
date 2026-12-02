"""The plants of a record bound to its inputs (tests/support/record_inputs.py): in a copy of the tree, one byte of one
input changed and the record kept, the table's own run.sh in a form ends as the table's named failure, status 1,
its last line naming the input and the command that records the table again; the copy restored verifies its record
in the same form (--verify-record) and ends well. A table names its record and the variable that names its library
jar where they are not scalac.jsonl and SL.

The table's declaration of its inputs is one of them (a kind of each table's own); the whole form also declares a
fourth table beside it, whose record binds through the module while the table's stays bound as it was, and changes
one byte of each other table's declaration, under which the table's stays bound as it was."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from program_observation import bounded
import record_inputs

CONTROL = "bound record control"
COPY = "binding plant: a module loaded from the real tree"
FOURTH = "bound record: a fourth table declared"
OTHERS = "bound record: another table's declaration changed"
DECLARATION_KINDS = (FOURTH, OTHERS)
# The fourth table, beside the table in the copy: a module it observes that imports a shared module of its own
# recording, the runner that stamps and verifies its record, its launcher.
FOURTH_TABLE = "fourth-table"
FOURTH_FILES = {
    "observe.py": "import classdiff\n",
    "run.py": '''import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "tests/support")]
import record_inputs

VERSION = {"format": 1, "inputs": record_inputs.digests(HERE)}
RECORD = HERE / record_inputs.declared(HERE)["record"]
if sys.argv[1:] == ["--stamp"]:
    RECORD.write_text(json.dumps(VERSION) + "\\n")
else:
    try:
        count = record_inputs.verify(RECORD, VERSION, "tests/fourth-table/run.sh --stamp")
    except ValueError as error:
        sys.exit(f"FAIL fourth-table: {error}")
    print(f"fourth-table: tests/fourth-table/scalac.jsonl is bound to its {count} inputs")
''',
    "run.sh": 'cd "$(dirname "$0")/../.." || exit 1\nexec python3 tests/fourth-table/run.py "$@"\n',
    record_inputs.DECLARATION: json.dumps({
        "record": "scalac.jsonl", "observing": ["observe.py"], "recording": ["tests/support/classdiff.py"],
        "recorded with": ["tests/fourth-table/run.py", "tests/support/record_inputs.py"],
        "launcher": ["tests/fourth-table/run.sh"], "trace": "run.py", "bound": []}, indent=1) + "\n",
}
# The shared module the copy check's plant links to the real tree in place of its copy.
LINKED = "tests/support/recorded_stderr.py"
LIMIT = 120
LIBRARY_KIND = "stale record: library jar"


def linked_tree(destination, source, copied):
    """A tree at `destination` whose entries link to `source`'s, but the paths `copied` (from the tree's root): each a
    copy of its own, and every directory above one a directory of its own."""
    def fill(target, origin, wanted):
        target.mkdir()
        heads = {}
        for path in wanted:
            heads.setdefault(path.parts[0], []).append(Path(*path.parts[1:]) if len(path.parts) > 1 else None)
        for entry in origin.iterdir():
            place = target / entry.name
            rest = heads.get(entry.name)
            if rest is None:
                place.symlink_to(entry)
            elif None in rest:
                if entry.is_dir():
                    shutil.copytree(entry, place, ignore=shutil.ignore_patterns("__pycache__"))
                else:
                    shutil.copy2(entry, place)
            else:
                fill(place, entry, rest)

    fill(destination, source, [Path(path) for path in copied])


def changed(path, old, new):
    data = path.read_bytes()
    if len(old) != len(new) or sum(a != b for a, b in zip(old, new)) != 1 or data.count(old) != 1:
        raise ValueError(f"binding plant: {path.name} holds {old!r} not once, or the change is not one byte")
    return data, data.replace(old, new)


@contextmanager
def library(directory, variable="SL"):
    """A copy of the scala-library jar with one byte changed, as `variable`."""
    real = Path(os.environ[variable])
    data = bytearray(real.read_bytes())
    data[len(data) // 2] ^= 1
    planted = directory / real.name
    planted.write_bytes(data)
    previous = os.environ[variable]
    os.environ[variable] = str(planted)
    try:
        yield
    finally:
        os.environ[variable] = previous


def launched(run_sh, form, tree, copy):
    """The run of a form in the copy, which ends with a line on its stderr for each module it loaded from `tree`
    outside `copy` (record_inputs.loaded_outside)."""
    status, timed_out, stdout, stderr = bounded(
        ["env", f"{record_inputs.COPY}={copy}", f"{record_inputs.TREE}={tree}", "bash", str(run_sh), *form], LIMIT)
    last = (stdout.decode().splitlines() or [""])[-1]
    return status, timed_out, last, stderr.decode()


def plants(root, suite, kinds, forms, line_kind, sample, again, record="scalac.jsonl", variable="SL", linked=LINKED):
    """`kinds`: each kind of input by name, with the file's path from the tree's root and one byte changed in it
    (`LIBRARY_KIND` changes the jar `variable` names); `forms`: the arguments of the gate's line and of the whole; the
    line runs `line_kind` and the control in its own form, the whole every kind and the control in both; `linked`: a
    shared module the table's runs load."""
    here = Path(__file__).resolve().parents[1] / suite
    tree = here.parents[1]
    record = f"tests/{suite}/{record}"
    chosen = {line_kind: kinds[line_kind]} if sample else kinds
    run_forms = [forms["line"]] if sample else [forms["line"], forms["whole"]]
    others = [] if sample else [path.relative_to(tree).as_posix()
                                for path in sorted(tree.glob(f"tests/*/{record_inputs.DECLARATION}"))
                                if path.parent != here]
    if (tree / "tests" / FOURTH_TABLE).exists():
        raise ValueError(f"binding plant: the tree has a directory tests/{FOURTH_TABLE}, the fourth table's place")
    controls = {}
    with TemporaryDirectory(dir=root) as scratch:
        copy = Path(scratch) / "tree"
        # Every module of the shared directories and of those the table's modules add to the import path is a copy of
        # its own: a module reached through a link would name the real tree as its own place, and the directories it
        # adds to the import path with it.
        directories = {*(tree / directory for directory in record_inputs.SHARED),
                       *(directory for module in sorted(here.glob("*.py"))
                         for directory in record_inputs.import_directories(module, tree))}
        modules = [path.relative_to(tree).as_posix() for directory in sorted(directories)
                   for path in sorted(directory.glob("*.py"))]
        linked_tree(copy, tree, [f"tests/{suite}", *modules, *others,
                                 *(path for path, _, _ in kinds.values() if path and path not in modules)])
        run_sh = copy / "tests" / suite / "run.sh"
        for form in run_forms:
            for kind, (path, old, new) in chosen.items():
                if kind == LIBRARY_KIND:
                    moved = record_inputs.LIBRARY
                    with library(Path(scratch), variable):
                        status, timed_out, last, stderr = launched(run_sh, form, tree, copy)
                else:
                    moved = path
                    target = copy / path
                    if target.is_symlink() or not target.resolve().is_relative_to(copy.resolve()):
                        raise ValueError(f"binding plant: {path} is not a copy of its own")
                    data, planted = changed(target, old, new)
                    target.write_bytes(planted)
                    try:
                        status, timed_out, last, stderr = launched(run_sh, form, tree, copy)
                    finally:
                        target.write_bytes(data)
                expected = (f"FAIL {suite}: {record} is stale: {moved} changed since it was recorded; "
                            f"record it again: {again}")
                if (status, timed_out, last, stderr) != (1, False, expected, ""):
                    raise ValueError(f"binding plant {kind} ({' '.join(form)}): expected exit 1 and {expected!r}, got "
                                     f"exit {status}{', timed out' if timed_out else ''}: {last!r} {stderr[-2000:]}")
                print(f"plant {kind} ({' '.join(form)}): {last}")
                yield kind
            status, timed_out, last, stderr = launched(run_sh, [*form, "--verify-record"], tree, copy)
            if status or timed_out or stderr or not last.startswith(f"{suite}: {record} is bound to its "):
                raise ValueError(f"binding control ({' '.join(form)}): exit {status}"
                                 f"{', timed out' if timed_out else ''}: {last!r} {stderr[-2000:]}")
            print(f"{CONTROL} ({' '.join(form)}): {last}")
            controls[tuple(form)] = last
            yield CONTROL
        if not sample:
            yield from linked_plant(copy, tree, run_sh, forms["whole"], linked)
            bound = controls[tuple(forms["whole"])]
            yield from fourth_table(copy, tree, run_sh, forms["whole"], bound)
            yield from other_declarations(copy, tree, run_sh, forms["whole"], bound, others)


def still_bound(copy, tree, run_sh, form, bound, kind, plant):
    status, timed_out, last, stderr = launched(run_sh, [*form, "--verify-record"], tree, copy)
    if (status, timed_out, last, stderr) != (0, False, bound, ""):
        raise ValueError(f"{kind} ({plant}): expected exit 0 and {bound!r}, got exit {status}"
                         f"{', timed out' if timed_out else ''}: {last!r} {stderr[-2000:]}")
    return last


def fourth_table(copy, tree, run_sh, form, bound):
    """A fourth table declared in a directory of its own beside the table: its record, stamped through the module,
    verifies bound to its inputs, and the table's verifies as its control did (`bound`)."""
    fourth = copy / "tests" / FOURTH_TABLE
    fourth.mkdir()
    try:
        for name, text in FOURTH_FILES.items():
            (fourth / name).write_text(text)
        stamped = launched(fourth / "run.sh", ["--stamp"], tree, copy)
        verified = launched(fourth / "run.sh", [], tree, copy)
        own = f"{FOURTH_TABLE}: tests/{FOURTH_TABLE}/scalac.jsonl is bound to its "
        if stamped[:2] != (0, False) or stamped[3] or verified[:2] != (0, False) or verified[3] \
                or not verified[2].startswith(own):
            raise ValueError(f"{FOURTH}: expected its record stamped and {own}..., got exit {stamped[0]}: "
                             f"{stamped[2]!r} {stamped[3][-1000:]}, then exit {verified[0]}: {verified[2]!r} "
                             f"{verified[3][-1000:]}")
        last = still_bound(copy, tree, run_sh, form, bound, FOURTH, verified[2])
    finally:
        shutil.rmtree(fourth)
    print(f"plant {FOURTH}: {verified[2]}; {last}")
    yield FOURTH


def other_declarations(copy, tree, run_sh, form, bound, others):
    """Each other table's declaration changed in turn by one byte (a space after its end: the same entries): the
    table's record verifies as its control did (`bound`)."""
    if not others:
        raise ValueError(f"{OTHERS}: the tree holds no other table's declaration")
    for path in others:
        target = copy / path
        if target.is_symlink() or not target.resolve().is_relative_to(copy.resolve()):
            raise ValueError(f"binding plant: {path} is not a copy of its own")
        data = target.read_bytes()
        target.write_bytes(data + b" ")
        try:
            last = still_bound(copy, tree, run_sh, form, bound, OTHERS, path)
        finally:
            target.write_bytes(data)
        print(f"plant {OTHERS} ({path}): {last}")
        yield OTHERS


def linked_plant(copy, tree, run_sh, form, linked=LINKED):
    """One shared module of the copy linked to the real tree's: the run in the copy names it on its stderr."""
    target, real = copy / linked, (tree / linked).resolve()
    data = target.read_bytes()
    target.unlink()
    target.symlink_to(real)
    try:
        status, timed_out, last, stderr = launched(run_sh, [*form, "--verify-record"], tree, copy)
    finally:
        target.unlink()
        target.write_bytes(data)
    expected = f"binding plant: {Path(linked).stem} was loaded from {real}, outside the copy"
    if expected not in stderr.splitlines():
        raise ValueError(f"{COPY}: expected {expected!r} on the run's stderr, got exit {status}: {stderr[-2000:]!r}")
    print(f"plant {COPY}: {expected}")
    yield COPY
