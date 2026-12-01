"""The hybrid as a plant. No compiler in the tree erases a formal one way and allocates another, so the plant is a
model in class files: scalac's product of a named cell with the consumer's ONE descriptor rewritten to this
compiler's wherever a class file holds it (the declaration and every reference move together, the allocation
stays scalac's), handed over where this compiler stands. The table must be red on it, and the JVM must refuse it."""
from argparse import Namespace
from contextlib import redirect_stdout
from io import StringIO
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "support"))
from classdiff import Reader

KINDS = ("hybrid control", "hybrid descriptor")


def rewritten(data, old, new):
    """The class file with every constant-pool Utf8 `old` replaced by `new`, or None where it holds none."""
    r = Reader(data)
    out = bytearray(r.take(10))
    count = int.from_bytes(out[8:10], "big")
    found = False
    i = 1
    while i < count:
        tag = r.u1()
        out.append(tag)
        if tag == 1:
            text = r.take(r.u2())
            if text == old:
                text, found = new, True
            out += len(text).to_bytes(2, "big") + text
        elif tag in (5, 6):
            out += r.take(8)
            i += 1
        else:
            size = {3: 4, 4: 4, 7: 2, 8: 2, 16: 2, 19: 2, 20: 2, 9: 4, 10: 4, 11: 4, 12: 4, 17: 4, 18: 4, 15: 3}.get(tag)
            if size is None:
                raise ValueError(f"constant pool tag {tag}")
            out += r.take(size)
        i += 1
    return bytes(out) + data[r.at:] if found else None


def stand_in(real, cache, old, new, args):
    """Where the compiler stands: scalac's product of the sources given, kept in `cache` by the set of sources."""
    from observe import scalac_command

    if args == ["--version"]:
        os.execv(real, [real, *args])
    dest = Path(args[args.index("--products") + 1])
    library = args[args.index("--classpath") + 1]
    Path(args[args.index("--diagnostics") + 1]).write_text("")
    sources = [arg for arg in args if arg.endswith(".scala")]
    kept = Path(cache) / "+".join(sorted(Path(source).stem for source in sources))
    if not kept.exists():
        work = kept.with_name(kept.name + ".work")
        work.mkdir(parents=True)
        proc = subprocess.run([*scalac_command(work / "ws", library, work / "classes"), *sources],
                              capture_output=True, text=True)
        if proc.returncode:
            sys.stderr.write(proc.stdout + proc.stderr)
            return proc.returncode
        (work / "classes").rename(kept)
    shutil.copytree(kept, dest, dirs_exist_ok=True)
    if old:
        for path in dest.rglob("*.class"):
            changed = rewritten(path.read_bytes(), old.encode(), new.encode())
            if changed:
                path.write_bytes(changed)
    return 0


def plants(root, run):
    from check import HERE, VERSION, parse, read_oracle, write_list
    from generate import generate, shapes
    from matrix_records import write_table
    import named_cells
    from observe import BUILT, measure
    from transcript import digest

    root.mkdir()
    command = os.environ.get("TEQ", str(HERE.parents[1] / "target/release/teq"))
    binary = shutil.which(command)
    if not binary:
        raise FileNotFoundError(command)
    binary = str(Path(binary).resolve())
    library = Path(os.environ["SL"]).resolve()
    all_cells = {f"s{i:02d}/{n}": c for i, shape in enumerate(shapes) for n, c in generate(shape)[1].items()}
    scalac_digests = {}
    oracle = read_oracle(HERE / "scalac.jsonl", all_cells, scalac_digests)
    # The subject is the cell the table names for it: scalac allocates an array of a class and declares the
    # consumer over it, this compiler builds the program too and declares the consumer over a primitive array.
    named = named_cells.read(HERE, all_cells, oracle)
    if "opaque_cut" not in named:
        raise ValueError("named.tsv names no opaque_cut: the hybrid has no subject")
    key = named["opaque_cut"]
    shard, n = key.split("/")
    sources, cells = generate(shapes[int(shard[1:])])
    cell = cells[n]
    directory = root / "table"
    (directory / "listed").mkdir(parents=True)
    listed = measure(directory / "listed", sources, {n: cell}, False, binary, library, {}, complete=True)[n]
    reference = oracle[key]
    theirs, ours = reference["descriptor"], listed["descriptor"]
    if not (reference["build"] == listed["build"] == BUILT and reference["status"] == listed["status"] == 0
            and re.fullmatch(r"\(\[L[^;]+;\)V", theirs) and re.fullmatch(r"\(\[[BCDFIJSZ]\)V", ours)):
        raise ValueError(f"{key}: the hybrid has no subject: scalac declares {theirs}, this compiler {ours}")
    with (HERE / "scalac.jsonl").open() as record:
        next(record)
        whole, = (row for row in map(parse, record) if row["id"] == key)
    del whole["id"]
    write_table(directory / "scalac.jsonl", VERSION, {key: whole})
    if write_list(directory / "known.tsv", {key: cell}, oracle, scalac_digests, {key: listed}) != 1:
        raise ValueError(f"{key}: the hybrid's subject is not a listed cell")

    def handed(name, old, new):
        tools = root / name
        tools.mkdir()
        path = tools / "teq"
        cmd = shlex.join([sys.executable, str(Path(__file__).resolve()), binary, str(root / "scalac"), old, new])
        path.write_text('#!/bin/sh\nexec ' + cmd + ' "$@"\n')
        path.chmod(0o755)
        args = Namespace(bound=True, list=None, measure=None, claim=None, oracle=False, tenth=False, check=False)
        output = StringIO()
        with patch.dict(os.environ, {"TEQ": str(path)}), redirect_stdout(output):
            status = run(args, tools / "results", directory, {shard: (sources, {n: cell})})
        with (tools / "results" / (shard + ".json")).open() as stream:
            next(stream)
            return status, output.getvalue(), parse(stream.read())[n]

    # scalac's own product through the stand-in is scalac's recorded observation: the table reads the cell as
    # no longer the listed one, and nothing but the rewriting separates the next plant from it.
    status, output, row = handed("control", "", "")
    if digest(row) != scalac_digests[key] or status != 1 or f"{key}: became equal" not in output:
        raise ValueError(f"{key}: scalac's product through the stand-in is not scalac's record: {output}")
    print(f"control hybrid: scalac's product where the compiler stands is scalac's recorded observation of {key}")
    yield "hybrid control"

    status, output, row = handed("hybrid", theirs, ours)
    refused = re.match(r'Exception in thread "main" java\.lang\.VerifyError\b', row["output"])
    if (status != 1 or f"{key}: stale teq observation" not in output
            or row["descriptor"] != ours or not row["call"].endswith(":" + ours) or not refused):
        raise ValueError(f"{key}: the hybrid was not refused twice: {row}: {output}")
    if digest(row) in (digest(listed), scalac_digests[key]):
        raise ValueError(f"{key}: the hybrid reads as one compiler's observation")
    print(f"plant hybrid descriptor: {key} declared and called as {ours} over scalac's allocation: "
          f"the table is red and the JVM refuses it with java.lang.VerifyError")
    yield "hybrid descriptor"


if __name__ == "__main__":
    sys.exit(stand_in(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:]))
