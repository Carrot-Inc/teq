"""Exercise population and record readers against changes in a separate fixture tree."""
import json
import shutil
import sys

import profile_members
from check import read_known, read_records, read_stages
from fixtures import HERE, check_paths, fixtures, sample
import program_observation
from observe import RECORDS, json_text
from record import AGAIN, PROVE, STAMP, TABLES, splice


ADDED = "module case without a record file"
EDITED = "edited file outside a fixture's inputs"
SOURCE = "one source byte of a recorded fixture"
RESTORED = "that source byte restored"
MISSING = "record file of no fixture"
RECORDER = "one byte of a recorder file"
STAMP_DELETED = "recorder stamp deleted"
STAMP_MALFORMED = "recorder stamp malformed"
RECORD_STALE = "--record under a stale stamp"
RECORDER_RESTORED = "that recorder byte restored"
UNREADABLE = "unreadable record file"
TRUNCATED = "truncated record file"
SAMPLE_STAMP = "stamp from the sample's oracle"
BODY = "changed record body"
OWN = "own fixture without a record"
EMPTY = "empty record directory"
DOUBLED = "doubled fixture"
HEADER = {"unknown scalac version": "scalac", "unknown record format": "format"}
ORPHANS = {f"unrecorded fixture in {table}": table for table in TABLES}
NAME = "accessorbyname"
# Outside the line's sample, and early in the order the records are read.
OUTSIDE = "accessors"
NEW = "unrecorded-module"
# A Python start, the recorder's digest and the reading of the records: a run that fails before building anything.
TREE_SECONDS = 120
STALE = (f"tests/library-members/{STAMP} is stale: tests/library-members/capture.py changed since it was recorded; "
         f"record it again: {AGAIN}")
ENTRY = {
    ADDED: (1, f"FAIL library-members: module cases without a record file, {NEW}: "
               "tests/library-members/run.sh --record-new (needs scala-cli and scalac 3.8.4's compiler in the "
               "coursier cache, offline)"),
    SOURCE: (1, f"FAIL library-members: {OUTSIDE}: fixture inputs changed since the record was made: "
                f"tests/library-members/run.sh --record {OUTSIDE}"),
    MISSING: (1, f"FAIL library-members: missing recorded fixture {OUTSIDE}, a record file of no directory "
                 f"{{root}}/tests/modules/{OUTSIDE}: tests/library-members/run.sh --record {OUTSIDE}"),
    RECORDER: (1, f"FAIL library-members: {STALE}"),
    STAMP_DELETED: (1, f"FAIL library-members: no {STAMP} beside the records: {PROVE}"),
    STAMP_MALFORMED: (1, f"FAIL library-members: malformed {STAMP}: {PROVE}"),
    RECORD_STALE: (1, f"FAIL library-members: {STALE}"),
    RECORDER_RESTORED: (0, "library-members: 0 new module cases to record"),
    UNREADABLE: (1, f"FAIL library-members: {OUTSIDE}: unreadable record file {OUTSIDE}.jsonl: Is a directory: "
                    f"tests/library-members/run.sh --record {OUTSIDE}"),
    TRUNCATED: (1, f"FAIL library-members: {OUTSIDE}: truncated record file {OUTSIDE}.jsonl: its last line has no "
                   f"end: tests/library-members/run.sh --record {OUTSIDE}"),
    SAMPLE_STAMP: (2, "run.py: error: --stamp proves every fixture: it requires --oracle without --sample"),
}
FAMILY = "calibration"
FAMILY_CELLS = "changed family cells"
FAMILY_DIFFERING = "changed family differing count"
FAMILY_REMOVED = "removed family line"
FAMILY_DOUBLED = "doubled family line"
FAMILY_ABSENT = "fixture without family lines"
FAMILY_SPLICE = "another fixture's family lines through a record"
FAMILY_RED = (FAMILY_CELLS, FAMILY_DIFFERING, FAMILY_REMOVED, FAMILY_DOUBLED, FAMILY_ABSENT)

