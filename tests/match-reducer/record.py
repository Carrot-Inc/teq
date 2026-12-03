"""The generator of the match reducer suite's expected outputs: scalac 3.8.4's runs of every case, written under
expected/.

Usage (from the repository root): python3 tests/match-reducer/record.py <teq> [case ...]
Every case is compiled by scalac 3.8.4 through the constraint suite's driver (tests/constraint/Recorder.scala), one
compiler JVM per batch: the cases cases.tsv marks `own` (a deep or recursive reduction, whose record the compiler's
stack or time could decide) each in a batch of its own, recorded twice in two JVMs and refused where the two records
differ but for the recurring operations a RecursionOverflow lists (where the stack gave out: the first run's kept, and
said); one that does not finish within OWN_SECONDS is recorded as unobserved (no verdict: every cell of the case red by
name); the rest in one batch. A case's main is run in-process where it has one. scalac's TASTy files, its exit, its
diagnostics whole (severity, file, line, column, code, message with its trace) and its main's output go to
expected/<case>/. Each client of a case (its clients/, compiled with its own headers, else the case's) is compiled by
scalac against scalac's product and recorded under expected/<case>/clients/<client>/. teq only reads the TASTy files
(`teq tasty --trees`: which member's type is inferred), never as an oracle.
"""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import reducer
from reducer import cs


def job(c, work, lib, mode="run"):
    jd = reducer.javac(c, work / "javac")
    cp = ":".join([lib] + ([str(jd)] if jd else []))
    return cp, [c.name, str(work / "main"), mode, cp, " ".join(c.options), *[str(p) for p in c.sources]]


# A case recorded in a batch of its own gets this long; one that does not finish is recorded as unobserved.
OWN_SECONDS = 300


def run_batch(jobs, batch, work, seconds=1800):
    """One scalac JVM over the jobs; every batch shares the driver's one scala-cli workspace under `work`."""
    (batch / "jobs.tsv").write_text("".join("\t".join(j) + "\n" for j in jobs))
    cs.recorder(batch / "jobs.tsv", work, seconds=seconds)


RECURRING = reducer.RECURRING


def unpathed(rec):
    """The record with each message's paths read as their last names (the constraint suite's `unpath`): a path where
    the run happened (scalac names its source file's whole path in a back-end failure) is no observation."""
    rec["diagnostics"] = [d[:5] + [cs.unpath(d[5])] for d in rec["diagnostics"]]
    rec["crash"] = cs.unpath(rec.get("crash"))
    return rec


def comparable(rec, cut):
    """The record but its id; with `cut`, each message cut after scalac's RecursionOverflow heading of the recurring
    operations, whose window is where the JVM's stack gave out (TypeErrors.scala 88-127 at the tag)."""
    out = {k: v for k, v in rec.items() if k != "id"}
    if cut:
        out["diagnostics"] = [d[:5] + [d[5].split(RECURRING)[0]] for d in out["diagnostics"]]
    return out


