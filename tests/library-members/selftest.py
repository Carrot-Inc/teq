#!/usr/bin/env python3
"""Plant one change at a time in a captured comparison and check the gate's exit and reason."""
import argparse
import copy
import json
import multiprocessing
import hashlib
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import threading
from collections import Counter
from contextlib import redirect_stdout
from io import StringIO
from multiprocessing.connection import wait
from pathlib import Path
from types import SimpleNamespace
import stage_plants
import population_plants

import capture
import stages
import profile_members
from audit import annotate
from check import KNOWN_HEADER, bind_observations, client_case, read_known, read_record, read_records
from comparison import compare, judge_known, tsv
from fixtures import HERE, ROOT, fixtures, sample
from observe import RECORDS, ClassFile, Libraries, Scope, json_text
from product_cache import ProductCache
from profile_members import check_method_keys, table_lines
from resolve import Resolver, check_pool
from plant_counts import check_summary, empty_kind_plant, summary
import program_observation
import binding_plants
import jvm_plants
import witness_plants

PLANTS = {
    "overload": "unlisted overload",
    "owner": "unlisted owner",
    "interface": "unlisted opcode",
    "drop": "unlisted missing",
    "swap": "unlisted order",
    "method": "unlisted method not paired",
    "message": "unlisted refusal",
    "column": "unlisted refusal",
    "code": "corrupt scalac record",
    "duplicate": "duplicate record",
    "duplicate unreferenced field": "duplicate client field Probe.unused:I",
    "missing": "missing fixture",
    "stale": "listed difference no longer observed",
    "changed reader family": "unlisted overload",
}


CLOSED = {
    "absent method": "missing oracle method",
    "malformed operand": "malformed reference",
    "repeated method": "duplicate record",
    "unknown method": "unknown oracle method",
    "empty option group": "zero option count refused",
    "unlisted no oracle": "calibration/teq: no-oracle roster differs",
    "oracle timed out": "scalac process timeout",
    "oracle failed": "scalac process exit 2",
}
COMPILER = {"compiler timed out": "unlisted compiler failure",
            "compiler recovered": "listed difference no longer observed"}


RESOLUTION = {
    "oracle unresolved": "unlisted oracle defect",
    "oracle repaired": "stale oracle defect",
    "oracle descriptor": "unlisted oracle defect",
    "product unresolved": "unlisted unresolved reference",
    "moved constant-pool entries": "symbolic resolution inventory unchanged",
}


# Every record as the runner read it, when the self-test runs in the runner's process.
BASELINE = None


def baseline():
    global BASELINE
    if BASELINE is None:
        cases = fixtures()
        BASELINE = read_records(HERE / RECORDS, cases, sample(cases))
    return BASELINE


def resolution_probe(plant, work):
    tables = work / "tables"
    tables.mkdir(exist_ok=True)
    product = "teq" if plant == "product unresolved" else "scalac"
    fixture, leg, owner, index = (
        ("cal-39-nested", "oracle-teq", "overloadedlayout/Use$", "38") if product == "teq"
        else ("j2-27", "oracle", "traitinitializer/Empty", "20"))
    cases = fixtures()
    records, facts = baseline()
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    cache = ProductCache(work, library, records, facts)
    cache.prepare_products([(fixture, cases[fixture])], 1)
    product_dir = work / "products" / fixture
    if product == "teq":
        libraries = Libraries(library)
        try:
            client_case((fixture, cases[fixture]), work, library, libraries, cache)
        finally:
            libraries.close()
        product_dir = work / fixture / "cross-products"
    cls = ClassFile((product_dir / leg / (owner + ".class")).read_bytes())
    tag, (_, target), (_, member, desc) = cls.resolve(int(index))
    key = [fixture, owner, index, tag, target, member, desc]
    header = (HERE / "oracle-defects.tsv").read_text().splitlines()[0]
    defects = [header, "\t".join([*key, "planted declaration", "planted call", "planted failure"])]
    profile = profile_members.Profile(fixture)
    if plant != "oracle repaired":
        profile.unresolved.append("\t".join([fixture, "scalac", product, *key[1:], "member missing",
                                              "no indexed difference", "unplaced"]))
    if plant in {"oracle unresolved", "product unresolved"}:
        defects.pop()
    elif plant == "oracle descriptor":
        fields = defects[1].split("\t")
        fields[6] = desc[:-1] + ("V" if desc[-1] != "V" else "I")
        defects[1] = "\t".join(fields)
    (tables / "oracle-defects.tsv").write_text("\n".join(defects) + "\n")
    profile_members.write_lines(tables / "unresolved.tsv", profile_members.POOL_HEADER, [])
    profile_members.write_lines(tables / "families.tsv", profile_members.FAMILY_HEADER, [])
    profile_members.HERE = tables
    profile_members.summarize([profile], work, fixtures(), False)


ENDINGS = {
    "panic": ('echo "panicked at planted failure"\nexit 101', "panic"),
    "signal": ('kill -TERM $$', "signal 15"),
    "timeout": ('exec sleep 5', "timed out"),
    "missing binary": (None, "missing binary"),
}
PROCESS_PLANTS = {f"{ending} on {listing}": (ending, listing)
                  for ending in ENDINGS for listing in ("ordinary listing", "another kind")}
REFUSALS = {
    "success with diagnostic": (0, True, "exit 0 with error diagnostic"),
    "refusal without location": (1, False, "exit 1 without located diagnostic"),
    "panic with diagnostic": (101, True, "exit 101"),
}
STATUS_PLANTS = {f"{side} {name}": (side, name)
                 for side in ("teq", "scalac") for name in REFUSALS}
STATUS_PLANTS["teq text error on success"] = ("teq", "success with diagnostic")
BINDINGS = {"listed oracle operand": "known cell oracle digest differs: accessors/",
            "listed oracle diagnostic": "known cell oracle digest differs: caseapplyrefused/"}


