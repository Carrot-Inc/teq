"""capture.py <out dir> [--jobs N] [--cases tests/cases]: scalac 3.8.4's class files and pickles of the whole form's
programs (each one-file program of tests/cases with no `//> using` directive, no package clause and no `// teq:`
flags), one directory a program: `<out>/<stem>/classes` and `<out>/<stem>/status.json` (exit, timed out, stderr).
The record is made from this capture by `run.py --oracle`.

Each program's `status.json` holds its BINDING: the digest of the source bytes scalac compiled, scalac's identity
(its version and the digest of each jar it ran from) and its options. A program whose binding holds is kept; one
whose binding does not hold is captured again into a directory emptied first. A scalac run that did not end by
itself (its bound, or a signal: the capture itself interrupted) writes no status, so the next capture runs it again.
A reader of the capture checks the binding against the program as it stands (`binding_faults`) before it takes the
program's classes.

THE CAPTURE's POPULATION (`population.json`): the stems a capture was run over, in order, and their count, written
when the run ends (and removed when it starts, so that a run that does not end names none). The class oracle's whole
form judges the programs of the population alone and says what it leaves out; a record of the whole form is made
only from a capture whose population is the tree's whole form (tests/class-oracle/README.md, "The whole form")."""
import argparse
import hashlib
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import scalac_side  # noqa: E402


def whole_form(cases):
    out = []
    for p in sorted(Path(cases).glob("*.scala")):
        t = p.read_text(errors="replace")
        if re.search(r"^//> using", t, re.M) or re.search(r"^\s*package\s", t, re.M) or re.search(r"^// teq:", t, re.M):
            continue
        out.append(p)
    return out


IDENTITY = {}


def compiler_identity():
    """scalac's version and the digest of every jar of its class path."""
    if not IDENTITY:
        IDENTITY.update(scalac=scalac_side.SCALAC,
                        jars={Path(j).name: hashlib.sha256(Path(j).read_bytes()).hexdigest() for j in scalac_side.SC})
    return IDENTITY


def binding(source_bytes):
    return {"source": hashlib.sha256(source_bytes).hexdigest(), "compiler": compiler_identity(),
            "options": list(scalac_side.OPTIONS)}


def binding_faults(status, source_bytes):
    """The parts of a capture's binding that do not hold for these source bytes now: `source`, `compiler`,
    `options`, or `no binding`."""
    was = status.get("binding")
    if not isinstance(was, dict):
        return ["no binding"]
    now = binding(source_bytes)
    return [part for part in ("source", "compiler", "options") if was.get(part) != now[part]]


def read_status(path):
    """A program's status.json, or {} where it is absent or does not read (a capture ended while writing it)."""
    try:
        status = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}
    return status if isinstance(status, dict) else {}


POPULATION = "population.json"


def write_population(out, files):
    stems = [p.stem for p in files]
    staged = Path(out) / (POPULATION + ".staged")
    staged.write_text(json.dumps({"programs": stems, "count": len(stems)}, sort_keys=True))
    staged.replace(Path(out) / POPULATION)


def read_population(cap):
    """The stems a capture names as its population, or None where it names none (no `population.json`: a capture
    made before the file was written, or one that did not end). ValueError where the file is not a population."""
    p = Path(cap) / POPULATION
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text())
    except ValueError:
        data = None
    stems = data.get("programs") if isinstance(data, dict) else None
    if not isinstance(stems, list) or not all(isinstance(s, str) for s in stems) or data.get("count") != len(stems) \
            or len(set(stems)) != len(stems):
        raise ValueError(f"the capture's {POPULATION} is malformed")
    return stems


def capture_one(out, p):
    d = out / p.stem
    status = d / "status.json"
    source = p.read_bytes()
    if not binding_faults(read_status(status), source):
        return "kept"
    scalac_side.emptied(d)
    code, _, err = scalac_side.scalac([p], d / "classes")
    if code is None or code < 0:
        return "not ended"
    staged = d / "status.json.staged"
    staged.write_text(json.dumps({"binding": binding(source), "exit": code, "timed_out": code is None,
                                  "stderr": err[-4000:]}, sort_keys=True))
    staged.replace(status)
    return "ok" if code == 0 else "failed"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--cases", default="tests/cases")
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    files = whole_form(a.cases)
    (out / POPULATION).unlink(missing_ok=True)
    with ThreadPoolExecutor(a.jobs) as ex:
        results = list(ex.map(lambda p: capture_one(out, p), files))
    write_population(out, files)
    print(f"capture: {len(files)} programs, " + ", ".join(f"{k} {results.count(k)}" for k in ("ok", "failed", "kept", "not ended")))


if __name__ == "__main__":
    main()
