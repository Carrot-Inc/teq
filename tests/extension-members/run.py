#!/usr/bin/env python3
"""tests/extension-members/run.py <teq> [<label>] [--jobs N] [--expect FILE] [--write-expected] [--redo-stale]: the
extension-members table on one teq binary (gen.py makes the cells into out/extension-members/cells first).

scalac 3.8.4 (dotty-multi, one JVM) compiles every cell of cells.tsv and the JVM runs each it accepts: the oracle. teq
then runs each cell in the interpreter, builds and runs it as JavaScript (node) and on the JVM (java); a macro twin, where
the interpreter computes at compile time what the product prints, is built and run on JavaScript and the JVM. Each leg is
judged on its own build and run against scalac's run (exit status zero or not, and stdout): right, wrong value (it ran
and printed otherwise, or exited otherwise), refused (teq reported errors: exit 1 and its `N errors found` line),
crashed (teq panicked: exit 101). Cells scalac refuses are judged too: refused as scalac, or a wrong acceptance. A tool
that could not start, was killed or timed out building is no verdict: VOID. Writes <label>.tsv, <label>.summary.txt and
work-<label>/ (every leg's record). Exits 1 when a record is stale or missing, or a leg or a cell could not be judged
(VOID): no result is never counted as a verdict. Waits while a file TEQ_WAIT_FILE names exists."""
import hashlib, json, os, re, subprocess, sys, time
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent.parent / "support"))
from jvm import java, javap, scala_cli, LOG_OPTIONS  # noqa: E402  every JVM the runner starts: tests/support/jvm.py
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "out" / "extension-members"
CELLS = OUT / "cells"
teq = sys.argv[1]
label = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "tree"
jobs = int(sys.argv[sys.argv.index("--jobs") + 1]) if "--jobs" in sys.argv else 3
# scala-cli resolves offline from the coursier cache; a hosted job without the cache warm sets
# EXTENSION_MEMBERS_ONLINE=1 so that it fetches scala3-compiler and Scala.js's linker once.
OFFLINE = [] if os.environ.get("EXTENSION_MEMBERS_ONLINE") else ["--offline"]
SL = os.path.join(os.environ.get("COURSIER_CACHE", os.path.expanduser("~/.cache/coursier/v1")), "https/repo1.maven.org/maven2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar")
# The wait file: while a file the environment variable TEQ_WAIT_FILE names exists (several separated by `:`), the
# runner waits before a scalac batch; unset, it does not wait.
WAIT_FILES = tuple(f for f in os.environ.get("TEQ_WAIT_FILE", "").split(os.pathsep) if f)
work = OUT / f"work-{label}"
work.mkdir(exist_ok=True)
manifest = json.loads((CELLS / "manifest.json").read_text())
# Every record is bound to what it was made from (`src`): its cell's sources, the files and scalac flags its cells.tsv
# line gives, and the oracle's identity (scalac/Multi.scala, which fixes scalac's version and options; tests/support/jvm.py and its argument file, how every
# JVM is started; and the scala-library jar on the class path); a run's record carries the digest of the compilation it ran. teq's legs are
# bound to the binary too (`teq`). A record of other bytes is STALE: the run fails (exit 1) unless --redo-stale makes it
# again.
REDO = "--redo-stale" in sys.argv
TEQ_ID = hashlib.sha256(Path(teq).read_bytes()).hexdigest()[:20]
ORACLE_ID = hashlib.sha256((HERE / "scalac" / "Multi.scala").read_bytes() + b"\0" + (HERE.parent / "support" / "jvm.py").read_bytes() + b"\0" + Path(LOG_OPTIONS).read_bytes() + b"\0" + SL.encode() + b"\0"
                           + (Path(SL).read_bytes() if Path(SL).exists() else b"missing")).hexdigest()[:20]
# The descriptors leg reads javap's text by this runner's own functions: its records are bound to this file's bytes too.
RUNNER_ID = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:20]
CELL_LINES = {l.split("\t")[0]: l.split("\t") for l in (CELLS / "cells.tsv").read_text().splitlines() if l}
stale = []