def process_probe(plant, work):
    name, module = "cal-35", "b"
    cases = fixtures()
    records, _ = baseline()
    want = records[name]
    listed, = [row for row in table_lines(HERE / "known.tsv", KNOWN_HEADER)
               if row.startswith(name + "\tscalac\t")]
    fields = listed.split("\t")
    compiler = work / "compiler"
    os.environ["TEQ"] = str(compiler)
    if plant in PROCESS_PLANTS:
        ending, listing = PROCESS_PLANTS[plant]
        body, kind = ENDINGS[ending]
        if ending == "timeout":
            capture.CELL_SECONDS = 0.1
        if listing == "another kind":
            other = "panic" if kind == "timed out" else "timed out"
            replacement = tsv(name, "scalac", ([], module, "compiler failure", "oracle answered", other))
            listed, = bind_observations({replacement + "\tunplaced\t-"}, records, {name: fields[-1]})
    else:
        side, mode = STATUS_PLANTS[plant]
        code, has_location, kind = REFUSALS[mode]
        if side == "scalac":
            diag, = [r["diagnostic"] for r in records["caseapplyrefused"] if "refused" in r]
            rendered = (f"-- Error: {diag['file']}:{diag['line']}:{diag['column']} ---\n"
                        + "    |" + " " * (diag["column"] - 1) + "^\n"
                        + "".join("    |" + line + "\n" for line in diag["message"]))
            if not has_location:
                rendered = "-- Error: ---\n" + "".join("    |" + line + "\n" for line in diag["message"])
            batch_option_probe(plant, work, f"print({rendered!r})\nsys.exit({code})")
            return
        _, (level, file, line, col, message) = json.loads(fields[6])
        reply = {"severity": level, "file": file, "line": line, "col": col, "message": "\n".join(message)}
        reply["shown"] = f"{file}:{line}:{col}: error: {reply['message']}"
        if not has_location:
            reply.update(file=None, line=None, col=None, shown=f"error: {reply['message']}")
        (work / "reply").write_text(json_text(reply) + "\n")
        body = ('while [ "$1" != --diagnostics ]; do shift; done\ncat reply > "$2" || exit 2\n'
                'mkdir -p client\necho "{}" > client/teq-products.json\n'
                f'exit {code}')
    if plant == "teq text error on success":
        body = body.replace('cat reply > "$2" || exit 2', 'echo "Main.scala:1:1: error: planted" >&2')
    if body is not None:
        compiler.write_text("#!/bin/sh\n" + body + "\n")
        compiler.chmod(0o755)
    stage = {}
    result = capture.build(module, cases[name], work / "client", [], work, stage=stage, work=work)
    if result != {"failed": module, "kind": kind}:
        raise ValueError(f"unexpected {plant} compiler result: {result}")
    diff, = compare(want, [result])[0]
    observed = bind_observations({tsv(name, "scalac", diff) + "\tunplaced\t-"}, records,
                                 {name: stages.digest({f"scalac/{module}": stage})})
    # The exact same ending passes when listed at this module.
    profile_members.write_lines(work / "families.tsv", profile_members.FAMILY_HEADER, [f"{name}\tunplaced\t1\t1"])
    path = work / "known.tsv"
    profile_members.write_lines(path, KNOWN_HEADER, observed)
    try:
        judge_known(set(read_known(path, records)), observed)
    except ValueError:
        raise ValueError(f"matching {kind} listing rejected at {name}/scalac/{module}") from None
    profile_members.write_lines(path, KNOWN_HEADER, [listed])
    judge_known(set(read_known(path, records)), observed)


def binding_probe(plant):
    cases = fixtures()
    records, _ = baseline()
    if plant == "listed oracle operand":
        row, = [r for r in records["accessors"] if r.get("method") == ["acu/Use$", "main", "([Ljava/lang/String;)V"]]
        original = ["invokespecial", "acl/Counter", "<init>", "(I)V", False, "a"]
        row["refs"][row["refs"].index(original)] = [*original[:3], "(J)V", *original[4:]]
    else:
        row, = [r for r in records["caseapplyrefused"] if "refused" in r]
        row["diagnostic"]["message"].append("changed oracle message")
    read_known(HERE / "known.tsv", records)


OPTIONS = {
    "source root in producer pickle": "source-root drop: calibration.H source expected a/H.scala",
    "batch scalac classpath": "calibration.status/b: scalac process exit 79",
    "batch scalac worker count": "calibration.status/a: scalac process exit 79",
    "teq on scalac classpath": "unlisted compiler failure: calibration\tscalac",
    "teq on teq classpath": "unlisted compiler failure: calibration\tover-teq",
    "scalac on scalac classpath": "calibration/b: scalac process exit 79",
    "scalac on teq classpath": "calibration/b over teq: scalac process exit 79",
}


def batch_option_probe(plant, work, reply=None):
    name = "calibration"
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    os.environ["PLANT_OPTION"] = plant
    os.environ["PLANT_CLASSPATH"] = os.pathsep.join(map(str, (library, work / name / "a")))
    os.environ["PATH"] = str(work) + os.pathsep + os.environ["PATH"]
    for tool in ("scala-cli", "javac"):
        path = work / tool
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(0o755)
    if reply is not None:
        compiler = work / "scalac-answer"
        compiler.write_text("#!/usr/bin/env python3\nimport sys, time\n" + reply + "\n")
        compiler.chmod(0o755)
    launcher = work / "java"
    launcher.write_text("""#!/usr/bin/env python3
import os
import shutil
from pathlib import Path
import sys, subprocess, json

if "OracleCapture" in sys.argv:
    plan, raw, workers, *_ = sys.argv[sys.argv.index("OracleCapture") + 1:]
    name, commands = Path(plan).read_text().rstrip("\\n").split("\\t")
    statuses, errors = [], []
    for group, command in enumerate(commands.split("\\x1e")):
        args = command.split("\\x1f")
        cp = args[args.index("-classpath") + 1] if "-classpath" in args else None
        selected = cp == os.environ["PLANT_CLASSPATH"] if os.environ["PLANT_OPTION"] == "batch scalac classpath" else workers == "3"
        status = "exit 79" if selected else "ok"
        reply = Path(__file__).with_name("scalac-answer")
        if reply.is_file():
            bound = 0.5 if os.environ["PLANT_OPTION"] == "oracle timed out" else 30
            try:
                run = subprocess.run([reply, *args], capture_output=True, text=True, timeout=bound)
                status = f"exit {run.returncode}" if run.returncode else "ok"
                if run.stdout:
                    errors.append(json.dumps(dict(group=group, level=2, id=None, rendered=run.stdout)))
            except subprocess.TimeoutExpired:
                status = "timeout"
        statuses.append(f"{group}\\tscalac\\t{status}\\t\\n")
    (Path(raw) / (name + ".status")).write_text("".join(statuses))
    (Path(raw) / (name + ".jsonl")).write_text("\\n".join(errors))
""")
    launcher.chmod(0o755)
    capture.compile_all({name: fixtures()[name]}, work, library, 3)


