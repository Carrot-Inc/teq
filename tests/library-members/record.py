"""Publish named measurements together, preserving the other fixtures in each reviewed table."""
import difflib
import fcntl
import os
import shutil
import tempfile
from heapq import merge
from pathlib import Path

from check import KNOWN_HEADER, STAGE_HEADER, clients
from fixtures import HERE, ROOT, unrecorded
from observe import RECORDS, SCALAC, fixture_inputs, json_text
from profile_members import DEFECT_HEADER, FAMILY_HEADER, POOL_HEADER, table_lines
import record_inputs


# Each input of the recorder by its digest (tests/support/record_inputs.py), as every record file was last proved to
# be scalac's under them: written by the whole oracle check that finds no row moved, or by the whole oracle record,
# and by nothing else.
STAMP = "recorder.json"
FORMAT = 1
PROVE = "tests/library-members/run.sh --oracle --check --stamp"
RECORD_ALL = "tests/library-members/run.sh --oracle --measure --stamp"
AGAIN = f"{PROVE}, or record every fixture again: {RECORD_ALL}"


TABLES = {"known.tsv": ("observed.tsv", KNOWN_HEADER), "stages.tsv": ("stages.tsv", STAGE_HEADER),
          "unresolved.tsv": ("unresolved.tsv", POOL_HEADER), "oracle-defects.tsv": ("oracle-defects.tsv", DEFECT_HEADER),
          "families.tsv": ("families.tsv", FAMILY_HEADER)}


def version():
    """The stamp the records are bound to: each input of the recorder, found and digested, and the library jar."""
    return {"format": FORMAT, "scalac": SCALAC, "inputs": record_inputs.digests(HERE, os.environ["LIBRARY_MEMBERS_SL"])}


def proved_recorder(suite=HERE):
    path = suite / STAMP
    if not path.is_file():
        raise ValueError(f"no {STAMP} beside the records: {PROVE}")
    try:
        record_inputs.header(path)
    except ValueError:
        raise ValueError(f"malformed {STAMP}: {PROVE}") from None
    return record_inputs.verify(path, version(), AGAIN)


def covered(cases):
    """The files the records bind by other means: each fixture's inputs, by its record's header, and the records."""
    return {*(path.relative_to(ROOT).as_posix() for case in cases.values() for path in fixture_inputs(case)),
            *(f"{HERE.relative_to(ROOT).as_posix()}/{RECORDS}/{name}.jsonl" for name in cases)}


def stamp(recorded, witness, cases):
    """Writes the stamp `recorded` while its inputs are as they were at the run's start and the run read nothing of
    the tree that it, a record's header or the records do not bind; else the stamp is refused by name. Returns how
    many files of the tree the run read."""
    moved = [path for path, digest in recorded["inputs"].items() if path != record_inputs.LIBRARY
             and record_inputs.sha256((ROOT / path).read_bytes()) != digest]
    if moved:
        raise ValueError(f"the recorder changed during the run: {', '.join(moved)}: {PROVE}")
    witness.stop()
    count = record_inputs.stamp(witness.inputs(), recorded, f"{HERE.relative_to(ROOT).as_posix()}/{STAMP}",
                                covered(cases))
    ready = HERE / ("." + STAMP)
    ready.write_text(json_text(recorded) + "\n")
    ready.replace(HERE / STAMP)
    return count


def publish_records(directory):
    """Every record file of `directory` in the reviewed records' place; a file of equal bytes is not rewritten."""
    rewritten = 0
    for path in sorted(directory.glob("*.jsonl")):
        target = HERE / RECORDS / path.name
        if not target.is_file() or target.read_bytes() != path.read_bytes():
            ready = HERE / RECORDS / ("." + path.name)
            shutil.copyfile(path, ready)
            ready.replace(target)
            rewritten += 1
    return rewritten


def splice(path, measured, names, header):
    table_lines(path, header)
    heading, *old = path.read_bytes().splitlines(keepends=True)
    retained = [line for line in old if line.partition(b"\t")[0].decode() not in names]
    additions = []
    if measured is not None:
        for line in table_lines(measured, header):
            if line.partition("\t")[0] not in names:
                raise ValueError(f"{measured}: measurement of an unrequested fixture: {line}")
            additions.append((line + "\n").encode())
    return heading + b"".join(merge(retained, sorted(additions)))


def publish(names, measured, work):
    changes = {}
    for name in sorted(names):
        path = HERE / RECORDS / (name + ".jsonl")
        changes[path] = (work / RECORDS / path.name).read_bytes() if name in measured else None
    for table, (observed, header) in TABLES.items():
        path = HERE / table
        changes[path] = splice(path, work / observed if measured else None, names, header)

    with tempfile.TemporaryDirectory(dir=HERE) as directory:
        tmp = Path(directory)
        updated = []
        try:
            for path, new in changes.items():
                old = path.read_bytes() if path.exists() else None
                if old == new:
                    continue
                if old is not None:
                    shutil.copy2(path, tmp / path.name)
                if new is None:
                    path.replace(tmp / path.name)
                else:
                    ready = tmp / "new"
                    ready.write_bytes(new)
                    ready.replace(path)
                updated.append((path, old, new))
        except BaseException:
            for path, old, _ in reversed(updated):
                if old is None:
                    path.replace(tmp / path.name)
                else:
                    (tmp / path.name).replace(path)
            raise
        for path, old, new in updated:
            label = str(path.relative_to(HERE))
            for line in difflib.unified_diff((old or b"").decode().splitlines(), (new or b"").decode().splitlines(),
                                             fromfile=label, tofile=label, n=0, lineterm=""):
                print(line)
    return len(updated)


def record(args, work, library):
    recorded = {p.stem for p in (HERE / RECORDS).glob("*.jsonl")}
    requested = unrecorded(recorded) if args.record_new else args.record
    names = set(requested)
    if len(names) != len(requested):
        raise ValueError("duplicate fixture in --record")
    selected = {}
    for name in sorted(names):
        if not name or Path(name).name != name or name in {".", ".."}:
            raise ValueError(f"invalid fixture name {name!r}")
        paths = [parent / name for parent in (HERE / "rows", HERE / "cases", HERE.parent / "modules")
                 if (parent / name).is_dir()]
        if len(paths) > 1:
            raise ValueError(f"duplicate fixture {name}")
        if paths:
            selected[name], = paths
    if unknown := sorted(names - selected.keys() - recorded):
        raise ValueError(f"no fixture directory or record file named {unknown}")
    if not names:
        return "0 new module cases to record"
    if selected:
        args.measure = True
        clients(recorded | names, selected, work, library, args, recording=True)
    fd = os.open(HERE / RECORDS, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        changed = publish(names, selected, work)
    finally:
        os.close(fd)
    return f"{len(selected)} fixtures recorded, {len(recorded.intersection(names - selected.keys()))} removed, {changed} files changed"
