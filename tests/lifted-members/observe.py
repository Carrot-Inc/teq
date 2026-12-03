"""Both sides of a program of the lifted-members table: its build by scalac 3.8.4 and by the compiler under test
($TEQ, `compiler build --target jvm --products`, which writes the class files and a pickle beside each top-level
class), their pickles read by `Members.scala` (compiled once a run), their rows (lifted_rows.py) and, for a cell with a main
class, the value each prints on the JVM.

Each build is judged by the class-file oracle's one judge of a build's end (tests/class-oracle/sides.py `verdict`):
this compiler writes its diagnostics file (`--diagnostics`) beside its products, and a build is built, refused (a
documented status with a located error), refused with no record, or abnormal. A build writes into a directory its
own step has emptied, so one that did not run leaves nothing to read (no diagnostics file, no products manifest:
abnormal). A built side's classes are linked before they are read (class_file_rows.unlinked): where one does not,
the verdict is `does not link` and the observation holds `unlinked` (every such class with the verifier's first line)
in place of its rows. The verdict is kept beside the observation (`verdict`), outside its record."""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "support"))
sys.path.insert(0, str(HERE.parent / "class-oracle"))
import class_file_rows  # noqa: E402
import jvm  # noqa: E402
import sides  # noqa: E402
import lifted_rows as rows  # noqa: E402
import scalac_side as sc  # noqa: E402


class ToolFailure(Exception):
    """A tool that could not start or end (the oracle's, the reader's or the harness's): a named failure of the run."""


class PickleError(str):
    """A group of pickles the reader could not read: the cell's named failure."""


def members_reader(work):
    import hashlib
    out = Path(work) / ("members-" + hashlib.sha256((HERE / "Members.scala").read_bytes()).hexdigest()[:12])
    if (out / "liftedmembers").exists():
        return out
    code, _, err = sc.scalac([HERE / "Members.scala"], out, [sc.INSPECTOR, *sc.SC])
    if code != 0:
        raise ToolFailure(f"the pickle reader does not compile: exit {code}: {err[-400:]}")
    return out


def read_pickles(work, groups):
    """[[lines] a group] of the groups of TASTy files given, each group read by an inspection of its own, in one JVM."""
    reader = members_reader(work)
    listing = Path(work) / f"groups-{len(groups)}-{abs(hash(tuple(map(tuple, groups))))}.txt"
    listing.write_text("".join("\t".join(g) + "\n" for g in groups))
    cp = ":".join([str(reader), *sc.SC, sc.INSPECTOR])
    code, out, err = sc.bounded(jvm.java("-cp", cp, "liftedmembers.Members", listing, "--classpath", sc.SL),
                                sc.LIMIT["inspect"] + 2 * len(groups))
    lines = out.splitlines()
    if code != 0 or not lines or lines[-1] != "end":
        raise ToolFailure(f"the pickle reader ended {code}: {err[-400:]}")
    result, cur = [], None
    for line in lines[:-1]:
        if line.startswith("group\t"):
            if int(line.split("\t")[1]) != len(result):
                raise ToolFailure(f"the pickle reader's groups are out of order at {line!r}")
            result.append([])
        elif not result:
            raise ToolFailure(f"the pickle reader printed a line before a group: {line[:80]!r}")
        elif line.startswith("error\t"):
            result[-1] = PickleError(line.split("\t", 1)[1])
        elif not line.startswith("file\t") and not isinstance(result[-1], PickleError):
            result[-1].append(line)
    if len(result) != len(groups):
        raise ToolFailure(f"the pickle reader read {len(result)} groups of {len(groups)}")
    return result


def read_pickles_parallel(work, groups, jobs, chunk=150):
    """read_pickles over chunks of the groups, `jobs` readers at once, the reader compiled once before them (its
    directory is shared: readers compiling it at once would write over one another's classes)."""
    from concurrent.futures import ThreadPoolExecutor
    members_reader(work)
    chunks = [groups[i:i + chunk] for i in range(0, len(groups), chunk)]
    with ThreadPoolExecutor(max(1, jobs)) as ex:
        parts = list(ex.map(lambda c: read_pickles(work, c), chunks))
    return [g for part in parts for g in part]


def blobs(classes_dir):
    d = Path(classes_dir)
    return {str(p.relative_to(d))[:-6]: p.read_bytes() for p in sorted(d.rglob("*.class"))}


def tastys(classes_dir):
    return [str(p) for p in sorted(Path(classes_dir).rglob("*.tasty"))]


def tastys_alone(classes_dir):
    """This compiler's pickles copied to a directory of their own (`<dir>-tasty`, their relative paths kept), and
    their paths there. dotty's TASTy reader puts the directory of a pickle given by path on its class path; this
    compiler's products directory holds its own runtime's class files under scalac's packages with no pickle beside
    them, which that reader then fails on (a cyclic reference of a module class), so its pickles are read alone."""
    src = Path(classes_dir)
    dest = src.parent / (src.name + "-tasty")
    for p in sorted(src.rglob("*.tasty")):
        to = dest / p.relative_to(src)
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(p.read_bytes())
    return tastys(dest)


def write_sources(d, files):
    d.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (d / name).write_text(text)
    return [d / n for n in sorted(files)]


