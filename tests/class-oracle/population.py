"""The cells of the class-file oracle: [(cell, {file: text}, main class or None, origin)].

- `programs/`: the 59 programs that probe the JVM chain's mechanisms, each under a name that says what it holds
  (`programs.tsv` numbers each as its probe);
- the lifted and lazy fixtures of tests/support/abi (the discarded closure's body among them), read in place;
- separate compilation (`SEPARATE`): a library by scalac with its client built here, and the reverse; a Java
  client of a Scala class; a Scala client of Java definitions (sources under `separate/`);
- the whole form (`whole=True`): each one-file program of tests/cases that tests/lifted-members/capture.py's filter
  takes, `wf_<stem>`, not run (its classes alone are compared)."""
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "tests" / "lifted-members"))
import capture  # noqa: E402

FIXTURES = REPO / "tests" / "support" / "abi"


def main_of(text):
    if not re.search(r"^\s*def main\(", text, re.M) or not re.search(r"^object Main\b", text, re.M):
        return None
    pkg = re.search(r"^package (\S+)", text, re.M)
    return f"{pkg.group(1)}.Main" if pkg else "Main"


def read_programs():
    out = []
    for line in (HERE / "programs.tsv").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        name, _ = line.split("\t")
        text = (HERE / "programs" / f"{name}.scala").read_text()
        out.append((name, {f"{name}.scala": text}, main_of(text), "read"))
    return out


def fixtures():
    out = []
    for p in sorted(FIXTURES.glob("lifted_*.scala")) + sorted(FIXTURES.glob("lazy_*.scala")):
        text = p.read_text()
        out.append((f"abi_{p.stem}", {p.name: text}, main_of(text), "fixture"))
    return out


def whole_form():
    out = []
    for p in capture.whole_form(REPO / "tests" / "cases"):
        out.append((f"wf_{p.stem}", {p.name: p.read_text()}, None, "whole"))
    return out


SEPARATE = {
    # The read's library (a trait with a val, a private var and a lazy val; a `@publicInBinary` private constructor
    # with an inline factory) built by scalac, its client built by the side observed.
    "separate_library_by_scalac_client_here": {
        "lib": ["lib/Lib.scala"], "lib_by": "scalac", "client": ["client/Main.scala"], "client_by": "side",
        "main": "p41.Main", "classes": "client"},
    # The same library built by the side observed (the cross-file `@publicInBinary` member with its inline client),
    # its client built by scalac over it.
    "separate_library_here_client_by_scalac": {
        "lib": ["lib/Lib.scala"], "lib_by": "side", "client": ["client/Main.scala"], "client_by": "scalac",
        "main": "p41.Main", "classes": "lib"},
    # A Java client of a Scala class: its members (a static forwarder, a val, a closure, a trait's default method)
    # and its repeated Java annotation, compiled by javac against the side's classes.
    "java_client_of_scala_class": {
        "java": ["java/R.java", "java/Rs.java"], "lib": ["scala-for-java/Api.scala"], "lib_by": "side",
        "java_client": ["java-client-of-scala/JavaMain.java"], "main": "JavaMain", "classes": "lib"},
    # The read's Scala client of Java definitions (an enum, a repeatable annotation): the container annotation.
    "scala_client_of_java_definitions": {
        "java": ["java/E.java", "java/R.java", "java/Rs.java"], "client": ["java-client/Main.scala"],
        "client_by": "side", "main": "p42.Main", "classes": "client"},
}


def scalac_leg(spec):
    """Whether a cell of separate compilation builds a step with scalac on every run (its library or its client):
    such a cell runs in the whole form, not in the gate's line, which starts no scalac."""
    return any(spec.get(step) and spec.get(step + "_by") == "scalac" for step in ("lib", "client"))


def separate(scalac_legs=True):
    out = []
    for cid, spec in SEPARATE.items():
        if scalac_leg(spec) and not scalac_legs:
            continue
        names = [n for k in ("lib", "client", "java", "java_client") for n in spec.get(k, ())]
        out.append((cid, {n: (HERE / "separate" / n).read_text() for n in names}, spec["main"], "separate"))
    return out


def cells(whole=False, scalac_legs=None):
    """The cells of a run: the gate's line (`whole=False`) leaves out the cells with a scalac leg."""
    out = read_programs() + fixtures() + separate(whole if scalac_legs is None else scalac_legs)
    if whole:
        out += whole_form()
    names = [c[0] for c in out]
    if len(names) != len(set(names)):
        raise ValueError("two cells of one name")
    return out


def read_numbers():
    """{cell: its probe's number and name} of the 59 programs."""
    return dict(line.split("\t") for line in (HERE / "programs.tsv").read_text().splitlines()
                if line and not line.startswith("#"))
