"""The gate over complete and deliberately damaged measurement files."""
from argparse import Namespace
from collections import Counter
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
import shlex
import struct
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory

from named_plants import KINDS as NAMED_KINDS, plants as named_plants
from observation_plants import (KINDS as OBSERVATION_KINDS, WHOLE_ONLY as OBSERVATION_WHOLE_ONLY,
                                plants as observation_plants)
import binding_plants
import core_plant
import jvm_plants
import session_plants
import plant_counts
import witness_plants

# One byte of each kind of input, changed in a copy of the tree with the record kept (tests/support/binding_plants.py).
BINDING = {
    "stale record: generated form": ("tests/erasure/generate.py", b'"F[Int]", "[F[X] <: X]"', b'"F[Int]", "[F[Y] <: X]"'),
    "stale record: hand-written row": ("tests/erasure/rows/cal-14.scala", b"V(val i: Int)", b"V(val j: Int)"),
    "stale record: fixture": ("tests/erasure/fixtures/Values.scala", b"val b = Make.byte", b"val b = Make.bytf"),
    "stale record: observing module": ("tests/erasure/row_cases.py", b'"--all-mains"', b'"--all-mainz"'),
    "stale record: reader source": ("tests/tasty/fromtasty/Gate.scala", b"no result in 120 s", b"no result in 121 s"),
    "stale record: reader script": ("tests/support/gate-reader.sh", b"-S 3.8.4 --jvm", b"-S 3.8.5 --jvm"),
    "stale record: shared recording module": ("tests/support/recorded_stderr.py", b"# A frame of a module of the JDK",
                                              b"# A frame of a module of the JDJ"),
    "stale record: the table's declaration": ("tests/erasure/record-inputs.json", b' "trace"', b'\t"trace"'),
    binding_plants.LIBRARY_KIND: (None, None, None),
}
BINDING_LINE = "stale record: hand-written row"
BINDING_FORMS = {"line": ["--tenth"], "whole": ["--whole"]}


# The generator's own check (generate.own_package) and the whole form's batch check (run.depends_on_batch).
GENERATOR = "generated program outside its package"
BATCH = ("batch check: a neighbour declaring in a cell's package", "batch check control")


REQUIRED = (
    *OBSERVATION_KINDS,
    *NAMED_KINDS,
    *BINDING, binding_plants.CONTROL, binding_plants.COPY, *binding_plants.DECLARATION_KINDS, *witness_plants.KINDS,
    *core_plant.KINDS, *jvm_plants.KINDS, *session_plants.KINDS, *(GENERATOR, *BATCH),
    "option drops", "empty plant kind", "unlocated error on success", "listed multiline stdout", "changed stdout tail", "source probe method order",
    "unlisted no oracle", "duplicate method teq", "duplicate method scalac", "listed duplicate method", "source probe ACC_SYNTHETIC",
    "empty generated set", "empty selected set", "matching control", "descriptor", "ACC_BRIDGE", "message",
    "column", "unlisted classification", "matching run errors", "absent method", "missing row", "malformed row",
    "duplicate row", "unknown cell", "oracle timeout", "oracle process failure", "unlisted timeout",
    "listed timeout", "listed timeout answered", "changed listed oracle", "matrix JVM", "row JVM",
    "row check", "row JS", "split JS client", "scalac",
    *(f"{cell} {ending}" for cell in ("s48-29", "s48-29-collision", "cal-14-more")
      for ending in ("panic", "signal", "timeout", "missing binary")),
    *(f"{side} {ending}" for side in ("teq", "scalac")
      for ending in ("refusal without diagnostic", "diagnostic with exit zero")),
)