def option_probe(plant, work):
    if plant == "source root in producer pickle":
        from option_plants import sourceroot_plant
        sourceroot_plant(work, Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve(), *baseline())
        return
    if plant in {"batch scalac classpath", "batch scalac worker count"}:
        batch_option_probe(plant, work)
        return
    name = "calibration"
    cases = fixtures()
    source = cases[name]
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    side, _, product, _ = plant.split()
    wrapper = work / ("scala-cli" if side == "scalac" else "compiler")
    expected = work / "products" / name / "a" if product == "scalac" else work / name / "teq/a"
    if side == "scalac":
        expected = work / name / ("a" if product == "scalac" else "view/a")
    os.environ["PLANT_CLASSPATH"] = os.pathsep.join(map(str, (library, expected)))
    os.environ["PLANT_COMPILER"] = side
    os.environ["REAL_TEQ"] = str((ROOT / os.environ.get("TEQ", "target/release/teq")).resolve())
    wrapper.write_text("""#!/usr/bin/env python3
import os
import shutil
import sys
from pathlib import Path

args = sys.argv[1:]
teq = os.environ["PLANT_COMPILER"] == "teq"
cp = args[args.index("--classpath") + 1].split(os.pathsep) if "--classpath" in args else []
resolved = os.pathsep.join(str(Path(p).resolve()) for p in cp)
jvm = "--target" in args and args[args.index("--target") + 1] == "jvm"
if resolved == os.environ["PLANT_CLASSPATH"] and (not teq or jvm):
    sys.exit(79)
if teq:
    os.execv(os.environ["REAL_TEQ"], [os.environ["REAL_TEQ"], *args])
""")
    wrapper.chmod(0o755)
    if side == "scalac":
        os.environ["PATH"] = str(work) + os.pathsep + os.environ["PATH"]
        if product == "scalac":
            capture.compile_fixture((name, source), work, library)
        else:
            capture.cross_client(source, ["a", "b"], work / name, library, None)
        return
    records, facts = baseline()
    cache = ProductCache(work, library, records, facts)
    cache.prepare_products([(name, source)], 1)
    os.environ["TEQ"] = str(wrapper)
    libraries = Libraries(library)
    try:
        observed, _, _, _ = client_case((name, source), work, library, libraries, cache)
    finally:
        libraries.close()
    failures = {tuple(fields[i] for i in (1, 3, 6)) for row in observed
                if (fields := row.split("\t"))[4] == "compiler failure"}
    expected_products = {"scalac"} if product == "scalac" else {"teq", "over-teq"}
    if failures != {(p, "b", '"exit 79"') for p in expected_products}:
        raise ValueError(f"wrong compiler leg: {sorted(failures)}")
    known = {row.rsplit("\t", 3)[0] for row in table_lines(HERE / "known.tsv", KNOWN_HEADER)
             if row.startswith(name + "\t")}
    judge_known(known, observed)



CACHE_PLANTS = {
    "truncated cached class": (1, "missing, extra or changed a/calibration/H.class"),
    "changed fixture source": (0, "calibration: new key built and checked"),
    "another JDK's entry": (0, "calibration: another JDK's entry left unread, this run's key restored"),
    "regenerated descriptor": (1, "calibration: regenerated record"),
    "missing scalac": (1, "scalac capture for calibration: scalac missing"),
    "scalac timeout on build": (1, "calibration.status/a: scalac process timeout"),
    "scalac refusal on build": (1, "calibration: regenerated record"),
}


def cache_probe(plant, work):
    cases = fixtures()
    records, facts = baseline()
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    name = "calibration"
    source = cases[name]
    private = work / "cache"

    def prepare(path, dest):
        return ProductCache(dest, library, records, facts).prepare_products([(name, path)], 1)[name]

    kept = {"truncated cached class", "changed fixture source", "another JDK's entry"}
    if plant in kept:
        seed = prepare(source, work / "original")
        entry = private / seed.name
        shutil.copytree(seed, entry)
        if plant == "truncated cached class":
            (entry / "a/calibration/H.class").write_bytes(b"\xca\xfe")
        elif plant == "changed fixture source":
            copy = work / "sources" / name
            shutil.copytree(source, copy)
            source = copy
            client, = (source / "b").glob("*.scala")
            with client.open("a") as f:
                f.write("\n// Same client instructions.\n")
    os.environ["LIBRARY_MEMBERS_CACHE"] = str(private)
    if plant == "another JDK's entry":
        other = ProductCache(work / "other", library, records, facts)
        other.common[3] = "another JDK\n" + other.common[3]
        poisoned = other.scalac_entry(name, source).path
        shutil.copytree(entry, poisoned)
        (poisoned / "a/calibration/H.class").write_bytes(b"\xca\xfe")
    if plant == "missing scalac":
        bin_dir = work / "bin"
        bin_dir.mkdir()
        (bin_dir / "java").symlink_to(shutil.which("java"))
        os.environ["PATH"] = str(bin_dir)
    elif plant == "scalac timeout on build":
        capture.CELL_SECONDS = 0
    elif plant in {"regenerated descriptor", "scalac refusal on build"}:
        os.environ["REAL_JAVA"] = shutil.which("java")
        os.environ["PLANT"] = plant
        os.environ["PATH"] = str(work) + os.pathsep + os.environ["PATH"]
        wrapper = work / "java"
        wrapper.write_text("""#!/usr/bin/env python3
import os, sys, subprocess
from pathlib import Path

args = sys.argv[1:]
java = os.environ["REAL_JAVA"]
if "OracleCapture" not in args:
    os.execv(java, [java, *args])
plan = Path(args[args.index("OracleCapture") + 1])
if os.environ["PLANT"] == "scalac refusal on build":
    source = plan.parent / "Invalid.scala"
    source.write_text('object Invalid { val value: Int = "invalid" }')
    fixture, groups = plan.read_text().rstrip("\\n").split("\\t")
    modules = groups.split("\\x1e")
    command = modules[1].split("\\x1f")
    command[-1] = str(source)
    modules[1] = "\\x1f".join(command)
    plan.write_text(fixture + "\\t" + "\\x1e".join(modules) + "\\n")
    os.execv(java, [java, *args])
subprocess.run([java, *args], check=True)
path = plan.parent / "calibration/b/calibration/Use.class"
data = path.read_bytes()
descriptor = b"()Ljava/lang/String;"
assert data.count(descriptor) == 1
path.write_bytes(data.replace(descriptor, b"()Ljava/lang/Object;"))
""")
        wrapper.chmod(0o755)
    try:
        built = prepare(source, work / "regenerated")
    except ValueError as exc:
        if plant == "regenerated descriptor" and "()Ljava/lang/Object;" not in str(exc):
            raise AssertionError(f"failed before observing the changed descriptor: {exc}") from exc
        if plant == "scalac refusal on build" and not all(
                detail in str(exc) for detail in ("'refused': 'b'", "'id': 'E007'")):
            raise AssertionError(f"failed before observing the scalac refusal: {exc}") from exc
        if plant not in kept and list(private.iterdir()):
            raise AssertionError(f"{name}: installed cache entry after failed capture")
        raise
    if plant == "changed fixture source":
        if built == entry or set(private.iterdir()) != {entry, built}:
            raise ValueError("changed sources reused the original key")
        print(f"{name}: new key built and checked")
    if plant == "another JDK's entry":
        if built != entry or set(private.iterdir()) != {entry, poisoned}:
            raise ValueError("another JDK's entry was taken or replaced")
        if (poisoned / "a/calibration/H.class").read_bytes() != b"\xca\xfe":
            raise ValueError("another JDK's entry changed")
        print(f"{name}: another JDK's entry left unread, this run's key restored")