PLANTS = {
    **{plant: (0, f"the run's last line as expected and exit {status}")
       for plant, (status, _) in ENTRY.items()},
    EDITED: (0, f"{OUTSIDE}/run.txt edited: the population and its record read as before"),
    RESTORED: (0, f"{OUTSIDE}: its source byte restored, its record read with its inputs"),
    BODY: (1, f"{NAME}: corrupt scalac record"),
    OWN: (1, "missing fixture record: ['calibration']"),
    EMPTY: (1, "empty fixture population"),
    DOUBLED: (1, "duplicate fixture calibration"),
    **{plant: (1, f"{NAME}: unknown scalac record format") for plant in HEADER},
    **{plant: (1, f"{table}: no record file for {NEW}") for plant, table in ORPHANS.items()},
    FAMILY_CELLS: (1, f"family lines differ at ['{FAMILY}']"),
    FAMILY_DIFFERING: (1, f"known differences by family differ from families.tsv at ['{FAMILY}']"),
    FAMILY_REMOVED: (1, f"family lines differ at ['{FAMILY}']"),
    FAMILY_DOUBLED: (1, f"invalid family record {FAMILY}\t"),
    FAMILY_ABSENT: (1, f"missing family listing: ['{FAMILY}']"),
    FAMILY_SPLICE: (0, f"family splice: the other fixtures' lines kept byte for byte, {FAMILY}'s replaced"),
}
GROUPS = ([ADDED], [EDITED], [SOURCE], [RESTORED], [MISSING], [BODY], [OWN], [EMPTY], [DOUBLED], HEADER, ORPHANS,
          list(FAMILY_RED), [FAMILY_SPLICE], [RECORDER, STAMP_DELETED, STAMP_MALFORMED, RECORD_STALE],
          [RECORDER_RESTORED], [UNREADABLE, TRUNCATED, SAMPLE_STAMP])
KINDS = ("module added", "non-input edit", "recorded edit", "restored edit", "directory removed", "body digest",
         "own record", "empty population", "duplicate fixture", "header", "table roster", "family lines",
         "family splice", "recorder", "recorder restored", "record file")


def twin(work):
    suite = work / "tests/library-members"
    modules = suite.parent / "modules"
    records = suite / RECORDS
    records.mkdir(parents=True)
    modules.mkdir()
    for name in ("cases", "rows", "rows.tsv"):
        (suite / name).symlink_to(HERE / name)
    for name, path in sample(fixtures()).items():
        (records / (name + ".jsonl")).symlink_to(HERE / RECORDS / (name + ".jsonl"))
        if path.parent.name == "modules":
            (modules / name).symlink_to(path)
    return suite, modules, records


def tree(work):
    """A copy of the suite's own files in a tree of its own, every record file, fixture and other directory of the
    tests linked."""
    root = work / "tree"
    suite = root / "tests/library-members"
    suite.mkdir(parents=True)
    for path in HERE.iterdir():
        if path.is_file():
            shutil.copy2(path, suite / path.name)
    for name in ("cases", "rows"):
        (suite / name).symlink_to(HERE / name)
    (suite / RECORDS).mkdir()
    for path in (HERE / RECORDS).iterdir():
        (suite / RECORDS / path.name).symlink_to(path)
    (root / "tests/modules").mkdir()
    for path in (HERE.parent / "modules").iterdir():
        (root / "tests/modules" / path.name).symlink_to(path)
    for path in HERE.parent.iterdir():
        if path.name not in ("library-members", "modules"):
            (root / "tests" / path.name).symlink_to(path)
    return root, suite


def own_copy(link):
    """`link`, a link of the tree, replaced by a copy of what it names."""
    target = link.resolve()
    link.unlink()
    if target.is_dir():
        shutil.copytree(target, link)
    else:
        shutil.copy2(target, link)
    return link


def changed_byte(path):
    data = bytearray(path.read_bytes())
    original = data[0]
    data[0] = ord("#") if original != ord("#") else ord("%")
    path.write_bytes(bytes(data))
    return original


def restored_byte(path, original):
    data = bytearray(path.read_bytes())
    data[0] = original
    path.write_bytes(bytes(data))