def main():
    teq = Path(sys.argv[1]).resolve()
    only = set(sys.argv[2:]) or None
    corpus = reducer.cases(only)
    lib = cs.scala_library()
    out_dir = reducer.ROOT / "out" / "match-reducer"
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out_dir) as scratch:
        work = Path(scratch)
        shared = [c for c in corpus if c.row["batch"] != "own"]
        own = [c for c in corpus if c.row["batch"] == "own"]
        cps = {}
        jobs = []
        for c in shared:
            cps[c.name], j = job(c, work / c.name, lib)
            jobs.append(j)
        if jobs:
            (work / "shared").mkdir()
            run_batch(jobs, work / "shared", work)
        unobserved = []
        for c in own:
            try:
                for k in ("", "-again"):
                    cps[c.name], j = job(c, work / (c.name + k), lib)
                    (work / (c.name + k) / "batch").mkdir(parents=True)
                    run_batch([j], work / (c.name + k) / "batch", work, OWN_SECONDS)
            except ValueError as e:
                if "failed (124)" not in str(e):
                    raise
                # scalac did not finish: no verdict, recorded as that (every cell of the case red by name)
                unobserved.append(c.name)
                (work / c.name / "main").mkdir(parents=True, exist_ok=True)
                (work / c.name / "main" / "scalac.json").write_text(json.dumps(
                    {"id": c.name, "exit": None, "unobserved": f"scalac did not finish within {OWN_SECONDS} seconds",
                     "crash": None, "diagnostics": [], "main": None, "output": None}))
                print(f"record: {c.name}: scalac did not finish within {OWN_SECONDS} seconds: recorded as unobserved")
                continue
            a = json.loads((work / c.name / "main" / "scalac.json").read_text())
            b = json.loads((work / (c.name + "-again") / "main" / "scalac.json").read_text())
            if comparable(a, True) != comparable(b, True):
                raise ValueError(f"{c.name}: two scalac runs recorded differently: {comparable(a, False)} / "
                                 f"{comparable(b, False)}")
            if comparable(a, False) != comparable(b, False):
                print(f"record: {c.name}: the recurring operations scalac lists after its RecursionOverflow differ between "
                      f"its two runs (the JVM stack's depth); the rest agrees; the first run's is recorded")
        client_jobs = []
        records = {}
        for c in corpus:
            main_dir = work / c.name / "main"
            rec = json.loads((main_dir / "scalac.json").read_text())
            records[c.name] = rec
            dest = reducer.EXPECTED / c.name
            if dest.exists():
                shutil.rmtree(dest)
            dest.mkdir(parents=True)
            for t in cs.tasty_files(main_dir / "classes"):
                q = dest / "product" / t.relative_to(main_dir / "classes")
                q.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(t, q)
            del rec["id"]
            rec = unpathed(rec)
            (dest / "scalac.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
            if rec["exit"] != 0:
                continue
            for cl in c.clients:
                cd = dest / "clients" / cl.name
                cd.mkdir(parents=True)
                client_jobs.append([f"{c.name}/{cl.name}", str(work / c.name / "clients" / cl.name), "compile",
                                    ":".join([str(main_dir / "classes"), cps[c.name]]), " ".join(cl.options),
                                    str(cl.path)])
        if client_jobs:
            (work / "client-batch").mkdir()
            run_batch(client_jobs, work / "client-batch", work)
            for j in client_jobs:
                case, name = j[0].split("/")
                src = Path(j[1])
                cd = reducer.EXPECTED / case / "clients" / name
                rec = json.loads((src / "scalac.json").read_text())
                del rec["id"]
                rec = unpathed(rec)
                (cd / "scalac.json").write_text(json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
                for t in cs.tasty_files(src / "classes"):
                    q = cd / "product" / t.relative_to(src / "classes")
                    q.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(t, q)
        # the held clients (held.tsv): scalac's front end reading this compiler's product of the case, recorded as the
        # client's held.json, which run.py holds this compiler's client to against both libraries
        held_jobs = []
        for (case, name), _why in sorted(reducer.held().items()):
            c = next((x for x in corpus if x.name == case), None)
            if c is None or records[case]["exit"] != 0:
                continue
            cl = next(x for x in c.clients if x.name == name)
            teq_dir = work / "held" / case / "teq"
            r = subprocess.run([str(teq), "compiler", "build", *map(str, c.sources), "--target", "jvm", "--products",
                                str(teq_dir), *c.teq_flags], capture_output=True, text=True, timeout=300)
            if r.returncode != 0:
                raise ValueError(f"{case}: this compiler did not build the held client's library: {r.stderr[:300]}")
            held_jobs.append([f"{case}/{name}", str(work / "held" / case / name), "compile", ":".join([str(teq_dir), lib]),
                              " ".join(cl.options), str(cl.path)])
        if held_jobs:
            (work / "held-batch").mkdir()
            run_batch(held_jobs, work / "held-batch", work)
            for j in held_jobs:
                case, name = j[0].split("/")
                rec = json.loads((Path(j[1]) / "scalac.json").read_text())
                del rec["id"]
                rec = unpathed(rec)
                (reducer.EXPECTED / case / "clients" / name / "held.json").write_text(
                    json.dumps(rec, indent=1, ensure_ascii=False) + "\n")
        refused = sum(1 for r in records.values() if r["exit"])
        if unobserved:
            print(f"record: unobserved (no verdict within {OWN_SECONDS} seconds): {', '.join(unobserved)}")
        print(f"record: {len(corpus)} cases ({refused} refused by scalac, {len(own)} in batches of their own, each "
              f"recorded twice), {len(client_jobs)} clients, {len(held_jobs)} held, recorded with scalac 3.8.4")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as e:
        print(f"INVALID: {e}", file=sys.stderr)
        sys.exit(2)