# The plants of scalac's reader of pickles compile that reader: they run in the whole form, and the gate's line
# compiles no reader. The observation plants of its WHOLE_ONLY run there too: the waiting plants but one, the
# plants of the recorded stream's forms, the binding plants but the line's one, the plants of a stage's session.
WHOLE_ONLY = (*(kind for kind in OBSERVATION_KINDS if kind.startswith("pickle ")), *OBSERVATION_WHOLE_ONLY,
              *(kind for kind in BINDING if kind != BINDING_LINE), binding_plants.COPY,
              *binding_plants.DECLARATION_KINDS,
              *(kind for kind in witness_plants.KINDS if kind not in witness_plants.LINE), GENERATOR, *BATCH,
              *session_plants.KINDS)


def line_kinds(sample):
    return sorted(kind for kind in REQUIRED if not (sample and kind in WHOLE_ONLY))


def checked_selftest(run, version, sample=False):
    output = plant_counts.captured()
    try:
        with redirect_stdout(output):
            selftest(run, version, sample)
    finally:
        plant_counts.shown(output)
    from plant_counts import check_summary
    check_summary("erasure", output.getvalue(), line_kinds(sample))


def product_plants(root):
    from generate import cases
    from observe import ClassFile, checked, lambda_methods, observation, scalac
    from row_cases import cases as probes, members

    class Located(ClassFile):
        def __init__(self, raw):
            self.locations = []
            super().__init__(raw)

        def member(self, reader):
            start = reader.at
            member = super().member(reader)
            self.locations.append((member[1:3], start, reader.at))
            return member

    lam = next(c for c in cases() if c[0] == "e000a0p4")
    probe = next(c for c in probes() if c[0] == "cal-14-more")
    dest = root / "products"
    dest.mkdir()
    sources = []
    for key, _, source in (lam, probe):
        path = root / (key + ".scala")
        path.write_text(source)
        sources.append(path)
    checked([*scalac(root / "workspace", dest), *sources], scala=True)

    ref = observation(dest, lam[0], "lambda")
    path = dest / (ref["owner"] + ".class")
    raw = bytearray(path.read_bytes())
    cls = Located(raw)
    implementation, = lambda_methods(cls)["implementation"]
    (start, end), = [(a, b) for key, a, b in cls.locations if key == implementation[1:3]]
    assert not cls.fields
    struct.pack_into(">H", raw, cls.locations[0][1] - 2, len(cls.methods) + 1)
    at = cls.locations[-1][2]
    raw[at:at] = raw[start:end]
    path.write_bytes(raw)
    duplicate = f"duplicate method {ref['owner']}.{implementation[1]}{implementation[2]}"
    script = ('for opt do case "$prev" in --products|-d) dest=$opt;; esac; prev=$opt; done\n'
              + f'cp -R {shlex.quote(str(dest))}/. "$dest"')
    for oracle in (False, True):
        side = "scalac" if oracle else "teq"
        reason = duplicate if oracle else "unexpected ['duplicate_member']"
        yield ("duplicate method " + side, script, reason), dict(cell=lam, reference=ref, oracle_side=oracle)

    listed = {"duplicate_member": dict(kind="method", owner=ref["owner"], name=implementation[1],
                                       descriptor=implementation[2])}
    yield ("listed duplicate method", script, "GREEN"), dict(cell=lam, reference=ref, listed=listed, status=0)

    marker = probe[1][1]
    ref = members(dest, marker)
    path = dest / (ref["owner"].replace(".", "/") + ".class")
    raw = bytearray(path.read_bytes())
    cls = Located(raw)
    (_, start, middle), (_, adjacent, end) = cls.locations[-2:]
    assert len(cls.methods) >= 2 and middle == adjacent
    path.write_bytes(raw[:start] + raw[middle:end] + raw[start:middle] + raw[end:])
    yield ("source probe method order", script, "GREEN"), dict(cell=probe, reference=ref, status=0)
    offset, = [a for (name, _), a, _ in cls.locations if name == ref["member"]]
    flags, = struct.unpack_from(">H", raw, offset)
    struct.pack_into(">H", raw, offset, flags ^ 0x1000)
    path.write_bytes(raw)
    yield ("source probe ACC_SYNTHETIC", script, "members[0].flags"), dict(cell=probe, reference=ref)