CROSS_PLANTS = {
    "same product under another binary": (0, "calibration: both keys reused, no recorder invocation"),
    "changed owned pickle": (0, "calibration: new cross key, rebuilt client matches the record"),
    "changed product manifest": (0, "calibration: both keys reused, fresh capture and observed tables agree"),
    "truncated cross class": (1, "missing, extra or changed oracle-teq/calibration/Use.class"),
    "non-canonical paths": (0, "through links and /./: calibration: new cross key, rebuilt client matches the record"),
}


def noncanonical_probe(plant, work):
    """The cross capture's plant through run.sh with the jar cache, the suite's cache and the work directory each
    given by a path that is not canonical."""
    jar = Path(os.environ["LIBRARY_MEMBERS_SL"])
    # jars.sh: $COURSIER_CACHE/https/repo1.maven.org/maven2/org/scala-lang/scala-library/3.8.4/<jar>
    (work / "coursier").symlink_to(jar.parents[7])
    (work / "real").mkdir()
    (work / "work").symlink_to(work / "real")
    cache = ProductCache(work / "key", jar, {}, {}).root
    os.environ.update(COURSIER_CACHE=str(work / "coursier"), LIBRARY_MEMBERS_CACHE=f"{cache.parent}/./{cache.name}")
    status, timed_out, stdout, stderr = program_observation.bounded(
        ["bash", HERE / "run.sh", "--self-test", "--probe", "changed owned pickle", "--work", work / "work/probe"],
        PROBE_SECONDS - 30)
    expected = CROSS_PLANTS["changed owned pickle"][1]
    if timed_out or status or expected not in stdout.decode():
        raise ValueError(f"{plant}: exit {status}, timed out {timed_out}: {(stdout + stderr).decode()[-1500:]}")
    print(f"through links and /./: {expected}")


def cross_cache_probe(plant, work):
    name = "calibration"
    cases = fixtures()
    fixture = (name, cases[name])
    records, declarations = baseline()
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    compiler = (ROOT / os.environ.get("TEQ", "target/release/teq")).resolve()

    def run(dest):
        cache = ProductCache(dest, library, records, declarations)
        base = cache.prepare_products([fixture], 1)[name]
        libraries = Libraries(library)
        try:
            lines, _, _, profile = client_case(fixture, dest, library, libraries, cache)
        finally:
            libraries.close()
        profile_members.summarize([profile], dest, cases, True)
        cross = json.loads((dest / name / "cross-products" / "manifest.json").read_text())["key"]
        tagged, missing = annotate(lines, {name})
        if missing:
            raise AssertionError(f"missing comparison cells: {sorted(missing)}")
        profile_members.write_lines(dest / "observed.tsv", KNOWN_HEADER, bind_observations(tagged, records, {name: stages.digest(profile.stages)}))
        tables = [(dest / table).read_bytes() for table in (
            "observed.tsv", "families.tsv", "unresolved.tsv", "resolution-methods.tsv", "oracle-defects.tsv")]
        return base, cache.root / cross, tables

    base, cross, original = run(work / "original")
    private = work / "cache"
    for entry in (base, cross):
        shutil.copytree(entry, private / entry.name)
    os.environ["LIBRARY_MEMBERS_CACHE"] = str(private)
    if plant == "truncated cross class":
        (private / cross.name / "oracle-teq/calibration/Use.class").write_bytes(b"\xca\xfe")
        run(work / "truncated")
        raise AssertionError("accepted truncated cross class")

    wrapper = work / "compiler"
    if plant == "same product under another binary":
        shutil.copy2(compiler, wrapper)
        with wrapper.open("ab") as stream:
            stream.write(b"x")
    else:
        os.environ.update(REAL_TEQ=str(compiler), PLANT=plant)
        wrapper.write_text("""#!/usr/bin/env python3
import os, subprocess, sys
from pathlib import Path

args = sys.argv[1:]
subprocess.run([os.environ["REAL_TEQ"], *args], check=True)
dest = Path(args[args.index("--products") + 1])
if dest.name == "a":
    if os.environ["PLANT"] == "changed owned pickle":
        path = dest / "calibration/H.tasty"
        data = path.read_bytes()
        assert data.count(b"objects") == 1
        path.write_bytes(data.replace(b"objects", b"Objects"))
    else:
        path = dest / "teq-products.json"
        data = path.read_bytes()
        assert data.endswith(b"\\n")
        path.write_bytes(data[:-1] + b" ")
""")
        wrapper.chmod(0o755)
    os.environ["TEQ"] = str(wrapper)
    log = work / "recorder"
    os.environ.update(RECORDER_LOG=str(log), REAL_JAVA=shutil.which("java"),
                      REAL_SCALA_CLI=shutil.which("scala-cli"))
    for tool in ("scala-cli", "java"):
        shim = work / tool
        shim.write_text("""#!/usr/bin/env python3
import os, sys
from pathlib import Path

tool = Path(sys.argv[0]).name
args = sys.argv[1:]
if tool == "scala-cli" or not (args[-1:] == ["-version"] or any(a.endswith("/JdkClasses.java") for a in args)):
    with open(os.environ["RECORDER_LOG"], "a") as f:
        print(tool, *args, file=f)
    if os.environ["ALLOW_CAPTURE"] == "0":
        sys.exit(79)
if tool == "scala-cli" and "--classpath" in args:
    library, parent = args[args.index("--classpath") + 1].split(os.pathsep)
    assert library == os.environ["LIBRARY_MEMBERS_SL"]
    view = Path(parent)
    assert view == Path(os.environ["EXPECTED_VIEW"])
    assert {p.relative_to(view).as_posix() for p in view.rglob("*") if p.is_file()} == {
        "calibration/H.class", "calibration/H.tasty"}
real = os.environ["REAL_SCALA_CLI" if tool == "scala-cli" else "REAL_JAVA"]
os.execv(real, [real, *args])
""")
        shim.chmod(0o755)
    os.environ["PATH"] = str(work) + os.pathsep + os.environ["PATH"]

    def changed_run(label, allow_capture):
        dest = work / label
        os.environ.update(EXPECTED_VIEW=str(dest / name / "view/a"), ALLOW_CAPTURE=str(int(allow_capture)))
        current, key, tables = run(dest)
        if current.name != base.name or tables != original:
            raise AssertionError("base key or observed comparison tables changed")
        return key

    owned = plant == "changed owned pickle"
    changed = changed_run("changed", owned)
    producer = work / "changed" / name / "teq/a"
    if owned:
        before = (work / "original" / name / "teq/a/calibration/H.tasty").read_bytes()
        after = (producer / "calibration/H.tasty").read_bytes()
        if after == before or after != before.replace(b"objects", b"Objects"):
            raise AssertionError("producer pickle did not change at the planted byte")
        if changed.name == cross.name or not log.exists() or os.environ["EXPECTED_VIEW"] not in log.read_text():
            raise AssertionError("changed pickle did not rebuild the cross client")
    elif changed.name != cross.name or log.exists():
        raise AssertionError("unchanged scalac input started a recorder or selected another entry")
    if plant == "changed product manifest":
        if not (producer / "teq-products.json").read_bytes().endswith(b" "):
            raise AssertionError("producer manifest did not change at the planted byte")
        rebuilt = work / "fresh-cache"
        shutil.copytree(base, rebuilt / base.name)
        os.environ["LIBRARY_MEMBERS_CACHE"] = str(rebuilt)
        fresh = changed_run("fresh", True)
        if fresh.name != cross.name or os.environ["EXPECTED_VIEW"] not in log.read_text():
            raise AssertionError("fresh cross capture did not read the same class path")
    print(CROSS_PLANTS[plant][1])


