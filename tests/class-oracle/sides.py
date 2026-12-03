"""One side of a cell: its build (scalac 3.8.4's or this compiler's), the rows of the class files it owns (the one
reader, tests/support/class_file_rows.py) and, for a cell with a main class, what the program printed on the JVM.

An observation: {"build": {"exit", "timed_out", "abnormal", "diagnostics"}, "classes": {binary name: rows} where it
built, "run": {"exit", "timed_out", "stdout"} where it built and has a main}. The class files this compiler owns are
its products manifest's (`teq-products.json`): the directory holds this compiler's runtime classes beside them.

What each option this compiler is given leaves to be read (a wrapper that drops one turns the line red by it,
plants.py): `--diagnostics` its file, written on every build (absent: abnormal); `--products` the manifest in that
directory (absent after a build: abnormal); `--target jvm` the manifest's own `target` (another: abnormal; a
command line the compiler refuses, its exit 2, is abnormal with its first line);
`--classpath` the classes a client calls (absent: the client is refused); `--no-cache` the jar cache left unwritten
(`TEQ_CACHE_DIR` set to the cell's own directory: a file in it is abnormal).

A REFUSAL WITH NO RECORD: this compiler ending with the status of a refusal (1, 3: dotty.crashed's documented
ones) with its diagnostics file written and holding no error, the refusal on stderr alone (the JVM back end's
construct it does not lower, exit 3; the TASTy writer's definition it cannot write, exit 1): `refusal` holds stderr's
first line, and the cell's state is its own (compare.UNRECORDED), never a refusal (fail-closed rule 8) and never
abnormal.

`verdict` is the one judge of a build's end for both suites that read classes through the one reader (this one and
tests/lifted-members): built, refused (a documented status with a located error), refused with no record, or
abnormal. Every build writes into a directory its own step has emptied (`scalac_side.emptied`), so a build that did
not run leaves nothing to read; a build that ended 0 and left no products manifest is abnormal (`products_fault`). A
built side's classes are read only once each of them links (class_file_rows.read_linked): where one does not, the
observation holds `unlinked` (every such class with the verifier's first line) and no classes, and the cell's state
is `does not link` (compare.UNLINKED)."""
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "tests" / "support"))
sys.path.insert(0, str(REPO / "tests" / "lifted-members"))
sys.path.insert(0, str(REPO / "tests" / "board"))
import class_file_rows  # noqa: E402
import jvm  # noqa: E402
import program_observation as po  # noqa: E402
import scalac_side as sc  # noqa: E402
from dotty import crashed  # noqa: E402

LIMIT = {"scalac": 300, "teq": 180, "run": 60, "javac": 120}


def write_sources(d, files):
    for name, text in files.items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(text)
    return [d / n for n in sorted(files)]


# A list's line that pins a program with no oracle because a class of scalac's capture does not link: it binds those
# classes with the verifier's first line (`pin_digest`).
PIN = "no oracle: scalac's class does not link"


KNOWN = HERE / "known.tsv"