def generator_plants():
    """A program given as another cell's, which opens a package not its own: the generator's check names it."""
    from generate import cases, own_package
    key, _, source = next(cases())
    other = key[:-1] + str((int(key[-1]) + 1) % 10)
    try:
        own_package(other, source, set())
    except ValueError as error:
        print(f"plant {GENERATOR}: {error}")
        yield GENERATOR
        return
    raise ValueError(f"{GENERATOR}: accepted {other}'s program opening package {key}")


def batch_plants(root):
    """A neighbour declaring `String` in a cell's package, built beside the batch of that cell and the next: the
    whole form's batch check names the cell by its line; without the neighbour it names none."""
    from generate import cases
    from observe import fixtures, measure
    from run import batch_issue, depends_on_batch
    binary, library = os.environ.get("TEQ", "teq"), os.environ["SL"]
    batched = [case for case in cases() if not fixtures(case[1])]
    target = next(case for case in batched if "String" in case[2])
    group = [target, batched[batched.index(target) + 1]]
    neighbour = root / "Neighbour.scala"
    root.mkdir(parents=True)
    neighbour.write_text(f"package {target[0]}\nclass String\n")

    def observe(directory, batch, neighbours=()):
        return measure(directory, batch, False, binary, library, library, {}, neighbours)

    for kind, place, neighbours, expected in ((BATCH[0], "planted", [neighbour], [batch_issue(target[0])]),
                                              (BATCH[1], "control", [], [])):
        rows = observe(root / place / "batch", group, neighbours)
        found = [batch_issue(key) for key in depends_on_batch(root / place, group, rows, observe)]
        if found != expected:
            raise ValueError(f"{kind}: expected {expected}, found {found}")
        print(f"plant {kind}: " + ("; ".join("FAIL " + line for line in found) or "no cell depends on its batch"))
        yield kind