def entry(plant, root, work, *args):
    """The tree's own run.sh entry, run as the gate runs it: its last line and its exit, against the plant's."""
    status, timed_out, stdout, stderr = program_observation.bounded(
        [sys.executable, root / "tests/library-members/run.py", *args, "--work", work / "run"], TREE_SECONDS,
        root)
    if timed_out:
        raise ValueError(f"{plant}: the tree's run timed out at its bound of {TREE_SECONDS} s")
    expected_status, expected = ENTRY[plant]
    stream = stderr if expected_status == 2 else stdout
    last = (stream.decode().rstrip("\n").rpartition("\n")[2])
    if expected_status == 0:
        last = last.rpartition(" (")[0]
    if (status, last) != (expected_status, expected.format(root=root.resolve())):
        raise ValueError(f"{plant}: the run ended with exit {status} and the last line {last!r}")
    print(PLANTS[plant][1])


def entry_probe(plant, work):
    root, suite = tree(work)
    modules = root / "tests/modules"
    cases = fixtures(suite)
    if OUTSIDE in sample(cases, suite):
        raise ValueError(f"{OUTSIDE} is in the line's sample")
    record = suite / RECORDS / (OUTSIDE + ".jsonl")
    if plant == ADDED:
        (modules / NEW).symlink_to(HERE.parent / "modules" / OUTSIDE)
    elif plant in (SOURCE, RESTORED):
        source = own_copy(modules / OUTSIDE) / "a/Lib.scala"
        original = changed_byte(source)
        if plant == RESTORED:
            planted = {OUTSIDE: cases[OUTSIDE]}
            try:
                read_records(suite / RECORDS, planted)
            except ValueError as exc:
                if "fixture inputs changed" not in str(exc):
                    raise
            else:
                raise ValueError(f"{plant}: the changed byte read as the record's")
            restored_byte(source, original)
            read_records(suite / RECORDS, planted)
            print(PLANTS[plant][1])
            return
    elif plant == MISSING:
        (modules / OUTSIDE).unlink()
    elif plant in (RECORDER, RECORD_STALE, RECORDER_RESTORED):
        original = changed_byte(suite / "capture.py")
        if plant == RECORDER_RESTORED:
            restored_byte(suite / "capture.py", original)
    elif plant == STAMP_DELETED:
        (suite / STAMP).unlink()
    elif plant == STAMP_MALFORMED:
        stamp = suite / STAMP
        stamp.write_text(stamp.read_text()[1:])
    elif plant == UNREADABLE:
        record.unlink()
        record.mkdir()
    elif plant == TRUNCATED:
        data = own_copy(record).read_bytes()
        record.write_bytes(data[:-1])
    args = {RECORD_STALE: ("--record", OUTSIDE), RECORDER_RESTORED: ("--record-new",),
            SAMPLE_STAMP: ("--oracle", "--check", "--sample", "--stamp")}.get(plant, ())
    stamp = (suite / STAMP).read_bytes() if (suite / STAMP).exists() else None
    entry(plant, root, work, *args)
    if stamp is not None and (suite / STAMP).read_bytes() != stamp:
        raise ValueError(f"{plant}: the stamp changed")


def probe(plant, work):
    if plant in ENTRY or plant == RESTORED:
        entry_probe(plant, work)
        return
    if plant == EDITED:
        from run import population
        root, suite = tree(work)
        cases = fixtures(suite)
        run_txt = own_copy(root / "tests/modules" / OUTSIDE) / "run.txt"
        run_txt.write_text(run_txt.read_text() + "edited\n")
        population(suite)
        read_records(suite / RECORDS, {OUTSIDE: cases[OUTSIDE]})
        print(PLANTS[plant][1])
        return
    suite, modules, directory = twin(work)
    if plant == EMPTY:
        directory.rename(work / "kept-records")
        directory.mkdir()
    elif plant == OWN:
        (directory / "calibration.jsonl").rename(work / "kept-record")
    elif plant == DOUBLED:
        (modules / "calibration").mkdir()
    elif plant == BODY or plant in HEADER:
        path = directory / (NAME + ".jsonl")
        path.rename(work / "kept-record")
        header, *body = (work / "kept-record").read_bytes().splitlines(keepends=True)
        if plant == BODY:
            body[0] = b" " + body[0]
        else:
            meta = json.loads(header)
            meta[HEADER[plant]] = "unknown"
            header = (json_text(meta) + "\n").encode()
        path.write_bytes(header + b"".join(body))
    cases = fixtures(suite)
    check_paths(cases, suite)
    if plant in FAMILY_RED or plant == FAMILY_SPLICE:
        family_probe(plant, suite, directory, cases, work)
    elif plant in ORPHANS:
        table = ORPHANS[plant]
        header, first, *_ = (HERE / table).read_text().splitlines()
        for name, (_, heading) in TABLES.items():
            (suite / name).write_text(heading + "\n")
        (suite / table).write_text(header + "\n" + NEW + "\t" + first.partition("\t")[2] + "\n")
        if table == "known.tsv":
            read_known(suite / table, read_records(directory, cases, {})[0])
        elif table == "stages.tsv":
            read_stages(suite / table, cases)
        elif table == "families.tsv":
            profile_members.read_families(suite / table, cases)
        else:
            profile_members.HERE = suite
            profile_members.check_resolution([], set(), cases, False, work)
    else:
        read_records(directory, {NAME: cases[NAME]})


