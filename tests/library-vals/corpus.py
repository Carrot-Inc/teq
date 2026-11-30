"""The cell inventory and the platform-specific inputs to each observation."""
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
OUT = ROOT / "out/library-vals"
EXPECTED = HERE / "expected.tsv"
LEGS = ("js-lean", "js-library", "interp", "jvm")
SCALA = "3.8.4"
SCALA_JS = "1.22.0"


# The JDK release the records hold: every compilation reads this release's API from the JDK's ct.sym (teq --release),
# so that a refusal listing the JDK's own definitions is one list on every JDK. A JDK's ct.sym holds the releases
# before its own (21's holds 8 to 20, 24's 8 to 23), so release 17 is in every JDK from 18 on: the hosted workflow's
# 21 and the pool's 24 alike.
JDK_RELEASE = 17
# A frame the engine or the JDK owns, not the program: node's own modules (`node:internal/...`, their line numbers
# move with node's version) and a JDK module's classes (`java.base/...`).
ENGINE_FRAME = re.compile(r"^[ \t]+at (?:[^\n]*\()?node:[^\n]*$|^[ \t]+at [\w.]+(?:@[\w.]+)?/[^\n]*$", re.M)


def node_stderr(stderr):
    # An uncaught overflow is its first line alone: its source location and frames vary. Any other uncaught error keeps
    # what the program decides (the error's class and message, its own frames) and drops what the engine's version
    # does: node's own frames and the closing `Node.js v..` line.
    trace = re.fullmatch(r"(?:[^\n]+\.js:\d+\n[^\n]*\n[ \t]*\^+\n\n)?"
                         r"(RangeError: Maximum call stack size exceeded)\n"
                         r"(?:    at [^\n]+\n)+(?:\nNode\.js v[\d.]+\n)?", stderr)
    if trace:
        return trace[1]
    return engine_free(re.sub(r"\n?Node\.js v[\d.]+\n?$", "\n", stderr))


def engine_free(stderr):
    """A trace without the frames an engine or the JDK owns (ENGINE_FRAME)."""
    return ENGINE_FRAME.sub("", stderr).replace("\n\n\n", "\n\n")


def digest(data):
    return sha256(data).hexdigest()


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def package(source):
    found = re.search(r"^package ([\w.]+)$", source.read_text(), re.M)
    if not found:
        raise ValueError(f"missing package in {source.name}")
    return found[1]


@dataclass(frozen=True)
class Case:
    name: str
    lib: Path | None
    client: Path
    origin: str
    platforms: str
    effects: tuple
    counter: str

    def source(self, js):
        variant = self.client.with_suffix(".js.scala")
        return variant if js and variant.exists() else self.client

    def main(self):
        return package(self.client) + ".Main"

    def identity(self, leg):
        js = leg.startswith("js")
        library = digest(self.lib.read_bytes()) if self.lib else "scala-library-" + SCALA
        return dict(program=digest(self.source(js).read_bytes()), library=library,
                    provenance=self.origin, target=leg, compiler="scalac " + SCALA,
                    producer="scalac " + SCALA, consumer="scalac " + SCALA,
                    linker="Scala.js " + SCALA_JS + " fastLinkJS" if js else "JVM",
                    target_library=("scalajs-scalalib_2.13 " if js else "scala-library ") + SCALA)

    def transcript(self, stdout):
        lines = stdout.splitlines()
        effects = {e: lines.count(e) for e in self.effects}
        if self.counter != "-":
            counts = [s.removeprefix(self.counter + "=") for s in lines if s.startswith(self.counter + "=")]
            effects[self.counter] = int(counts[0]) if len(counts) == 1 and counts[0].isdecimal() else None
        return dict(values=lines, effects=effects)


def inventory(path=HERE / "cases.tsv"):
    cases = {}
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        name, lib, client, origin, scope, effect, counter = line.split("\t")
        if (name in cases or not re.fullmatch(r"[a-z0-9-]+", name) or
                origin not in ("library", "product", "source") or scope not in ("both", "js")):
            raise ValueError(f"invalid case {name}")
        c = Case(name, HERE / lib if lib != "-" else None, HERE / client, origin, scope,
                 tuple(effect.split(",")) if effect != "-" else (), counter)
        if not c.client.is_file() or (c.lib and not c.lib.is_file()):
            raise ValueError(f"missing source for {name}")
        cases[name] = c
    if not cases:
        raise ValueError("empty cell set")
    return cases


def applicable(c, leg):
    return c.platforms == "both" or leg.startswith("js")


def cells(cases):
    return {(c.name, leg): c for c in cases.values() for leg in LEGS}


def js_flags():
    return ["--js", "--js-version", SCALA_JS]