def pin_digest(faults):
    return hashlib.sha256(json.dumps({"unlinked": faults}, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def pin_line(faults):
    return (pin_digest(faults), "-")


def read_pins(path=KNOWN):
    """{program: its pin's (digest, "-")} of the class oracle's list, the one place a pin is written: this suite's
    whole form and the lifted members' record both read it."""
    out = {}
    for line in Path(path).read_text().splitlines():
        f = line.split("\t")
        if len(f) >= 4 and f[1] == PIN:
            out[f[0]] = (f[2], f[3])
    return out


def pin_faults(unlinked, pins):
    """The faults of the pins: `unlinked` {program: scalac's classes that do not link (class_file_rows.unlinked)},
    `pins` read_pins'. A program in that state with no pin, a pin that does not hold, a pin of a program the reading
    does not observe in that state: each a fault."""
    out = []
    for cid in sorted(unlinked):
        listed, line = pins.get(cid), pin_line(unlinked[cid])
        shown = "; ".join(class_file_rows.shown(f) for f in unlinked[cid])[:200]
        if listed is None:
            out.append(f"{cid}: no oracle, a class of scalac's does not link, and no line pins it ({shown})")
        elif listed != line:
            out.append(f"{cid}: its pinned `{PIN}` line is stale (listed {listed}, observed {line}: {shown})")
    out += [f"{cid}: pinned under `{PIN}`, which the reading does not observe" for cid in sorted(set(pins) - set(unlinked))]
    return out


def owned(d):
    """The class files a build owns, relative to its directory: this compiler's manifest's, or every class file of
    scalac's directory."""
    d = Path(d)
    man = d / "teq-products.json"
    if man.exists():
        return sorted(c for p in json.loads(man.read_text())["products"] for c in p["classes"] if c.endswith(".class"))
    return sorted(str(p.relative_to(d)) for p in d.rglob("*.class"))


def classes(d, classpath=()):
    """{binary name: rows} of the classes a build owns, each linked over the build's directory, `classpath` and the
    library first (class_file_rows.Unlinked where one does not link)."""
    return class_file_rows.read_linked(d, owned(d), [*map(str, classpath), sc.SL])


def linked_build(obs, d, classpath=()):
    """The build's classes, or None with `obs["unlinked"]` holding every class that does not link, each with the
    verifier's first line (class_file_rows.unlinked): the cell's state is then compare.UNLINKED."""
    try:
        return classes(d, classpath)
    except class_file_rows.Unlinked as e:
        obs["unlinked"] = e.faults
        return None


def diagnostics(text, diag_file, roots):
    if diag_file is not None and not Path(diag_file).exists():
        return []
    return po.located(text, diag_file, roots)


def verdict(status, timed_out, text, stderr, diag_file, roots, products=None):
    """(abnormal, diagnostics, refusal) of a build's end: abnormal where it timed out, crashed (dotty.crashed: a
    signal, a panic, an internal error, a status this compiler does not document, 127 a compiler that could not
    start among them), refused its command line, wrote no diagnostics file, gave an error with exit 0 or a failure
    with no located error; else built (exit 0) or refused (a located error). A REFUSAL WITH NO RECORD holds only
    where all four are observed, and is abnormal otherwise: the status is 1 or 3; the diagnostics file was written by
    this build (its directory emptied by the build's own step) and holds no error; stderr's first line is not empty
    (it is the refusal's text); the products directory holds no manifest. `text`: both streams joined without colour;
    `stderr`: the stream as recorded; `products`: this compiler's products directory."""
    abnormal = "timed out" if timed_out else crashed(status, text)
    said = [line for line in stderr.splitlines() if line.strip()]
    if not abnormal and diag_file is not None and status == 2:
        abnormal = f"exit 2, the command line refused: {(said or [''])[0][:300]}"
    if not abnormal and diag_file is not None and not Path(diag_file).exists():
        abnormal = f"exit {status} with no diagnostics file written"
    diags = [] if abnormal else diagnostics(text, diag_file, roots)
    errors = [d for d in diags if d["severity"] == "error"]
    refusal = None
    if not abnormal and status == 0 and errors:
        abnormal = "an error with exit 0"
    if not abnormal and status != 0 and not errors:
        first = (stderr.splitlines() or [""])[0]
        if diag_file is None or status not in (1, 3):
            abnormal = f"exit {status} with no located error"
        elif not first.strip():
            abnormal = f"exit {status} with no located error and no refusal on stderr's first line"
        elif products is not None and (Path(products) / "teq-products.json").exists():
            abnormal = f"exit {status} with no located error and a products manifest written"
        else:
            refusal = first[:300]
    return abnormal, diags, refusal


def products_fault(out):
    """Why a build that ended 0 is abnormal by what its products directory holds: no manifest, or another target."""
    man = Path(out) / "teq-products.json"
    target = json.loads(man.read_text()).get("target") if man.exists() else None
    if target is None:
        return "exit 0 with no products manifest in its products directory"
    if target != "jvm":
        return f"the products manifest names the target {target}, not jvm"
    return None


def build_stage(args, limit, roots, diag_file, cwd, products=None):
    stage, text, _ = po.run_stage("build", [str(a) for a in args], limit, roots, cwd=cwd)
    abnormal, diags, refusal = verdict(stage["exit"], stage["timed_out"], text, stage["stderr"], diag_file, roots, products)
    out = {"exit": stage["exit"], "timed_out": stage["timed_out"], "abnormal": abnormal, "diagnostics": diags,
           "stderr": stage["stderr"][-2000:] if abnormal or refusal else ""}
    if refusal:
        out["refusal"] = refusal
    return out


def teq_build(compiler, d, sources, out, diag, classpath):
    """This compiler's build, and what its options leave to be read checked (the module's doc)."""
    cache = d / "jar-cache"
    args = ["env", f"TEQ_CACHE_DIR={cache}", compiler, "compiler", "build", "--no-cache", "--target", "jvm", *sources,
            "--products", out, "--diagnostics", diag]
    if classpath:
        args += ["--classpath", ":".join(map(str, classpath))]
    build = build_stage(args, LIMIT["teq"], {"$CELL": d}, diag, d, out)
    if build["abnormal"]:
        return build
    if cache.exists() and any(p.is_file() for p in cache.rglob("*")):
        build["abnormal"] = "the build wrote the jar cache"
    elif build["exit"] == 0:
        build["abnormal"] = products_fault(out)
    return build


def run_main(classes_dir, main, extra=()):
    code, out, err = sc.bounded(jvm.java("-cp", ":".join([str(classes_dir), *map(str, extra), sc.SL]), main), LIMIT["run"])
    return {"exit": code, "timed_out": code is None, "stdout": out}


def side(work, cid, files, main, compiler, classpath=()):
    """`compiler`: "scalac" or the path of this compiler's binary."""
    d = sc.emptied(Path(work) / cid)
    src = write_sources(d / "src", files)
    out = d / ("sc" if compiler == "scalac" else "tq")
    out.mkdir(parents=True)
    roots = {"$CELL": d}
    scala = [s for s in src if s.suffix == ".scala"]
    if compiler == "scalac":
        build = build_stage(sc.scalac_command(src, out, classpath), LIMIT["scalac"], roots, None, d)
    else:
        build = teq_build(compiler, d, scala, out, d / "tq.diagnostics.jsonl", classpath)
    obs = {"build": build}
    if build["exit"] == 0 and not build["abnormal"]:
        read = linked_build(obs, out, classpath)
        if read is None:
            return obs
        obs["classes"] = read
        if main:
            obs["run"] = run_main(out, main, classpath)
    return obs


JAVAC_ERROR = re.compile(r"^(?P<file>[^\s:]+\.java):(?P<line>\d+): error: (?P<msg>.*)$", re.M)


def javac(d, sources, out, classpath, roots):
    out.mkdir(parents=True, exist_ok=True)
    code, stdout, err = sc.bounded(jvm.javac("-d", out, "-cp", ":".join(map(str, classpath)), *sources), LIMIT["javac"], cwd=d)
    text = stdout + err
    diags = [{"severity": "error", "file": Path(m["file"]).name, "line": int(m["line"]), "column": None,
              "message": [m["msg"]]} for m in JAVAC_ERROR.finditer(text)]
    abnormal = "timed out" if code is None else (None if (code == 0) != bool(diags) else f"javac exit {code} with {len(diags)} errors")
    return {"exit": code, "timed_out": code is None, "abnormal": abnormal, "diagnostics": diags, "stderr": ""}


def build_scala(d, sources, out, compiler, classpath):
    roots = {"$CELL": d}
    out.mkdir(parents=True, exist_ok=True)
    if compiler == "scalac":
        return build_stage(sc.scalac_command(sources, out, classpath), LIMIT["scalac"], roots, None, d)
    return teq_build(compiler, d, sources, out, Path(str(out) + ".diagnostics.jsonl"), classpath)


def separate(work, cid, files, spec, compiler):
    """A cell of separate compilation (population.SEPARATE): Java definitions by javac, a library and a client each
    by the compiler the spec names (`scalac`, or `side`: the side observed), a Java client by javac; the classes of
    the step the spec names and the run of its main over every step's classes."""
    d = sc.emptied(Path(work) / cid)
    write_sources(d / "src", files)
    src = lambda names: [d / "src" / n for n in names]  # noqa: E731
    who = lambda by: compiler if by == "side" else "scalac"  # noqa: E731
    cp, dirs = [], {}
    if spec.get("java"):
        b = javac(d, src(spec["java"]), d / "java", [], {})
        if b["exit"] != 0 or b["abnormal"]:
            return {"build": {**b, "abnormal": f"the Java definitions: {b['abnormal'] or 'refused'}"}}
        cp.append(d / "java")
    for step in ("lib", "client"):
        if spec.get(step):
            out = d / f"{step}-{'sc' if who(spec[step + '_by']) == 'scalac' else 'tq'}"
            b = build_scala(d, src(spec[step]), out, who(spec[step + "_by"]), cp)
            if b["exit"] != 0 or b["abnormal"]:
                return {"build": b}
            dirs[step] = out
            cp.insert(0, out)
    if spec.get("java_client"):
        out = d / "javaclient"
        b = javac(d, src(spec["java_client"]), out, [*cp, sc.SL], {})
        if b["exit"] != 0 or b["abnormal"]:
            return {"build": b}
        dirs["java_client"] = out
        cp.insert(0, out)
    obs = {"build": b}
    read = linked_build(obs, dirs[spec["classes"]], [c for c in cp if c != dirs[spec["classes"]]])
    if read is None:
        return obs
    obs["classes"] = read
    code, stdout, _ = sc.bounded(jvm.java("-cp", ":".join([*map(str, cp), sc.SL]), spec["main"]), LIMIT["run"])
    obs["run"] = {"exit": code, "timed_out": code is None, "stdout": stdout}
    return obs