def shifted_pool(work):
    defects = table_lines(HERE / "oracle-defects.tsv", profile_members.DEFECT_HEADER)
    observed = []
    for line in defects:
        fixture, owner, index, tag, target, name, desc, *_ = line.split("\t")
        observed.append("\t".join((fixture, "scalac", "scalac", owner, index, tag, target, name, desc,
                                   "member missing", "no indexed difference", "unplaced")))
    observed.extend(table_lines(HERE / "unresolved.tsv", profile_members.POOL_HEADER))
    moved = []
    for line in observed:
        row = line.split("\t")
        row[4] = str(int(row[4]) + 1)
        moved.append("\t".join(row))
    cases = fixtures()
    profile_members.check_resolution(moved, set(cases), cases, False, work)
    print("symbolic resolution inventory unchanged")


POLYMORPHIC = {
    "signature-polymorphic descriptor's class missing":
        (1, "unresolved Main java/lang/invoke/MethodHandle.invokeExact:(LMissing;)V: class missing: Missing"),
    "signature-polymorphic descriptor's class present": (0, "signature-polymorphic call: 0 unresolved"),
}
POLYMORPHIC_SOURCE = """import java.lang.invoke.*;
public class Main {
  public static void main(String[] args) throws Throwable {
    MethodHandle h = MethodHandles.empty(MethodType.methodType(void.class, Object.class));
    Missing x = null;
    h.invokeExact(x);
  }
}
class Missing {}
"""


WAITING = {"compiler leaving a descendant": "at its bound of 0.5 s, its descendant gone"}
OUTER = {"runner ended while a plant's stage runs": "the runner ended within a second of its signal, the stage gone"}
GROUP_NAMES = ("resolution", "operands", "records", "compiler", "endings", "status", "bindings",
               "options", "cache", "cross-cache", "polymorphic", "exit", "diagnostics", "stderr", "rendering", "relocation",
               *population_plants.KINDS, "waiting", "runner ended")
GROUPS = (RESOLUTION, PLANTS, CLOSED, COMPILER, PROCESS_PLANTS, STATUS_PLANTS, BINDINGS, OPTIONS, CACHE_PLANTS,
          CROSS_PLANTS, POLYMORPHIC, *([plant] for plant in stage_plants.PLANTS), *population_plants.GROUPS, WAITING,
          OUTER)
# One byte of each kind of the recorder's inputs, changed in a copy of the tree with the stamp kept
# (tests/support/binding_plants.py).
BINDING = {
    "stale record: module of the suite": ("tests/library-members/capture.py", b"CELL_SECONDS = 240",
                                          b"CELL_SECONDS = 241"),
    "stale record: shared recording module": ("tests/support/program_observation.py", b"DRAIN = 0.5", b"DRAIN = 0.6"),
    "stale record: script a string names": ("tests/support/module-scalac.sh", b"; prints its output",
                                            b"; prints its outpus"),
    "stale record: file a script names": ("tests/tasty/fromtasty/Gate.scala", b"no result in 120 s",
                                          b"no result in 121 s"),
    "stale record: the table's declaration": ("tests/library-members/record-inputs.json", b' "trace"', b'\t"trace"'),
    binding_plants.LIBRARY_KIND: (None, None, None),
}
BINDING_LINE = "stale record: module of the suite"
BINDING_FORMS = {"line": [], "whole": ["--whole"]}
# The shared module the copy check's plant links to the real tree: every run of the suite loads it.
LINKED = "tests/support/program_observation.py"
KINDS = (*GROUP_NAMES, *BINDING, binding_plants.CONTROL, binding_plants.COPY, *binding_plants.DECLARATION_KINDS,
         *witness_plants.KINDS, *jvm_plants.KINDS, "option drops")
# The gate's line runs the first plant of every other kind; the whole runs every plant. These are the observation
# stages' plants, the plants that run the suite's entry in a tree of their own but the one whose fixture's source
# byte changed, the plants that wait on a process or end the runner, and the plants of the stamp's binding and its
# witness but the line's two and its control.
WHOLE_ONLY = ("exit", "diagnostics", "stderr", "rendering", "relocation", "module added", "directory removed",
              "recorder", "recorder restored", "record file", "waiting", "runner ended",
              *(kind for kind in BINDING if kind != BINDING_LINE), binding_plants.COPY,
              *binding_plants.DECLARATION_KINDS,
              *(kind for kind in witness_plants.KINDS if kind not in witness_plants.LINE))


def line_kinds(sample):
    return tuple(kind for kind in KINDS if not (sample and kind in WHOLE_ONLY))


# The stage the ended runner's plant starts in a forked plant: one module built by the compiler TEQ names.
OUTER_STAGE = "a compiler stage"
OUTER_RUNNER = """import multiprocessing, sys
sys.path[:0] = {paths!r}
from pathlib import Path
import selftest
selftest.run_probe({stage!r}, Path({work!r}), multiprocessing.get_context("fork"))
"""


def outer_probe(plant, work):
    """The runner's process with a forked plant whose compiler stage runs, ended as the gate's bound ends a line."""
    import waiting_plant
    cell = work / "plant"
    cell.mkdir(parents=True)
    runner = OUTER_RUNNER.format(paths=[str(HERE), str(ROOT / "tests/support")], stage=OUTER_STAGE, work=str(cell))
    seconds = waiting_plant.outer_bound(plant, work / "outer", runner)
    print(f"{plant}: the runner ended {seconds:.2f} s after its signal: {OUTER[plant]}")


def waiting_probe(plant, work):
    """A compiler whose descendant holds both its streams: its stage ends at the bound with the descendant."""
    import waiting_plant
    name, module = "calibration", "a"
    real = (ROOT / os.environ.get("TEQ", "target/release/teq")).resolve()
    os.environ["TEQ"] = waiting_plant.lingering(work / "tools", "teq", real)
    capture.CELL_SECONDS = 0.5
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    with waiting_plant.timed_stages() as seen:
        result = capture.build(module, fixtures()[name], work / "client", [], library, stage={}, work=work)
    if result != {"failed": module, "kind": "timed out"}:
        raise ValueError(f"{plant}: unexpected compiler result {result}")
    seconds = waiting_plant.waited(plant, seen, work / "tools", "teq")
    print(f"{plant}: timed out after {seconds:.2f} s at its bound of 0.5 s, its descendant gone")