def cell_digest(cid):
    h = hashlib.sha256(ORACLE_ID.encode() + b"\0")
    f = CELL_LINES.get(cid, [cid, "", "", ""])
    h.update(("\t".join(f[2:4] + [""] * (2 - len(f[2:4])))).encode() + b"\0")
    for f in sorted((CELLS / cid).glob("*.scala")):
        h.update(f.name.encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()[:20]


ERRORS_FOUND = re.compile(r"^\d+ errors? found$", re.M)


def failure_kind(r):
    """What a failed teq build says: `refused` (it reported errors: exit 1 and its `N errors found` line), `crashed`
    (it panicked: exit 101), or None: it could not start, was killed or timed out, which is no verdict."""
    if r["rc"] == 1 and ERRORS_FOUND.search(r.get("err", "")):
        return "refused"
    if r["rc"] == 101 and "panicked" in r.get("err", ""):
        return "crashed"
    return None


def ran(r):
    """Whether a run (node, java, the interpreter) ran: it timed out (a verdict: the program did not end) or it exited
    by itself; a command that could not start (126, 127) or was killed by a signal did not."""
    return r["rc"] == "timeout" or (isinstance(r["rc"], int) and r["rc"] >= 0 and r["rc"] not in (126, 127))


def batch(cids, root):
    """scalac over the cells `cids` in one JVM, into `root`; their digests beside the results."""
    gate()
    root.mkdir(exist_ok=True)
    lines = [l for l in (CELLS / "cells.tsv").read_text().splitlines() if l.split("\t")[0] in cids]
    (root / "cells.tsv").write_text("\n".join(lines) + "\n")
    digests = {l.split("\t")[0]: cell_digest(l.split("\t")[0]) for l in lines}
    r = sh(scala_cli("run", str(HERE / "scalac"), *OFFLINE, "-q", "--",
            str(root / "cells.tsv"), str(root), SL), HERE, 3000)
    if r["rc"] != 0:
        print("scalac batch failed:", r["err"][-500:])
        sys.exit(1)
    (root / "digests.json").write_text(json.dumps(digests))
    return root


def gate():
    for i in range(40):
        if not any(os.path.exists(f) for f in WAIT_FILES):
            return
        if i == 0:
            print(f"a wait file present {time.strftime('%H:%M', time.gmtime())}: waiting", flush=True)
        time.sleep(60)
    print("run.py: STOPPED: a wait file stayed forty minutes", flush=True)
    os._exit(3)


def sh(cmd, cwd, timeout):
    try:
        p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, errors="replace")
        return {"rc": p.returncode, "out": p.stdout, "err": p.stderr[-2000:]}
    except subprocess.TimeoutExpired as e:
        return {"rc": "timeout", "out": (e.stdout or b"").decode(errors="replace") if isinstance(e.stdout, bytes) else (e.stdout or ""), "err": "timeout"}


# 1. scalac: the oracle, one JVM over every cell, then each accepted cell run
sc_root = OUT / "scalac"
all_cells = [l.split("\t")[0] for l in (CELLS / "cells.tsv").read_text().splitlines() if l]
if not (sc_root / "scalac.tsv").exists():
    batch(set(all_cells), sc_root)
scalac = {}
for root in [sc_root] + sorted(OUT.glob("scalac-redo-*")):
    digests = json.loads((root / "digests.json").read_text()) if (root / "digests.json").exists() else {}
    for line in (root / "scalac.tsv").read_text().splitlines():
        f = line.split("\t")
        scalac[f[0]] = {"errors": int(f[1]), "outdir": f[3], "diags": f[4] if len(f) > 4 else "", "src": digests.get(f[0])}
behind = [cid for cid in all_cells if cid not in scalac or scalac[cid]["src"] != cell_digest(cid)]
if behind and REDO:
    root = batch(set(behind), OUT / f"scalac-redo-{time.strftime('%Y%m%dT%H%M%S', time.gmtime())}")
    digests = json.loads((root / "digests.json").read_text())
    for line in (root / "scalac.tsv").read_text().splitlines():
        f = line.split("\t")
        scalac[f[0]] = {"errors": int(f[1]), "outdir": f[3], "diags": f[4] if len(f) > 4 else "", "src": digests.get(f[0])}