def restricted(table, cases):
    header, *lines = (HERE / table).read_text().splitlines()
    return header + "\n" + "".join(line + "\n" for line in lines if line.partition("\t")[0] in cases)


def family_probe(plant, suite, directory, cases, work):
    path = suite / "families.tsv"
    path.write_text(restricted("families.tsv", cases))
    (suite / "known.tsv").write_text(restricted("known.tsv", cases))
    records, _ = read_records(directory, cases, {})
    table = profile_members.read_families(path, cases)
    lines = [line for line in path.read_text().splitlines() if line.startswith(FAMILY + "\t")]
    covered = {family for _, family in table}
    # The control: the untouched twin passes both readers.
    read_known(suite / "known.tsv", records)
    profile_members.judge_families(table, set(lines), {FAMILY}, covered)
    profile_members.family_roster(table, cases)
    if plant == FAMILY_SPLICE:
        measured = work / "measured-families.tsv"
        changed = [f"{f}\t{family}\t{int(n) + 1}\t{d}" for f, family, n, d in (line.split("\t") for line in lines)]
        profile_members.write_lines(measured, profile_members.FAMILY_HEADER, changed)
        result = splice(path, measured, {FAMILY}, profile_members.FAMILY_HEADER).decode().splitlines()
        others = [line for line in path.read_text().splitlines() if not line.startswith(FAMILY + "\t")]
        if [line for line in result if not line.startswith(FAMILY + "\t")] != others:
            raise ValueError("family splice moved another fixture's line")
        if [line for line in result if line.startswith(FAMILY + "\t")] != sorted(changed) or result != [result[0], *sorted(result[1:])]:
            raise ValueError("family splice: the recorded fixture's lines or the order differ")
        path.write_text("".join(line + "\n" for line in result))
        profile_members.read_families(path, cases)
        print(PLANTS[plant][1])
        return
    text = path.read_text()
    if plant == FAMILY_ABSENT:
        path.write_text("".join(line + "\n" for line in text.splitlines() if not line.startswith(FAMILY + "\t")))
        profile_members.family_roster(profile_members.read_families(path, cases), cases)
        return
    if plant == FAMILY_DIFFERING:
        line = next(line for line in lines if line.split("\t")[3] != "0")
        f, family, n, d = line.split("\t")
        path.write_text(text.replace(line + "\n", f"{f}\t{family}\t{n}\t{int(d) - 1}\n"))
        read_known(suite / "known.tsv", records)
        return
    first = lines[0]
    fixture, family, n, d = first.split("\t")
    if plant == FAMILY_CELLS:
        path.write_text(text.replace(first + "\n", f"{fixture}\t{family}\t{int(n) + 1}\t{d}\n"))
    elif plant == FAMILY_REMOVED:
        path.write_text(text.replace(first + "\n", ""))
    else:
        path.write_text(text + f"{fixture}\t{family}\t{int(n) + 1}\t{d}\n")
    profile_members.judge_families(profile_members.read_families(path, cases), set(lines), {FAMILY}, covered)