def polymorphic_probe(plant, work):
    source = work / "Main.java"
    source.write_text(POLYMORPHIC_SOURCE)
    capture.succeeded("javac", program_observation.jvm("javac", "-d", work / "compiled", source), PROBE_SECONDS)
    client = work / "client"
    client.mkdir()
    for name in ["Main.class"] + ["Missing.class"] * plant.endswith("present"):
        shutil.copy(work / "compiled" / name, client / name)
    libraries = Libraries(Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve())
    try:
        _, failures, _ = check_pool(Resolver(Scope([], client, libraries), []))
    finally:
        libraries.close()
    for owner, _, _, target, name, desc, reason in failures:
        print(f"unresolved {owner} {target}.{name}:{desc}: {reason}")
    if failures:
        raise ValueError(f"{len(failures)} unresolved")
    print("signature-polymorphic call: 0 unresolved")


def duplicate_field(work):
    from observe import binary_methods

    source = work / "Probe.java"
    source.write_text("public class Probe { public static int unused; public int f() { return 1; } }")
    capture.succeeded("javac", program_observation.jvm("javac", "-d", work, source), PROBE_SECONDS)
    path = work / "Probe.class"
    raw = bytearray(path.read_bytes())

    class Located(ClassFile):
        def member(self, reader):
            start = reader.at
            member = super().member(reader)
            if member[1:3] == ("unused", "I"):
                self.field = start, reader.at
            return member

    cls = Located(raw)
    assert len(cls.fields) == 1
    start, end = cls.field
    struct.pack_into(">H", raw, start - 2, 2)
    raw[end:end] = raw[start:end]
    path.write_bytes(raw)
    library = Libraries(Path(os.environ["LIBRARY_MEMBERS_SL"]))
    try:
        binary_methods(Scope([], work, library))
    finally:
        library.close()


def probe(plant, work):
    if plant in WAITING:
        waiting_probe(plant, work)
        return []
    if plant in OUTER:
        outer_probe(plant, work)
        return []
    if plant == OUTER_STAGE:
        capture.build("a", fixtures()["calibration"], work / "client", [],
                      Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve(), stage={}, work=work)
        return []
    if plant in population_plants.PLANTS:
        population_plants.probe(plant, work)
        return []
    if plant in stage_plants.PLANTS:
        stage_plants.probe(plant, work, *baseline())
        return []
    if plant == "empty option group":
        # Each form's last line is refused with any one of its kinds at zero: the line's every kind but those of
        # WHOLE_ONLY, the whole's every kind.
        for kinds in (line_kinds(True), line_kinds(False)):
            for kind in kinds:
                empty_kind_plant("library-members", kinds, kind)
        print("zero option count refused")
        return []
    if plant == "duplicate unreferenced field":
        duplicate_field(work)
        return []
    if plant == "changed reader family":
        method = ["Client", "use", "()V"]
        old = ["invokevirtual", "Producer", "f", "()I", False, "a"]
        want = [{"method": method, "refs": [old]}]
        got = [{"method": method, "refs": [[*old[:3], "()J", *old[4:]]]}]
        diffs, _ = compare(want, got)
        evidence = work / "families"
        evidence.write_text("Producer\tf\t()I\tplain method\n")
        scope = SimpleNamespace(client={}, runtime={}, libraries=SimpleNamespace(owners={}))
        def observed(flags):
            families = profile_members.Families(scope, [], evidence)
            families.resolver.lookup = lambda *args: [("Producer", flags)]
            return profile_members.Profile("cell").comparison("scalac", want, got, diffs, families)
        judge_known(observed(1), observed(1 | 0x0040))
        return []
    if plant == "moved constant-pool entries":
        shifted_pool(work)
        return []
    if plant in POLYMORPHIC:
        polymorphic_probe(plant, work)
        return []
    if plant == "non-canonical paths":
        noncanonical_probe(plant, work)
        return []
    if plant in CROSS_PLANTS:
        cross_cache_probe(plant, work)
        return []
    if plant in CACHE_PLANTS:
        cache_probe(plant, work)
        return []
    if plant in OPTIONS:
        option_probe(plant, work)
        return []
    if plant in PROCESS_PLANTS or plant in STATUS_PLANTS:
        process_probe(plant, work)
        return []
    if plant in BINDINGS:
        binding_probe(plant)
        return []
    if plant in RESOLUTION:
        resolution_probe(plant, work)
        return []
    if plant in {"oracle timed out", "oracle failed"}:
        batch_option_probe(plant, work, "time.sleep(5)" if plant == "oracle timed out" else "sys.exit(2)")
        return []
    if plant == "control":
        path = work / "module.status"
        path.write_text("0\tscalac\tok\t\n")
        capture.read_status(path, ["b"])
    if plant in COMPILER:
        cases = fixtures()
        records, _ = baseline()
        name = "cal-50-collision"
        want = [row for row in records[name] if "refused" in row]
        oracle, = want
        module = oracle["refused"]
        compiler = work / "compiler"
        compiler.write_text("#!/bin/sh\nexec sleep 5\n")
        compiler.chmod(0o755)
        os.environ["TEQ"] = str(compiler)
        bound = capture.CELL_SECONDS
        capture.CELL_SECONDS = 0.05

        def result():
            return capture.build(module, cases[name], work / "client", [], work)

        error = result()
        if error != {"failed": module, "kind": "timed out"}:
            raise ValueError(f"unexpected compiler result {error}")
        failure = {tsv(name, "scalac", d) for d in compare(want, [error])[0]}
        if plant == "compiler timed out":
            judge_known(set(), failure)
        else:
            capture.CELL_SECONDS = bound
            diagnostic = dict(oracle["diagnostic"])
            diagnostic["col"] = diagnostic.pop("column")
            diagnostic["message"] = "\n".join(diagnostic["message"])
            diagnostic["shown"] = (f"{diagnostic['file']}:{diagnostic['line']}:{diagnostic['col']}: "
                                   f"error: {diagnostic['message']}")
            (work / "reply").write_text(json_text(diagnostic) + "\n")
            compiler.write_text('#!/bin/sh\nwhile [ "$1" != --diagnostics ]; do shift; done\n'
                                'cat reply > "$2" || exit 2\nexit 1\n')
            recovered = result()
            if not recovered or "refused" not in recovered:
                raise ValueError(f"expected an answering compiler: {recovered}")
            changes, stats = compare(want, [recovered])
            if changes or stats["refused alike"] != 1:
                raise ValueError(f"recovered diagnostic differs: {changes}")
            judge_known(failure, {tsv(name, "scalac", d) for d in changes})
        return []
    cases = fixtures()
    name = "cal-50-collision" if plant == "code" else "calibration"
    source = cases[name]
    path = HERE / RECORDS / (name + ".jsonl")
    if plant == "unlisted no oracle":
        header, *lines = path.read_bytes().splitlines(keepends=True)
        rows = [json.loads(line) for line in lines]
        rows = [r for r in rows if (r["fixture"], r.get("over")) != ("calibration", "teq")]
        rows.append(dict(fixture="calibration", over="teq", producer_refused={"failed": "a", "kind": "panic"}))
        payload = "".join(json_text(r) + "\n" for r in rows)
        meta = json.loads(header) | {"records": hashlib.sha256(payload.encode()).hexdigest()}
        path = work / path.name
        path.write_text(json_text(meta) + "\n" + payload)
        read_record(path, name, source)
        return []
    if plant in {"absent method", "malformed operand", "repeated method", "unknown method"}:
        header, *lines = path.read_bytes().splitlines(keepends=True)
        i = next(i for i, line in enumerate(lines) if b'"fixture":"calibration","method":' in line
                 and json.loads(line)["upstream"])
        row = json.loads(lines[i])
        if plant == "absent method":
            lines.pop(i)
        elif plant == "repeated method":
            lines.append(lines[i])
        elif plant == "malformed operand":
            row["upstream"][0].pop()
            lines[i] = (json_text(row) + "\n").encode()
        else:
            row["method"][1] = "absentFromClient"
            lines.append((json_text(row) + "\n").encode())
        payload = b"".join(lines)
        meta = json.loads(header)
        meta["records"] = hashlib.sha256(payload).hexdigest()
        path = work / path.name
        path.write_bytes((json_text(meta) + "\n").encode() + payload)
        changed, _ = read_record(path, name, source)
        recorded = {tuple(r["method"]) for r in changed if "method" in r and "over" not in r}
        original, facts = baseline()
        library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
        ProductCache(work, library, original, facts).prepare_products([("calibration", cases["calibration"])], 1)
        emitted = set()
        for p in (work / "products/calibration/oracle").rglob("*.class"):
            c = ClassFile(p.read_bytes())
            emitted.update((c.this[1], member, desc) for _, member, desc, _ in c.methods)
        check_method_keys("calibration", recorded, emitted)
        return []
    records, _ = baseline()
    if plant in {"code", "duplicate", "missing"}:
        meta, *rows = path.read_bytes().decode().splitlines()
        if plant == "code":
            i = next(i for i, row in enumerate(rows) if "refused" in json.loads(row))
            row = json.loads(rows[i])
            row["diagnostic"]["id"] = "corrupted"
            rows[i] = json_text(row)
        elif plant == "duplicate":
            rows.append(rows[0])
        else:
            rows = [r for r in rows if json.loads(r)["fixture"] != "calibration"]
        path = work / path.name
        payload = "".join(row + "\n" for row in rows)
        if plant != "code":
            meta = json_text(json.loads(meta) | {"records": hashlib.sha256(payload.encode()).hexdigest()})
        path.write_text(meta + "\n" + payload)
        read_record(path, name, source)
        return []
    known = set()
    if plant in {"message", "column"}:
        row = next(r for rs in records.values() for r in rs if r.get("diagnostic", {}).get("column"))
        got = copy.deepcopy(row)
        if plant == "column":
            got["diagnostic"]["column"] += 1
        else:
            got["diagnostic"]["message"].append("changed line")
        want, actual = [row], [got]
    elif plant == "interface":
        row, i = next((r, i) for rs in records.values() for r in rs for i, ref in enumerate(r.get("refs", []))
                      if ref[0] == "invokeinterface")
        got = copy.deepcopy(row)
        got["refs"][i][0] = "invokevirtual"
        got["refs"][i][4] = False
        want, actual = [row], [got]
    else:
        group = [r for r in records["calibration"] if "over" not in r]
        row, i = next((r, i) for r in group for i, ref in enumerate(r.get("refs", [])) if ref[2] == "pick")
        target = row["refs"][i]
        other = next(m[3] for r in group for m in r.get("producer", [])
                     if m[0] == target[1] and m[2] == "pick" and m[3] != target[3])
        got = copy.deepcopy(row)
        want, actual = [row], [got]
        refs = got["refs"]
        if plant == "overload":
            refs[i][3] = other
        elif plant == "owner":
            refs[i][1] = "changed/H"
        elif plant == "drop":
            refs.pop(i)
        elif plant == "swap":
            j = next(j for j, ref in enumerate(refs) if ref != refs[i])
            refs[i], refs[j] = refs[j], refs[i]
        elif plant == "method":
            actual = [{"empty": True}]
        elif plant == "stale":
            stale = copy.deepcopy(row)
            stale["refs"][i][3] = other
            known = {tsv(row["fixture"], "scalac", d) for d in compare(want, [stale])[0]}
    lines = {tsv(row["fixture"], "scalac", d) for d in compare(want, actual)[0]}
    judge_known(known, lines)
    return []