def entry_of(cid):
    if cid.endswith("__twin"):
        return manifest[cid[: -len("__twin")]]["twin"]["entry"]
    return manifest[cid]["entry"]


def sc_run(cid):
    rec = work / cid / "scalac.run.json"
    src = cell_digest(cid)
    s = scalac.get(cid)
    if s is not None and s["src"] != src:
        stale.append(f"{cid} scalac batch")
        return {"rc": "stale", "out": "", "err": "scalac's record is of other bytes"}
    if rec.exists():
        r = json.loads(rec.read_text())
        if r.get("src") == src:
            return r
        if not REDO:
            stale.append(f"{cid} scalac run")
            return {"rc": "stale", "out": "", "err": "the run's record is of other bytes"}
    if s is None:
        r = {"rc": "missing", "out": "", "err": "no scalac record"}
    elif s["errors"] > 0:
        r = {"rc": "refused", "out": "", "err": s["diags"][:2000]}
    else:
        r = sh(java("-cp", f"{s['outdir']}:{SL}", entry_of(cid)), HERE, 60)
    r["src"] = src
    (work / cid).mkdir(exist_ok=True)
    rec.write_text(json.dumps(r))
    return r


def leg(cid, files, cwd, name, entry):
    """One teq leg's record: interp, js or jvm."""
    w = work / cid
    w.mkdir(exist_ok=True)
    rec = w / f"{name}.json"
    src = cell_digest(cid) + ("/" + RUNNER_ID if name == "descriptors" else "")
    if rec.exists():
        r = json.loads(rec.read_text())
        if r.get("src") == src and r.get("teq") == TEQ_ID:
            return r
        if not REDO:
            stale.append(f"{cid} {name}")
            return {"rc": "stale", "out": "", "err": "the record is of other bytes"}
    paths = [str(cwd / f) for f in files]
    # a twin holds two entry points, the program's and the twin's: its build names the twin's
    main = ["--main", entry] if cid.endswith("__twin") else []
    if name == "descriptors":
        # Every method of every class scalac writes for the program (its JVM name: a target name, an encoded operator,
        # an accessor, a constructor, a bridge, a forwarder), against the same classes of the JVM leg's jar (made
        # first: `one` asks this leg after the JVM's). A class of scalac's the jar lacks is a member `<missing class>`
        # of it; an observation of scalac's with no member at all fails closed (a program's classes have members).
        s = scalac.get(cid)
        jar = w / "out.jar"
        theirs_classes = class_names_in(s["outdir"]) if s else []
        in_jar = set(class_names_in(jar)) if jar.exists() else set()
        theirs = descriptors_of(s["outdir"], theirs_classes, cwd) if s else None
        mine = descriptors_of(str(jar), [c for c in theirs_classes if c in in_jar], cwd) if jar.exists() else None
        if mine is not None:
            mine = sorted(mine + [[c, "<missing class>", ""] for c in theirs_classes if c not in in_jar])
        if mine is None or theirs is None or not theirs:
            # no record kept: the next run asks again
            return {"rc": "missing", "out": "", "err": "the descriptors could not be read, the jar is missing, or scalac's classes showed no member"}
        else:
            r = {"rc": 0, "out": json.dumps(mine), "err": "", "theirs": json.dumps(theirs)}
    elif name == "interp":
        r = sh([teq, "interp", *paths], cwd, 120)
    elif name == "js":
        b = sh([teq, "compiler", "build", *paths, *main, "-o", str(w / "out.js")], cwd, 240)
        r = {"build": b, **(sh(["node", str(w / "out.js")], cwd, 60) if b["rc"] == 0 else {"rc": "refused", "out": "", "err": b["err"]})}
    elif name == "jvm":
        b = sh([teq, "compiler", "build", *paths, *main, "--target", "jvm", "--classpath", SL, "-o", str(w / "out.jar")], cwd, 240)
        r = {"build": b, **(sh(java("-cp", f"{w / 'out.jar'}:{SL}", entry), cwd, 60) if b["rc"] == 0 else {"rc": "refused", "out": "", "err": b["err"]})}
    r["src"], r["teq"] = src, TEQ_ID
    rec.write_text(json.dumps(r))
    return r