def portable(text, d):
    """A stream with the cell's directory named `$CELL`: no path of the machine it ran on."""
    return text.replace(str(Path(d).resolve()) + "/", "$CELL/").replace(str(d) + "/", "$CELL/")


def verdict(status, timed_out, out, err, d, diag_file=None, products=None, classes=None):
    """{"kind": built | refused | refused with no record | abnormal, "why"} of a build (sides.verdict), its products
    manifest read where it ended 0 (`products`), and its classes (`classes`, a directory) linked where it built."""
    text = sides.po.COLOUR.sub("", out + "\n" + err)
    abnormal, _, refusal = sides.verdict(status, timed_out, text, err, diag_file, {"$CELL": d}, products)
    if not abnormal and status == 0 and products is not None:
        abnormal = sides.products_fault(products)
    if not abnormal and status == 0:
        names = [str(p.relative_to(classes))[:-len(".class")] for p in sorted(Path(classes).rglob("*.class"))]
        faults = class_file_rows.unlinked(classes, names, [sc.SL])
        if faults:
            return {"kind": "does not link", "why": None, "unlinked": faults}
    kind = "abnormal" if abnormal else ("built" if status == 0 else ("refused with no record" if refusal else "refused"))
    return {"kind": kind, "why": abnormal or refusal}


def build_scalac(d, files):
    srcs = write_sources(d / "src", files)
    code, out, err = sc.scalac(srcs, d / "sc")
    build = {"exit": code, "timed_out": code is None, "stderr": portable(err, d)[-4000:]}
    return build, verdict(code, code is None, out, err, d, classes=d / "sc")


DIAGNOSTICS = "tq.diagnostics.jsonl"


def build_teq(teq, d, files):
    srcs = write_sources(d / "src", files)
    # Run in the cell's directory over relative paths: the compiler names a source by the path it was given.
    code, out, err = sc.bounded([teq, "compiler", "build", "--no-cache", "--target", "jvm",
                                 *(s.relative_to(d) for s in srcs), "--products", "tq", "--diagnostics", DIAGNOSTICS],
                                sc.LIMIT["teq"], cwd=d)
    build = {"exit": code, "timed_out": code is None, "stderr": portable(err, d)[-4000:], "stdout": portable(out, d)[-2000:]}
    return build, verdict(code, code is None, out, err, d, d / DIAGNOSTICS, d / "tq", d / "tq")


def run_main(classes_dir, main, extra=()):
    code, out, err = sc.bounded(jvm.java("-Xss512m", "-cp", ":".join([str(classes_dir), *extra, sc.SL]), main), sc.LIMIT["run"])
    return {"exit": code, "timed_out": code is None, "stdout": out, "stderr": portable(err, Path(classes_dir).parent)[-2000:]}


def observe(work, cells, teq, scalac_too=True, jobs=6):
    """{cell: {"scalac": {...}, "teq": {...}, "verdicts": {side: verdict}}} for the cells given: builds, rows,
    families, values, and each build's verdict; `jobs` at once."""
    from concurrent.futures import ThreadPoolExecutor
    work = Path(work)

    def build(cell):
        cid, files, main = cell
        d = sc.emptied(work / "cells" / cid)
        b, v = {}, {}
        b["teq"], v["teq"] = build_teq(teq, d, files)
        if scalac_too:
            b["scalac"], v["scalac"] = build_scalac(d, files)
        return cid, (d, main, b, v)
    with ThreadPoolExecutor(jobs) as ex:
        built = dict(ex.map(build, cells))
    groups, where = [], {}
    for cid, (d, main, b, v) in built.items():
        for side, sub in (("scalac", "sc"), ("teq", "tq")):
            if side in b and v[side]["kind"] == "built":
                where[(cid, side)] = len(groups)
                groups.append(tastys(d / sub) if side == "scalac" else tastys_alone(d / sub))
    pickles = read_pickles_parallel(work, groups, jobs) if groups else []
    def finish(item):
        cid, (d, main, b, v) = item
        o = {"verdicts": v}
        for side, sub in (("scalac", "sc"), ("teq", "tq")):
            if side not in b:
                continue
            s = {"build": b[side]}
            if v[side]["kind"] == "does not link":
                s["unlinked"] = v[side]["unlinked"]
            if v[side]["kind"] == "built":
                got = pickles[where[(cid, side)]]
                if isinstance(got, PickleError):
                    if side == "scalac":
                        raise ToolFailure(f"{cid}: the pickle reader cannot read scalac's pickles: {got}")
                    s["pickle_error"] = str(got)
                    if main:
                        s["run"] = run_main(d / sub, main)
                    o[side] = s
                    continue
                r, fams = rows.read_build(blobs(d / sub), got)
                s["rows"], s["families"] = r, fams
                if main:
                    s["run"] = run_main(d / sub, main)
            o[side] = s
        return cid, o
    with ThreadPoolExecutor(jobs) as ex:
        out = dict(ex.map(finish, sorted(built.items())))
    return out


if __name__ == "__main__":
    import cells as cells_mod
    import os
    chosen = [c for c in cells_mod.cells() if not sys.argv[2:] or c[0] in sys.argv[2:]]
    res = observe(sys.argv[1], chosen, os.environ["TEQ"])
    print(json.dumps(res, indent=1, sort_keys=True)[:200000])
