"""The match reducer suite's shared parts: its cases and their headers. The readers (the compilers' runs, the TASTy
readings, the normalisation of a type, teq's diagnostics) are the constraint suite's, one copy, imported from
tests/constraint/suite.py and tests/constraint/run.py; scalac runs through tests/constraint/Recorder.scala."""
import csv
import importlib.util
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = HERE / "cases"
EXPECTED = HERE / "expected"
# scalac's RecursionOverflow heading of the recurring operations (TypeErrors.scala 88-127 at the tag): the window after
# it is where the JVM's stack gave out, which scalac's own two runs of a case do not reproduce.
RECURRING = "A recurring operation is (inner to outer):"
HELD = HERE / "held.tsv"


def held():
    """held.tsv: {(case, client): why}, the clients held to scalac's front end reading this compiler's product."""
    out = {}
    for line in HELD.read_text().splitlines() if HELD.exists() else []:
        if not line.strip() or line.startswith("#") or line.startswith("client\t"):
            continue
        key, why = line.split("\t", 1)
        case, client = key.split("/", 1)
        out[(case, client)] = why
    return out
CONSTRAINT = ROOT / "tests" / "constraint"
sys.path.insert(0, str(CONSTRAINT))
import suite as cs  # noqa: E402  the constraint suite's readers

_spec = importlib.util.spec_from_file_location("constraint_run", CONSTRAINT / "run.py")
cr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cr)

TARGETS_HEADER = re.compile(r"^//\s*targets:\s*(.*)$")
WERROR = ("-Werror", "-Xfatal-warnings")


def flags_of(options, name):
    """teq's flags for scalac's options: the harness's (`-source`, `-language`, `-Wconf`) and `-Werror` as `--werror`."""
    flags, conflict = cs.teq_flags(options)
    if conflict:
        raise ValueError(f"{name}: {conflict}")
    if any(o in WERROR for o in options):
        flags.append("--werror")
    return flags


class Client:
    """A client program compiled against the case's product with its own headers alone: a client without a header is
    compiled at the default source, whatever its case's (the caller's source decides, Feature.scala 183-189)."""

    def __init__(self, path, case):
        self.path = path
        self.name = path.stem
        self.options = cs.scalac_options([str(path)])
        self.teq_flags = flags_of(self.options, f"{case.name}/{self.name}")


class Case:
    def __init__(self, path, row):
        self.path = path
        self.name = path.name
        self.row = row
        self.sources = sorted(p for p in path.glob("*.scala")) + sorted(p for p in path.glob("*.java"))
        if not self.sources:
            raise ValueError(f"{self.name}: no sources")
        self.javac = sorted((path / "javac").glob("*.java"))
        self.options = cs.scalac_options([str(p) for p in self.sources])
        self.teq_flags = flags_of(self.options, self.name)
        self.clients = [Client(p, self) for p in sorted((path / "clients").glob("*.scala"))]
        self.targets = []
        for p in self.sources:
            for line in p.read_text().splitlines()[:5]:
                m = TARGETS_HEADER.match(line)
                if m:
                    self.targets += m.group(1).split()
        for t in self.targets:
            if t not in ("interp", "jvm", "js"):
                raise ValueError(f"{self.name}: unknown target {t}")


def table(path):
    with open(path) as fh:
        return [r for r in csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t")]


def cases(only=None):
    """Every case of cases/, each a row of cases.tsv (the two must agree); `only` selects by name, and a selection that
    names an unknown case or selects nothing is refused."""
    rows = {r["case"]: r for r in table(HERE / "cases.tsv")}
    dirs = {p.name: p for p in CASES.iterdir() if p.is_dir()}
    if set(rows) != set(dirs):
        raise ValueError("cases.tsv and cases/ disagree: " + ", ".join(sorted(set(rows) ^ set(dirs))))
    out = [Case(dirs[n], rows[n]) for n in sorted(dirs)]
    if only is not None:
        unknown = sorted(set(only) - set(dirs))
        if unknown:
            raise ValueError("--only names no such case: " + ", ".join(unknown))
        out = [c for c in out if c.name in only]
    if not out:
        raise ValueError("no case selected")
    return out


def javac(case, dest):
    return cs.javac(case, dest)


TRACE_HEAD = "Note: a match type could not be fully reduced:"


def trace_of(lines):
    """The match type trace a diagnostic's message carries (its lines from scalac's note on, both compilers print it
    so), or None."""
    for i, l in enumerate(lines):
        if l.strip() == TRACE_HEAD:
            return list(lines[i:])
    return None