def selftest(run, version, sample=False):
    from matrix_records import write_table
    from observe import LIMITS
    from generate import cases
    from row_cases import cases as row_cases
    from run import known_line

    key, refused = "e000a0p5", "e045a0p0"
    group = [(key, ("parameter", "bound", 0, "override"), ""),
             (refused, ("value class", "nested", 0, "parameter"), "")]
    method = dict(name="focus", descriptor="(I)I", flags=1)
    bridge = dict(name="focus", descriptor="(Ljava/lang/Object;)Ljava/lang/Object;", flags=0x41)
    d = dict(file=refused + ".scala", severity="error", line=2, column=18, message=["invalid underlying class"])
    rows = {key: dict(owner=key + "/Probe", build="built", implementation=[method], bridge=[bridge]),
            refused: {"build": d}}
    oracle = rows | {refused: {"build": d | {"id": "E076"}}}

    from plant_counts import empty_kind_plant, summary
    completed = Counter()
    ran = 0

    def verdict(args, cells, suite, work, status, reason, kind):
        nonlocal ran
        ran += 1
        trace = StringIO()
        with redirect_stdout(trace):
            got = run(args, cells, suite, work)
        if got != status or reason not in trace.getvalue():
            raise ValueError(f"self-test: expected exit {status} and {reason!r}, got {got}: {trace.getvalue()}")

        completed[kind] += 1

    def case(root, plant, reason):
        write_table(root / "scalac.jsonl", version, oracle)
        args = Namespace(check=root / "measured", oracle=False, tenth=False, write_known=None, write_oracle=None)
        actual = deepcopy(rows)
        if plant == "matching run errors":
            actual[refused] = {"no_oracle": "scalac crashed in erasure"}
            write_table(root / "scalac.jsonl", version, oracle | {refused: actual[refused]})
        elif plant == "unlisted no oracle":
            write_table(root / "scalac.jsonl", version, oracle | {key: {"no_oracle": "scalac crashed in erasure"}})
        elif plant == "descriptor":
            actual[key]["implementation"][0]["descriptor"] = "(J)I"
        elif plant == "missing row":
            del actual[key]
        elif plant == "malformed row":
            del actual[key]["owner"]
        elif plant == "unknown cell":
            actual["unknown"] = actual[key]
        elif plant == "absent method":
            actual[key]["implementation"] = []
            write_table(root / "scalac.jsonl", version, oracle | {key: actual[key]})
        elif plant == "ACC_BRIDGE":
            actual[key]["bridge"][0]["flags"] ^= 0x40
        elif plant == "message":
            actual[refused]["build"]["message"] = ["another message"]
        elif plant == "column":
            actual[refused]["build"]["column"] += 1
        write_table(args.check, version | {"side": "teq", "sample": "whole"}, actual)
        if plant == "duplicate row":
            with args.check.open("a") as f:
                f.write(args.check.read_text().splitlines(keepends=True)[1])
        known = root / "known.tsv"
        known.write_text("")
        if plant == "unlisted classification":
            actual[key]["implementation"][0]["flags"] = 0
            write_table(args.check, version | {"side": "teq", "sample": "whole"}, actual)
            fields = known_line(key, oracle[key], actual[key], {}).split("\t")
            fields[1] = "unlisted"
            known.write_text("\t".join(fields) + "\n")
        if plant == "changed listed oracle":
            observed = deepcopy(rows[key])
            observed["implementation"][0]["descriptor"] = "(J)I"
            known.write_text(known_line(key, oracle[key], observed, {}) + "\n")
            write_table(args.check, version | {"side": "teq", "sample": "whole"}, actual | {key: observed})
            changed = deepcopy(oracle)
            changed[key]["implementation"][0]["descriptor"] = "(D)I"
            write_table(root / "scalac.jsonl", version, changed)
        verdict(args, group, root, root, int(bool(plant)), reason, plant or "matching control")
        print(f"plant {plant}: refused" if plant else "matching descriptor and refusal control passed")

    def process(root, name, script, reason, *, oracle_side=False, cell=None, reference=None, listed=None,
                status=1, build_limit=None):
        path = root / name
        path.mkdir()
        cell = cell or ("planted", ("row", "check", 0, "row"), "class Probe\n")
        key = cell[0]
        reference = reference or {"build": "built"}
        write_table(path / "scalac.jsonl", version, {key: reference})
        known = known_line(key, reference, listed, {}) + "\n" if listed is not None else ""
        (path / "known.tsv").write_text(known)
        (path / "rows.tsv").write_text("row\tcell\tsecond cell\n")
        fake = path / ("scala-cli" if oracle_side else "teq")
        if script is not None:
            fake.write_text("#!/bin/sh\n" + script + "\n")
            fake.chmod(0o755)
        if not oracle_side:
            # The matrix and split-client legs compile a fixture before invoking teq.
            fixture = path / "scala-cli"
            fixture.write_text("#!/bin/sh\nexit 0\n")
            fixture.chmod(0o755)
        args = Namespace(check=None, measure=None, oracle=oracle_side, tenth=False, write_known=None, write_oracle=None)
        with patch.dict(os.environ, TEQ=str(fake), PATH=str(path) + os.pathsep + os.environ["PATH"], SL=str(fake)), \
                patch.dict(LIMITS, build=LIMITS["build"] if build_limit is None else build_limit):
            verdict(args, [cell], path, path, status, reason, name)
        print(f"plant {name}: refused" if status else f"{name} control passed")

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "rows.tsv").write_text("row\tcell\tsecond cell\n")
        for kind in observation_plants(root / "observations", run, sample=sample, pickles=not sample):
            completed[kind] += 1
            ran += 1
        for kind in named_plants(root / "named"):
            completed[kind] += 1
            ran += 1
        from run import AGAIN
        for kind in binding_plants.plants(root, "erasure", BINDING, BINDING_FORMS, BINDING_LINE, sample, AGAIN):
            completed[kind] += 1
            ran += 1
        from observe import scalac
        for kind in (*witness_plants.plants("erasure", version, sample), *core_plant.plants(),
                     *jvm_plants.plants(root / "jvm", lambda work, dest, source: [*scalac(work, dest), source]),
                     *(() if sample else (*generator_plants(), *batch_plants(root / "batch"),
                                          *session_plants.plants(root / "session")))):
            completed[kind] += 1
            ran += 1
        from option_plants import plants as option_plants
        for reason in option_plants(root / "options"):
            print("option drop: " + reason)
            completed["option drops"] += 1
            ran += 1
        for arguments, options in product_plants(root):
            process(root, *arguments, **options)
        cell = next(c for c in cases() if c[0] == "e000a0p1")
        for cells, tenth, reason in (([], False, "empty generated set"), ([cell], True, "empty selected set")):
            reference = {cell[0]: dict(build="built", owner=cell[0] + "/Probe", method=[method])} if cells else {}
            args = Namespace(check=root / "measured", oracle=False, tenth=tenth, write_known=None, write_oracle=None)
            write_table(root / "scalac.jsonl", version, reference)
            write_table(args.check, version | {"side": "teq", "sample": "tenth" if tenth else "whole"}, {})
            (root / "known.tsv").write_text("")
            verdict(args, cells, root, root, 1, reason, reason)
            print(f"plant {reason}: refused")
        case(root, None, "GREEN")
        plants = [("descriptor", "implementation[0].descriptor"), ("ACC_BRIDGE", "bridge[0].flags"),
                  ("message", "unexpected ['build']"), ("column", "unexpected ['build']"),
                  ("unlisted classification", "inconsistent known fields, classification"),
                  ("matching run errors", "invalid no-oracle record"), ("absent method", "invalid implementation"),
                  ("unlisted no oracle", "no-oracle roster differs")]
        for plant, reason in plants:
            case(root, plant, reason)
        closed = [("missing row", "missing"), ("malformed row", "missing ['owner']"),
                  ("duplicate row", "duplicate"), ("unknown cell", "unknown cell")]
        for plant, reason in closed:
            case(root, plant, reason)
        process(root, "oracle timeout", "exec sleep 20", "timed out after 1 seconds", oracle_side=True, build_limit=1)
        process(root, "oracle process failure", "exit 3", "compiler exit 3", oracle_side=True)
        process(root, "unlisted timeout", "exec sleep 20", "unexpected ['compiler_failure']", build_limit=1)
        process(root, "listed timeout", "exec sleep 20", "GREEN", listed={"compiler_failure": "timed out"}, status=0, build_limit=1)
        process(root, "listed timeout answered", "exit 0", "became equal while listed", listed={"compiler_failure": "timed out"})
        case(root, "changed listed oracle", f"scalac's record of {key} changed since the cell was listed")

        printed = ("printed", ("row", "js Main", 0, "row"), 'object Main { def main(args: Array[String]) = println("right") }')
        reference = {"build": "built", "status": 0, "output": "right\n"}
        listed = reference | {"output": "first\nsecond\n"}
        emit = """for opt do if [ "$prev" = -o ]; then echo 'console.log("first"); console.log("second");' > "$opt"; fi; prev=$opt; done"""
        process(root, "listed multiline stdout", emit, "GREEN", cell=printed, reference=reference, listed=listed, status=0)
        process(root, "changed stdout tail", emit.replace("second", "third"), "first\\nthird\\n",
                cell=printed, reference=reference, listed=listed)

        probes = {c[0]: c for c in row_cases()}
        panic = "echo \"thread 'main' panicked at src/main.rs:1:1:\"; exit 101"
        endings = [("signal", "kill -TERM $$", "unexpected ['compiler_failure']: {'compiler_failure': 'signal 15'}", None),
                   ("timeout", "exec sleep 20", "unexpected ['compiler_failure']: {'compiler_failure': 'timed out'}", 1),
                   ("missing binary", None, "No such file or directory", None)]
        for k in ("s48-29", "s48-29-collision", "cal-14-more"):
            cell = probes[k]
            if k == "s48-29-collision":
                reference = {"build": d | {"file": k + ".scala", "id": "E120"}}
            else:
                _, owner, member = cell[1][1].split()
                reference = dict(build="built", owner=owner, member=member, members=[method | {"name": member}])
            listed = {"compiler_failure": "panic"}
            if k == "cal-14-more":
                listed = reference | {"members": [reference["members"][0] | {"descriptor": "(J)I"}]}
                process(root, k + " panic", panic, "unexpected ['compiler_failure']: {'compiler_failure': 'panic'}",
                        cell=cell, reference=reference, listed=listed)
            else:
                process(root, k + " panic", panic, "GREEN", cell=cell, reference=reference, listed=listed, status=0)
            for ending, script, reason, build_limit in endings:
                process(root, k + " " + ending, script, reason, cell=cell, reference=reference,
                        listed=listed, build_limit=build_limit)

        process(root, "unlocated error on success", "echo 'error: planted' >&2; exit 0",
                "compiler exit 0 with an error diagnostic")
        for oracle_side in (False, True):
            side = "scalac" if oracle_side else "teq"
            # A real --diagnostics file with no errors, followed by an unsuccessful exit.
            empty = 'for opt do if [ "$prev" = --diagnostics ]; then : > "$opt"; fi; prev=$opt; done\n'
            process(root, side + " refusal without diagnostic", empty + "echo '1 error found'; exit 1",
                    "without a located compiler refusal", oracle_side=oracle_side)
            diagnostic = ("printf '%s\\n' '-- [E007] Type Mismatch Error: planted.scala:1:0 ---' '1 |bad' '  |^' '  |wrong type'" if oracle_side else
                          """for opt do if [ "$prev" = --diagnostics ]; then echo '{"file":"planted.scala","line":1,"col":1,"severity":"error","message":"wrong type"}' > "$opt"; fi; prev=$opt; done""")
            process(root, side + " diagnostic with exit zero", diagnostic + "; exit 0",
                    "compiler exit 0 with an error diagnostic", oracle_side=oracle_side)

        # Each wrapper accepts every invocation except the option combination of the tested leg.
        matrix_cell = next(cases())
        legs = [
            ("matrix JVM", matrix_cell, ("compiler build", "--target jvm", "--products"), False),
            ("row JVM", probes["s48-29"], ("compiler build", "--target jvm", "--all-mains", "--products"), False),
            ("row check", probes["s48-29-collision"], ("compiler check", "--std scala-library"), False),
            ("row JS", probes["s49-43"], ("compiler build", "-o", "--std scala-library"), False),
            ("split JS client", probes["s43-21"], ("compiler build", "-o", "--std scala-library"), False),
            ("scalac", probes["s48-29-collision"], ("compile", "-S 3.8.4", "--server=false", "--offline", "-q", "--jvm system"), True),
        ]
        for name, cell, options, oracle_side in legs:
            checks = [f'case " $* " in *" {option} "*) ;; *) exit 0;; esac' for option in options]
            process(root, name, "\n".join([*checks, "exit 7"]), "compiler exit 7", cell=cell, oracle_side=oracle_side)
    print(f"{len(plants)} of {len(plants)} wrong-value and record plants failed")
    print("fails closed: 6 of 6 plants failed the run: a missing record, a malformed record, "
          "a duplicated record, a record of an unknown cell, a timed-out process, a failed process")
    print("fails closed: listed compiler endings, refusal status and diagnostic, "
          "listed scalac record and compiler options checked")
    # Each form's last line is refused with any one of its kinds at zero: the gate's line every kind but those of
    # WHOLE_ONLY, the whole those as well.
    for kinds in (line_kinds(True), line_kinds(False)):
        for kind in kinds:
            empty_kind_plant("erasure", kinds, kind)
    ran += 1
    completed["empty plant kind"] += 1
    print(summary("erasure", ran, completed, line_kinds(sample)))


if __name__ == "__main__":
    from run import run, VERSION

    checked_selftest(run, VERSION)
