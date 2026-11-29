#!/usr/bin/env python3
"""Check accessor_access's clients against a reference teq and scalac 3.8.4.

check_accessor_access.py OUT --master BIN --head BIN uses a fresh OUT. Each row of
results.tsv holds one client's spelling, form and target, and all three verdicts.
Master's differences from scalac must match accessor-access-pins.tsv. The
declarations rows compare the lists without constructors, with one separate
constructor check. The raw verdicts and logs stay beside the generated sources.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import subprocess
import zipfile

from accessor_access import clients, pickle_spelling
from run import HERE, LIB
from witnesses import field


def invoke(cmd, log, seconds=120):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=seconds)
    log.write_text(p.stdout + p.stderr)
    return p


def require(cmd, log, seconds=120):
    p = invoke(cmd, log, seconds)
    if p.returncode:
        raise RuntimeError(f"{log}: {p.stderr or p.stdout}")
    return p.stdout


def producers(out, master):
    src = HERE / "declarations/jar/Library.scala"
    cp = {}
    for name, version in (("scala2", "2.13.18"), ("scala3", "3.8.4")):
        dest = out / name
        dest.mkdir()
        require(["scala-cli", "compile", "-S", version, "--server=false", "--workspace",
                 out / (name + "-workspace"), src, "-d", dest], out / (name + ".log"))
        cp[name] = dest.with_suffix(".jar")
        with zipfile.ZipFile(cp[name], "w") as archive:
            for p in sorted(dest.rglob("*")):
                if p.is_file():
                    archive.write(p, p.relative_to(dest))
    cp["product"] = out / "product"
    require([master, "compiler", "build", "--target", "jvm", "--classpath", LIB,
             "--products", cp["product"], src], out / "product.log")
    return cp, pickle_spelling(out / "scala2/s3/Diamond.class")


def runtime(p):
    if p.returncode == 0:
        return ("out", p.stdout.rstrip("\n"))
    lines = p.stderr.splitlines()
    reason = next((l for l in lines if "Exception in thread " in l or l.startswith(("TypeError:", "Caused by:"))),
                  lines[0] if lines else p.stdout.strip())
    return (f"runtime exit {p.returncode}", reason)


def teq_client(work, cp, sources, label, binary, leg):
    dest = work / (label + "-" + leg + (".js" if leg == "js" else ""))
    classpath = os.pathsep.join(map(str, (cp, LIB))) if leg == "jvm" else str(cp)
    args = [binary, "interp"] if leg == "interp" else [binary, "compiler", "build", "--target", leg, "-o", dest]
    diagnostics = work / f"{label}-{leg}.jsonl"
    p = invoke([*args, "--diagnostics", diagnostics, "--classpath", classpath, *sources], work / f"{label}-{leg}.log")
    if p.returncode:
        if p.returncode == 1 and diagnostics.exists():
            records = (json.loads(line) for line in diagnostics.read_text().splitlines())
            errors = [d["message"] for d in records if d["severity"] == "error"]
            if errors:
                return ("refused", "\n".join(errors))
        if leg == "interp":
            return runtime(p)
        return (f"build exit {p.returncode}", p.stderr.strip())
    if leg == "interp":
        return runtime(p)
    run = ["node", dest] if leg == "js" else ["java", "-cp", os.pathsep.join((str(dest), classpath)), "TeqMain"]
    return runtime(invoke(run, work / f"{label}-{leg}-run.log"))


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    for name in ("master", "head"):
        parser.add_argument("--" + name, type=Path, required=True)
    return parser.parse_args()


def oracle(out, master):
    paths, pickle = producers(out, master)
    macro = HERE / "declarations/names/Inspect.scala"
    rows = []
    jobs = []
    for producer, cp in paths.items():
        for spelling, name in (("rendered", "super$s3$Diamond$$f"), ("expanded", "s3$Diamond$$super$f"), ("pickle", pickle)):
            for twin in ("library", "own"):
                for form, source in clients(name, twin == "own"):
                    work = out / "rows" / producer / spelling / twin / form
                    work.mkdir(parents=True)
                    src = work / "Main.scala"
                    src.write_text(source)
                    sources = [src, macro] if form == "declarations" else [src]
                    jobs.append("\t".join(map(str, [work, os.pathsep.join(map(str, (cp, LIB))), *sources])))
                    rows.append(((producer, spelling, name, twin, form), work, cp, sources))
    schedule = out / "jobs.tsv"
    schedule.write_text("\n".join(jobs) + "\n")
    jarcp = require(["scala-cli", "--power", "compile", "-S", "3.8.4", "--server=false", "--print-class-path",
                     "--workspace", out / "oracle-workspace", "--dep", "org.scala-lang:scala3-compiler_3:3.8.4",
                     HERE / "AccessOracle.scala"], out / "oracle-build.log").strip().splitlines()[-1]
    require(["java", "-Xmx2g", "-cp", jarcp, "accessOracle", schedule], out / "oracle.log", 1800)

    return rows


def declaration_list(verdict, constructor=False):
    if verdict[0] != "out":
        return verdict
    names = verdict[1].split(",")
    if constructor:
        return "out", str(names.count("<init>"))
    return "out", ",".join(n for n in names if n != "<init>")


def difference(producer, form, target, ref, old):
    if ref == old:
        return None
    if producer == "scala2" and target in ("js", "interp") and old[0] == "refused" and old[1].partition("\n")[0] == "type Diamond not found":
        return "scala2-loading"
    if form == "constructor" and ref == ("out", "1") and old == ("out", "0"):
        return "missing-constructor"
    if form == "declarations" and ref == ("out", "go,s3$Diamond$$super$f") and old == ("out", "go"):
        return "missing-accessor"
    if form == "structural" and ref[0] == old[0] == "refused" and ref[1].replace("Found:    (t : C)", "Found:    C") == old[1]:
        return "structural-message"
    if ref[0] == "runtime exit 1" and 'java.lang.ClassFormatError: Duplicate method name "s3$Diamond$$super$f"' in ref[1] and old[0] == "out":
        return "duplicate-method"
    return "unclassified"


def check(out, rows, master, head):
    def measure(row):
        key, work, cp, sources = row
        producer, spelling, name, twin, form = key
        errors = (work / "scalac-errors").read_text().strip()
        if errors:
            reference = ("refused", errors)
        else:
            classpath = os.pathsep.join(map(str, (work / "scalac", cp, LIB)))
            reference = runtime(invoke(["java", "-cp", classpath, "Main"], work / "scalac-run.log"))
        for leg in ("jvm", "js", "interp"):
            old = teq_client(work, cp, sources, "master", master, leg)
            new = teq_client(work, cp, sources, "head", head, leg)
            yield (*key, leg), reference, old, new
            if (producer, spelling, twin, form, leg) == ("scala3", "expanded", "library", "declarations", "jvm"):
                constructors = [declaration_list(v, constructor=True) for v in (reference, old, new)]
                yield (producer, spelling, name, twin, "constructor", leg), *constructors

    pins = Counter((HERE / "accessor-access-pins.tsv").read_text().splitlines())
    observed = Counter()
    counts = Counter()
    with (out / "results.tsv").open("w") as stream, ThreadPoolExecutor(max_workers=int(os.getenv("JOBS", 4))) as pool:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["producer", "spelling", "name", "twin", "form", "target", "scalac", "master", "head"])
        for cells in pool.map(lambda r: list(measure(r)), rows):
            for key, ref, old, new in cells:
                producer, spelling, _, twin, form, target = key
                writer.writerow([*key, *(field(kind + " " + msg) for kind, msg in (ref, old, new))])
                if form == "declarations":
                    ref, old, new = map(declaration_list, (ref, old, new))
                kind = difference(producer, form, target, ref, old)
                if kind:
                    observed["\t".join((producer, spelling, twin, form, target, kind))] += 1
                group = producer, form, twin
                counts[group, "cells"] += 1
                counts[group, "master=scalac"] += old == ref
                counts[group, "head=master"] += new == old
                counts[group, "head=scalac"] += new == ref
                if form == "declarations" and kind != "scala2-loading":
                    passed = ref[0] == "out" and new == ref
                else:
                    passed = new == old
                if not passed or kind == "unclassified":
                    print("FAIL", *key, "scalac", ref, "master", old, "head", new)
                    counts[group, "failed"] += 1
    print("producer form twin cells master=scalac head=master head=scalac failed")
    for group in sorted({group for group, _ in counts}):
        print(*group, *(counts[group, k] for k in ("cells", "master=scalac", "head=master", "head=scalac", "failed")))
    failures = sum(n for (_, k), n in counts.items() if k == "failed")
    for row in sorted(observed - pins):
        print("unlisted difference", row)
    for row in sorted(pins - observed):
        print("stale pin", row)
    failures += (pins - observed).total() + (observed - pins).total()
    print(f"{len(rows) * 3} accessor access cells and one constructor check, {len(observed)} pins, {failures} failed")
    return bool(failures)


def main():
    args = options()
    out = args.out.resolve()
    out.mkdir(parents=True)
    master, head = (p.resolve(strict=True) for p in (args.master, args.head))
    return check(out, oracle(out, master), master, head)


if __name__ == "__main__":
    raise SystemExit(main())