# A lambda's body and its deserializer are each compiler's own plumbing, named by its own scheme, no member of the
# program's: left out of the descriptors leg.
LAMBDA_PLUMBING = re.compile(r"\$anonfun\$|^\$deserializeLambda\$$|^lambda\$")


def descriptors_of(classpath, classes, cwd):
    """(class, member, descriptor) of every method javap shows in `classes`, constructors, bridges, forwarders and
    accessors included, lambda plumbing left out; None when javap could not answer."""
    if not classes:
        return []
    r = sh(javap("-p", "-s", "-cp", classpath, *classes), cwd, 120)
    if r["rc"] != 0:
        return None
    out, cls, member = [], None, None
    for line in r["out"].splitlines():
        h = re.match(r"^(?:[a-z ]*?)(?:class|interface|enum)\s+([\w$.]+)", line)
        if h and not line.startswith(" "):
            cls = h.group(1)
            continue
        m = re.match(r"^\s+[^(]*?([\w$.]+)\(", line)
        if m:
            member = m.group(1).rsplit(".", 1)[-1]
            continue
        d = re.match(r"^\s+descriptor: (\S+)", line)
        if d and member is not None and d.group(1).startswith("(") and not LAMBDA_PLUMBING.search(member):
            out.append([cls, member, d.group(1)])
        if d:
            member = None
    return sorted(out)


def class_names_in(path):
    """The class names a directory of classes or a jar holds."""
    import zipfile
    p = Path(path)
    if p.is_dir():
        return sorted(str(c.relative_to(p))[:-len(".class")].replace("/", ".") for c in p.rglob("*.class"))
    if p.exists():
        with zipfile.ZipFile(p) as z:
            return sorted(n[:-len(".class")].replace("/", ".") for n in z.namelist() if n.endswith(".class") and not n.startswith("META-INF"))
    return []


def stable(out):
    """An output with identity hashes as one word: a lambda's or an object's default toString differs run to run."""
    out = re.sub(r"\$\$Lambda[^@\s]*@[0-9a-f]+", "$$Lambda@<hash>", out)
    return re.sub(r"@[0-9a-f]{5,}\b", "@<hash>", out)


def verdict(oracle, r):
    """A leg against scalac's run, judged on the leg's own record: its build (JavaScript, the JVM) or its compilation in
    the interpreter, then its run. A stale or missing record, a tool that could not start and a run that did not run are
    VOID, before anything else is read."""
    if r is None or oracle is None or oracle["rc"] in ("stale", "missing") or r["rc"] in ("stale", "missing"):
        return "VOID"
    b = r.get("build")
    if b is not None and b["rc"] != 0:
        return failure_kind(b) or "VOID"
    if b is None and r["rc"] != 0 and failure_kind(r):
        return failure_kind(r)
    if not ran(r) or not ran(oracle):
        return "VOID"
    if r["rc"] == "timeout":
        return "wrong value"
    same = (r["rc"] == 0) == (oracle["rc"] == 0) and stable(r["out"]) == stable(oracle["out"])
    return "right" if same else "wrong value"


def printed(r):
    """What a wrong value printed, as a digest: its exit (zero or not) and its stdout read stably. The expected list
    holds it beside the verdict, so a wrong value that changes is a deviation too."""
    return hashlib.sha256(f"{r['rc'] == 0}\0{stable(r['out'])}".encode()).hexdigest()[:12]