# A probe may build one fixture with scalac: the bound is a hang's, not a measure.
PROBE_SECONDS = 240


def probe_status(plant, work):
    try:
        failures = probe(plant, work)
    except ValueError as exc:
        failures = [str(exc)]
    for msg in failures:
        print(msg)
    return int(bool(failures))


ENDING = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}
# A forked plant leads a group of its own and its stages each another, which the end of its group does not reach: it
# is asked to end first, and its guard (program_observation's, which the fork inherits) ends its stages' sessions. Its
# group is killed when it has not ended this many seconds later.
ASKED = 0.5
FORKED = set()
PREVIOUS = {}


def end_forked(child):
    for signum in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(child.pid, signum)
        except ProcessLookupError:
            return
        if signum == signal.SIGTERM:
            wait([child.sentinel], ASKED)


def forked_ended(signum, frame):
    """The runner is ended: its forked plants first, in two steps, then what the signal did before."""
    for child in list(FORKED):
        end_forked(child)
    previous = PREVIOUS[signum]
    if callable(previous):
        return previous(signum, frame)
    signal.signal(signum, signal.SIG_DFL)
    signal.raise_signal(signum)


def guard_forked():
    if threading.current_thread() is threading.main_thread():
        for signum in ENDING:
            previous = signal.getsignal(signum)
            if previous not in (signal.SIG_IGN, None, forked_ended):
                PREVIOUS[signum] = previous
                signal.signal(signum, forked_ended)


guard_forked()


def child_probe(plant, work):
    os.setsid()
    FORKED.clear()
    program_observation.LIVE.clear()
    signal.pthread_sigmask(signal.SIG_UNBLOCK, ENDING)
    with (work / "stdout").open("w") as out, (work / "stderr").open("w") as err:
        os.dup2(out.fileno(), 1)
        os.dup2(err.fileno(), 2)
        sys.stdout, sys.stderr = out, err
        sys.exit(probe_status(plant, work))


