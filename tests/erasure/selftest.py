"""The gate over complete and deliberately damaged measurement files."""
from argparse import Namespace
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
    offset, = [a for (name, _), a, _ in Located(raw).locations if name == ref["member"]]
    flags, = struct.unpack_from(">H", raw, offset)
    struct.pack_into(">H", raw, offset, flags ^ 0x1000)
    path.write_bytes(raw)
    yield ("source probe ACC_SYNTHETIC", script, "members[0].flags"), dict(cell=probe, reference=ref)


def selftest(run, version):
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

    def verdict(args, cells, suite, work, status, reason):
        trace = StringIO()
        with redirect_stdout(trace):
            got = run(args, cells, suite, work)
        if got != status or reason not in trace.getvalue():
            raise ValueError(f"self-test: expected exit {status} and {reason!r}, got {got}: {trace.getvalue()}")

    def case(root, plant, reason):
        write_table(root / "scalac.jsonl", version, oracle)
        args = Namespace(check=root / "measured", oracle=False, tenth=False, write_known=None, write_oracle=None)
        actual = deepcopy(rows)
        if plant == "matching run errors":
            actual[refused] = {"no_oracle": "scalac crashed in erasure"}
            write_table(root / "scalac.jsonl", version, oracle | {refused: actual[refused]})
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
        verdict(args, group, root, root, int(bool(plant)), reason)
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
            verdict(args, [cell], path, path, status, reason)
        print(f"plant {name}: refused" if status else f"{name} control passed")

    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "rows.tsv").write_text("row\tcell\tsecond cell\n")
        for arguments, options in product_plants(root):
            process(root, *arguments, **options)
        cell = next(c for c in cases() if c[0] == "e000a0p1")
        for cells, tenth, reason in (([], False, "empty generated set"), ([cell], True, "empty selected set")):
            reference = {cell[0]: dict(build="built", owner=cell[0] + "/Probe", method=[method])} if cells else {}
            args = Namespace(check=root / "measured", oracle=False, tenth=tenth, write_known=None, write_oracle=None)
            write_table(root / "scalac.jsonl", version, reference)
            write_table(args.check, version | {"side": "teq", "sample": "tenth" if tenth else "whole"}, {})
            (root / "known.tsv").write_text("")
            verdict(args, cells, root, root, 1, reason)
            print(f"plant {reason}: refused")
        case(root, None, "GREEN")
        plants = [("descriptor", "implementation[0].descriptor"), ("ACC_BRIDGE", "bridge[0].flags"),
                  ("message", "unexpected ['build']"), ("column", "unexpected ['build']"),
                  ("unlisted classification", "inconsistent known fields, classification"),
                  ("matching run errors", "invalid no-oracle record"), ("absent method", "invalid implementation")]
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
            ("scalac", probes["s48-29-collision"], ("compile", "-S 3.8.4", "--server=false", "--jvm system"), True),
        ]
        for name, cell, options, oracle_side in legs:
            checks = [f'case " $* " in *" {option} "*) ;; *) exit 0;; esac' for option in options]
            process(root, name, "\n".join([*checks, "exit 7"]), "compiler exit 7", cell=cell, oracle_side=oracle_side)
    print(f"{len(plants)} of {len(plants)} wrong-value and record plants failed")
    print("fails closed: 6 of 6 plants failed the run: a missing record, a malformed record, "
          "a duplicated record, a record of an unknown cell, a timed-out process, a failed process")
    print("fails closed: listed compiler endings, refusal status and diagnostic, "
          "listed scalac record and compiler options checked")


if __name__ == "__main__":
    from run import run, VERSION

    selftest(run, VERSION)