def negative(cid, files, cwd, entry, legs):
    """A program scalac refuses, judged on teq's legs: refused as scalac refuses it, or a wrong acceptance."""
    out = {}
    for name in legs:
        r = leg(cid, files, cwd, name, entry)
        b = r.get("build", r) if r.get("rc") not in ("stale", "missing") else r
        if b.get("rc") in ("stale", "missing"):
            out[name] = "VOID"
        elif b["rc"] == 0:
            out[name] = "wrong acceptance"
        elif failure_kind(b) == "refused":
            out[name] = "refused as scalac"
        elif failure_kind(b) == "crashed":
            out[name] = "crashed"
        elif name == "interp" and ran(b) and b["rc"] != "timeout":
            # the interpreter compiled it and its run failed: it accepted the program
            out[name] = "wrong acceptance"
        else:
            out[name] = "VOID"
    return out


def one(cid):
    gate()
    c = manifest[cid]
    cwd = CELLS / cid
    if not c["entry"]:
        # a program whose one entry gen.py could not find is a cell all the same: VOID, named, never left out
        return {"cell": cid, "sources": ",".join(c["sources"]), "scalac": "-", "status": "VOID", "oracle": "no single entry found"}
    o = sc_run(cid)
    row = {"cell": cid, "sources": ",".join(c["sources"]), "scalac": o["rc"]}
    if o["rc"] in ("missing", "stale"):
        row["status"] = "VOID"
        return row
    if o["rc"] == "refused":
        # a program scalac refuses is judged too: teq refusing it as well, or a wrong acceptance
        row["status"] = "scalac refuses"
        row.update(negative(cid, c["files"], cwd, c["entry"], ("interp", "js", "jvm")))
        return row
    row["status"] = "judged"
    row["oracle"] = o["out"].strip().replace("\n", " | ")[:120]
    for name in ("interp", "js", "jvm"):
        r = leg(cid, c["files"], cwd, name, c["entry"])
        row[name] = verdict(o, r)
        if row[name] == "wrong value":
            row[name + "_out"] = (r["out"].strip().replace("\n", " | ") or r["err"].strip().splitlines()[-1:] and r["err"].strip().splitlines()[-1])[:120]
            row[name + "_digest"] = printed(r)
    if c.get("descriptors"):
        jr = leg(cid, c["files"], cwd, "jvm", c["entry"])
        if jr.get("rc") in ("stale", "missing") or jr.get("build", {}).get("rc") != 0:
            row["descriptors"] = "VOID" if jr.get("rc") in ("stale", "missing") else (failure_kind(jr.get("build", jr)) or "VOID")
        else:
            d = leg(cid, c["files"], cwd, "descriptors", c["entry"])
            if d.get("rc") in ("stale", "missing"):
                row["descriptors"] = "VOID"
            else:
                row["descriptors"] = "right" if d["out"] == d["theirs"] else "wrong value"
                if row["descriptors"] == "wrong value":
                    row["descriptors_digest"] = hashlib.sha256(d["out"].encode()).hexdigest()[:12]
                    row["descriptors_out"] = d["out"][:120]
    t = c.get("twin")
    if t:
        tid = t["id"]
        to = sc_run(tid)
        tcwd = CELLS / tid
        if to["rc"] in ("missing", "stale"):
            row["twin"] = "VOID"
        elif to["rc"] == "refused":
            row["twin"] = "scalac refuses the twin"
            neg = negative(tid, t["files"], tcwd, t["entry"], ("js", "jvm"))
            row["twin_js"], row["twin_jvm"] = neg["js"], neg["jvm"]
        else:
            row["twin"] = "judged"
            for name in ("js", "jvm"):
                r = leg(tid, t["files"], tcwd, name, t["entry"])
                row["twin_" + name] = verdict(to, r)
                if row["twin_" + name] == "wrong value":
                    row["twin_" + name + "_out"] = (r["out"].strip().replace("\n", " | ") or r["err"].strip()[-120:])[:120]
                    row["twin_" + name + "_digest"] = printed(r)
    else:
        row["twin"] = "macro program itself" if c["macro"] else "no twin (packages)"
    return row


ids = list(manifest)
with ThreadPoolExecutor(jobs) as pool:
    rows = list(pool.map(one, ids))