def run_probe(plant, work, context):
    if context is None:
        status, timed_out, stdout, stderr = program_observation.bounded(
            [sys.executable, __file__, "--probe", plant, "--work", work], PROBE_SECONDS)
        if timed_out:
            raise subprocess.TimeoutExpired(plant, PROBE_SECONDS)
        return subprocess.CompletedProcess(plant, status, stdout.decode(), stderr.decode())
    # `bounded` starts a command; a fork keeps the one validated record. The same bound; the end in two steps.
    child = context.Process(target=child_probe, args=(plant, work))
    signal.pthread_sigmask(signal.SIG_BLOCK, ENDING)
    try:
        child.start()
        FORKED.add(child)
    finally:
        signal.pthread_sigmask(signal.SIG_UNBLOCK, ENDING)
    try:
        child.join(PROBE_SECONDS)
        if child.is_alive():
            end_forked(child)
            child.join()
            raise subprocess.TimeoutExpired(plant, PROBE_SECONDS)
    finally:
        FORKED.discard(child)
    return subprocess.CompletedProcess(plant, child.exitcode, (work / "stdout").read_text(),
                                      (work / "stderr").read_text())


def checked(sample, work):
    """The self-test as the runner runs it, in its own process: its last line counts the kinds of its form, each
    above zero."""
    output = StringIO()
    try:
        with redirect_stdout(output):
            status = run_plants(sample, work)
    finally:
        print(output.getvalue(), end="", flush=True)
    if status:
        last = output.getvalue().rstrip("\n").rpartition("\n")[2]
        raise ValueError(f"a self-test plant returned an unexpected result: {last}")
    return check_summary("library-members", output.getvalue(), line_kinds(sample))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe")
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    if not os.environ.get("LIBRARY_MEMBERS_SL"):
        os.execv(HERE / "run.sh", [str(HERE / "run.sh"), "--self-test", *sys.argv[1:]])
    if args.work is not None:
        args.work = args.work.resolve()
    if args.probe:
        return probe_status(args.probe, args.work)
    base = ROOT / "out/library-members"
    base.mkdir(parents=True, exist_ok=True)
    try:
        checked(args.sample, args.work or Path(tempfile.mkdtemp(dir=base)))
    except ValueError as exc:
        print(f"FAIL library-members: {exc}", flush=True)
        return 1
    return 0


def run_plants(sample, work):
    # Forks inherit one validated record. A plant's edits stay in its own process.
    context = None
    if "fork" in multiprocessing.get_all_start_methods():
        baseline()
        context = multiprocessing.get_context("fork")
    work.mkdir(parents=True, exist_ok=True)
    completed = Counter()
    group_of = {plant: label for label, group in zip(GROUP_NAMES, GROUPS, strict=True) for plant in group}
    plants = {**RESOLUTION, **PLANTS, **CLOSED, **COMPILER}
    plants.update({name: "unlisted compiler failure: cal-35" for name in PROCESS_PLANTS})
    plants.update({name: ("unlisted compiler failure: cal-35" if side == "teq"
                          else "scalac " + ("process " if mode == "panic with diagnostic" else "") + REFUSALS[mode][2])
                   for name, (side, mode) in STATUS_PLANTS.items()})
    plants.update(BINDINGS)
    plants.update(OPTIONS)
    with_exit = {**CACHE_PLANTS, **CROSS_PLANTS, **POLYMORPHIC, **population_plants.PLANTS}
    for plant, (fixture, field) in stage_plants.PLANTS.items():
        with_exit[plant] = ((1, f"stale observation: {fixture}\t{stage_plants.product(field)}\t") if field else
                            (0, f"{fixture}: stage and listed line unchanged after relocation"))
    with_exit["source root in producer pickle"] = (0, OPTIONS["source root in producer pickle"])
    with_exit["empty option group"] = (0, CLOSED["empty option group"])
    with_exit["moved constant-pool entries"] = (0, RESOLUTION["moved constant-pool entries"])
    with_exit.update({name: (0, reason) for name, reason in (*WAITING.items(), *OUTER.items())})
    plants.update({name: reason for name, (_, reason) in with_exit.items()})
    grouped = [name for group in GROUPS for name in group]
    if sorted(grouped) != sorted(plants) or not all(GROUPS) or not set(WHOLE_ONLY) < set(KINDS):
        print("library-members self-test: the groups do not hold each plant once")
        return 1
    kinds = line_kinds(sample)
    selected = ([next(iter(group)) for label, group in zip(GROUP_NAMES, GROUPS) if label in kinds] if sample
                else list(plants))
    for name in ["control", *selected]:
        cell = work / name
        cell.mkdir()
        try:
            run = run_probe(name, cell, context)
        except subprocess.TimeoutExpired:
            print(f"{name}: timed out at its bound of {PROBE_SECONDS} s")
            return 1
        if name == "control" and run.returncode == 0:
            print("control passed (exit 0)")
        elif name in plants and run.returncode == with_exit.get(name, (1, ""))[0] and plants[name] in run.stdout:
            reason = plants[name]
            if name in PROCESS_PLANTS or name in STATUS_PLANTS and STATUS_PLANTS[name][0] == "teq":
                kind = (ENDINGS[PROCESS_PLANTS[name][0]][1] if name in PROCESS_PLANTS
                        else REFUSALS[STATUS_PLANTS[name][1]][2])
                reason = f"unlisted {kind} at cal-35/scalac/b"
            if name in {"message", "column"}:
                failure = next(line for line in run.stdout.splitlines() if line.startswith("unlisted refusal: "))
                before, after = (json.loads(v)[1] for v in failure.split("\t")[5:7])
                if name == "column" and before[:3] == after[:3] and before[4] == after[4] and after[3] == before[3] + 1:
                    reason += f", column {before[3]} -> {after[3]}"
                elif name == "message" and before[:4] == after[:4] and after[4] == [*before[4], "changed line"]:
                    reason += ", changed message at the same place"
                else:
                    print(f"{name}: the wrong diagnostic component changed: {failure}")
                    return 1
            print(f"{name}: {reason} (exit {run.returncode})")
            completed[group_of[name]] += 1
        else:
            print(f"{name}: unexpected exit {run.returncode}\n{run.stdout}{run.stderr}")
            return 1
    from record import AGAIN, STAMP, version
    bound = 0
    for kind in (*binding_plants.plants(work, "library-members", BINDING, BINDING_FORMS, BINDING_LINE, sample, AGAIN,
                                        record=STAMP, variable="LIBRARY_MEMBERS_SL", linked=LINKED),
                 *witness_plants.plants("library-members", version(), sample, record=STAMP, digested="capture.py"),
                 *jvm_plants.plants(work / "jvm", lambda out, dest, source: [
                     "bash", "-c", capture.MODULE_BUILD, "module", out, os.environ["LIBRARY_MEMBERS_SL"], dest,
                     source.parent, source], capture.ROOT)):
        completed[kind] += 1
        bound += 1
    from option_plants import plants as option_plants
    import option_probe as delivery
    delivery.SAMPLE = sample
    dropped = 0
    for reason in option_plants(work / "option delivery", Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()):
        print("option drop: " + reason)
        completed["option drops"] += 1
        dropped += 1
    print(summary("library-members", len(selected) + bound + dropped, completed, kinds))
    return 0


if __name__ == "__main__":
    sys.exit(main())