LEGS = ("interp", "js", "jvm", "descriptors", "twin_js", "twin_jvm")
KINDS = ("right", "wrong value", "refused", "crashed", "refused as scalac", "wrong acceptance", "VOID")
cols = ["cell", "status", "scalac", "interp", "js", "jvm", "descriptors", "twin", "twin_js", "twin_jvm", "oracle", "interp_out", "js_out", "jvm_out",
        "twin_js_out", "twin_jvm_out", "sources"]
with open(OUT / f"{label}.tsv", "w") as f:
    f.write("\t".join(cols) + "\n")
    for r in rows:
        f.write("\t".join(str(r.get(k, "-")) for k in cols) + "\n")
judged = [r for r in rows if r["status"] == "judged"]
negatives = [r for r in rows if r["status"] == "scalac refuses"]
lines = [f"table {label} ({teq}): {len(rows)} cells, {len(judged)} scalac accepts, {len(negatives)} scalac refuses"]
void = sum(r["status"] == "VOID" for r in rows)
for name in LEGS:
    vs = [r.get(name) for r in rows if r.get(name) not in (None, "-")]
    counts = {k: vs.count(k) for k in KINDS}
    void += counts["VOID"]
    lines.append(f"  {name}: {len(vs)} cells: " + ", ".join(f"{k} {n}" for k, n in counts.items()))
lines.append(f"  twins: {sum(r.get('twin') == 'judged' for r in rows)} judged, {sum(r.get('twin') == 'scalac refuses the twin' for r in rows)} scalac refuses, "
             f"{sum(r.get('twin') == 'macro program itself' for r in rows)} macro programs themselves, {sum(r.get('twin') == 'no twin (packages)' for r in rows)} without a twin")
void += sum(r.get("twin") == "VOID" for r in rows)
lines.append(f"  records of other bytes (stale): {len(stale)}" + (f" ({', '.join(sorted(set(stale))[:8])})" if stale else ""))
lines.append(f"  VOID {void}")

# Every verdict against the expected list (`--expect <file>`, by default expected-<label>.tsv beside the runner):
# `cell <TAB> leg <TAB> verdict`, a wrong value or a wrong acceptance listed by name. A verdict other than the list's,
# a verdict the list lacks, and a listed one the run did not give are each a deviation; any deviation fails the run.
# `--write-expected` writes the list from this run instead (its verdicts then read by a person before committing).
got = {(r["cell"], name): r[name] + (f" {r[name + '_digest']}" if r[name] == "wrong value" else "")
       for r in rows for name in LEGS if r.get(name) not in (None, "-")}
exp_path = Path(sys.argv[sys.argv.index("--expect") + 1]) if "--expect" in sys.argv else HERE / "expected.tsv"
deviations = []
if "--write-expected" in sys.argv:
    exp_path.write_text("".join(f"{c}\t{l}\t{v}\n" for (c, l), v in sorted(got.items())))
    lines.append(f"  expected list written: {exp_path.name} ({len(got)} verdicts)")
elif not exp_path.exists():
    deviations.append(f"no expected list {exp_path.name}")
else:
    exp = {}
    for raw in exp_path.read_text().splitlines():
        if raw.strip() and not raw.startswith("#"):
            c, l, v = raw.split("\t")
            exp[(c, l)] = v
    for k, v in sorted(got.items()):
        if k not in exp:
            deviations.append(f"{k[0]} {k[1]}: {v}, not on the list")
        elif exp[k] != v:
            deviations.append(f"{k[0]} {k[1]}: {v}, the list says {exp[k]}")
    for k in sorted(set(exp) - set(got)):
        deviations.append(f"{k[0]} {k[1]}: listed {exp[k]}, not given by this run")
lines.append(f"  deviations from {exp_path.name}: {len(deviations)}")
lines += [f"    {d}" for d in deviations[:20]]
(OUT / f"{label}.summary.txt").write_text("\n".join(lines) + "\n")
print("\n".join(lines))
sys.exit(1 if void or deviations or stale else 0)
