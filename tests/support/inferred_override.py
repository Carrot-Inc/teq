"""Generate independent override programs and compare their recorded executions to scalac 3.8.4."""
import itertools
import json
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "board"))
import dotty  # noqa: E402  (the tree's judge of a refusal; it puts tests/scala3-typing on the path)
from harness import scalac_diagnostics  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from leg_options import proof_options, write_wrapper  # noqa: E402

AXES = ("result", "member", "place", "recursion", "use", "conformance")
RESULTS = ("equal", "wider", "inferred", "generic", "intersect")
MEMBERS = ("def", "val", "var", "inline-def", "transparent-inline-def", "inline-val")
PLACES = ("class", "anon", "enum")
RECURSIONS = ("none", "overload", "self")
USES = ("declared", "inherited")
LEGS = ("jvm", "js", "interp")
VERDICTS = ("as scalac", "refuses", "refuses apart", "undecided", "throws", "wrong value", "timeout", "panic", "signal", "not valid")


def cells():
    for result, member, place, rec, use in itertools.product(RESULTS, MEMBERS, PLACES, RECURSIONS, USES):
        if rec != "none" and not member.endswith("def"):
            continue
        if place == "enum" and result == "generic":
            continue
        # A concrete var cannot be overridden. Two different var types require two different setters.
        if member == "var" and result in ("inferred", "intersect"):
            continue
        yield result, member, place, rec, use, "conforms"
    for place, use in itertools.product(PLACES, USES):
        yield "equal", "def", place, "none", use, "bad-body"


def program(name, result, member, place, rec, use, conform):
    method = member.endswith("def")
    parent_kind = "def" if method else ("var" if member == "var" else "val")
    params = "(x: Int)" if method and conform == "conforms" else ""
    right = "x" if params else "3"
    inherited = {"wider": "AnyVal", "intersect": "(AnyVal | String) & (AnyVal | Array[Int])"}.get(result, "Int")
    defs = []
    if result == "intersect":
        for trait, typ in (("P1", "AnyVal | String"), ("P2", "AnyVal | Array[Int]")):
            defs.append(f"trait {trait} {{ {parent_kind} m{params}: {typ} }}")
        base = "P1 with P2"
    else:
        parent = "trait" if place == "enum" else "abstract class"
        if result == "generic":
            parent_name, base = "A[T]", "A[Int]"
            declaration = f"{parent_kind} m{params.replace('Int', 'T')}: T"
        else:
            parent_name = base = "A"
            annotation = "" if result == "inferred" else ": " + inherited
            parent_params = "(x: Int = 4)" if params else ""
            rhs = "" if member == "var" else " = " + right
            declaration = f"{parent_kind} m{parent_params}{annotation}{rhs}"
        defs.append(f"{parent} {parent_name} {{ {declaration} }}")

    rhs = {"none": right, "overload": 'm("abc") + x', "self": "if x > 0 then m(x - 1) else 0"}[rec]
    if conform == "bad-body":
        rhs = '"bad"'
    # RefChecks.scala 576-577 forbids a marked override even of an abstract var.
    modifier = "" if member == "var" else "override "
    members = [f"{modifier}{member.replace('-', ' ')} m{params} = {rhs}"]
    if rec == "overload":
        members.append("def m(s: String) = s.length")

    def reads(receiver):
        call = f"{receiver}.m" + ("(3)" if params else "")
        typ = "Int" if use == "declared" else inherited
        lines = [f"val i: {typ} = {call}", "println(i)"]
        if rec == "overload":
            lines.append(f'println({receiver}.m("abc"))')
        if member == "var":
            lines.extend([f"val replacement: {inherited} = 7", f"{receiver}.m = replacement", f"println({receiver}.m)"])
        return lines

    if place == "anon":
        # Inside the anonymous class, this still names its overload and its inline members.
        defs.append("trait Check { def check(): Unit }")
        members += ["def check(): Unit = {", *("  " + s for s in reads("this")), "}"]
        run = [f"val b = new {base} with Check {{", *("  " + s for s in members), "}", "b.check()"]
    else:
        if place == "enum":
            # Parsers.scala 4443-4450 gives an enum case parents and an empty body.
            defs.append(f"enum E extends {base} {{ case B() extends E with Impl }}")
            owner, receiver = "trait Impl", "E.B()"
        else:
            owner, receiver = "class B", "new B()"
        defs.extend([f"{owner} extends {base} {{", *("  " + s for s in members), "}"])
        run = [f"val b = {receiver}", *reads("b")]
    return "\n".join([f"package {name}", *defs, "@main def run(): Unit = {", *("  " + s for s in run), "}", ""])


def cell_name(axes):
    return "c_" + "_".join(axes).replace("-", "_")


def gen(out):
    out.mkdir(parents=True, exist_ok=True)
    def write(path, data):
        if path.exists():
            if path.read_text() != data:
                sys.exit(f"changed {path}, use a fresh directory")
        else:
            path.write_text(data)
    rows = []
    for axes in cells():
        name = cell_name(axes)
        write(out / (name + ".scala"), program(name, *axes))
        rows.append("\t".join((name, *axes)))
    write(out / "cells.tsv", "\n".join(rows) + "\n")
    print(f"inferred-override: {len(rows)} cells")


def refusal(p, step, err, scalac):
    """A refusal's diagnostics as tests/board/dotty.py's judge reads them: scalac's boxes (harness.scalac_diagnostics), teq's
    `--diagnostics` records; None where neither gave an error."""
    if scalac:
        diags = [{"severity": s, "file": f, "line": l, "column": c, "message": list(m)} for s, f, l, c, m in scalac_diagnostics(err)]
    else:
        f = p / f"{step}.diag.jsonl"
        diags = [json.loads(x) for x in f.read_text().splitlines()] if f.is_file() else []
    first = next((d for d in diags if d.get("severity") == "error"), None)
    if first is None:
        return None
    message = first["message"] if isinstance(first["message"], list) else first["message"].split("\n")
    return f"{first.get('line')}:{first.get('column', first.get('col'))}: " + " / ".join(message), diags


def observe(p, side, leg):
    for step in (("run",) if leg == "interp" else ("build", "run")):
        try:
            status = (p / (step + ".exit")).read_text().splitlines()
            out = (p / (step + ".out")).read_bytes()
            err = (p / (step + ".err")).read_text(errors="replace")
        except OSError as e:
            return "not valid", f"missing {Path(e.filename).name}", ""
        if len(status) != 1 or not status[0].isdecimal() or int(status[0]) > 255:
            return "not valid", f"invalid or duplicate {step}.exit", ""
        code = int(status[0])
        if code == 0:
            continue
        log = (err + "\n" + out.decode(errors="replace")).strip()
        first = next(iter(log.splitlines()), "")
        if code == 124 or code == 137 and "timeout: sending signal" in err:
            return "timeout", step, ""
        if code in (125, 126, 127):
            return "not valid", f"{step} exit {code} {first}", ""
        # A refusal is its exit status AND its diagnostic, on both sides: a panic (101) or a signal (over 128) is the
        # compiler's own end, a cell's kind for teq and an invalid record for the oracle.
        if code == 101 or code > 128:
            return ("not valid", f"scalac {step} exit {code}", "") if side == "scalac" else ("panic" if code == 101 else "signal", f"{step} exit {code}", "")
        if (step == "build" or leg == "interp") and code == 1:
            diag = refusal(p, step, err, side == "scalac")
            if diag:
                return "refuses", *diag
        return ("not valid" if step == "build" else "throws"), f"{step} exit {code} {first}", ""
    return "ran", out, ""


def verdict(ref, teq, root=""):
    rs, rv, rd = ref
    ts, tv, td = teq
    if rs not in ("ran", "refuses"):
        return "not valid", f"scalac {rs} {rv}"
    if ts == rs == "refuses":
        # The tree's judge, called: severity, file, line, column and the message's lines (dotty.py `comparable`).
        judged, line = dotty.held_to_oracle(root, {"diagnostics": rd}, td)
        return {"pass": ("as scalac", ""), "marks": ("undecided", line)}.get(judged, ("refuses apart", line))
    if rs == ts and rv == tv:
        return "as scalac", ""
    if ts == "ran":
        return "wrong value", f"{tv!r} (scalac {rs} {rv!r})"
    return ts, tv


def judge(out, expected, quiet=False):
    rows = {}
    issues = defaultdict(list)
    manifest = out / "cells.tsv"
    for row in manifest.read_text().splitlines() if manifest.is_file() else []:
        cell, *axes = row.split("\t")
        if cell in rows:
            issues[cell].append("duplicate manifest row")
        if cell not in expected:
            issues[cell].append("stray manifest cell")
        elif expected[cell] != tuple(axes):
            issues[cell].append("invalid axes")
        rows[cell] = axes
    for cell in expected.keys() - rows.keys():
        issues[cell].append("missing manifest row")

    sample = next(iter(rows), next(iter(expected)))
    base = {leg: observe(out / "runs/base" / leg / sample, "base", leg) for leg in LEGS}
    for option, (targets, _) in proof_options(LEGS).items():
        for leg in LEGS:
            result = observe(out / "proof" / option / leg, "base", leg)
            if leg in targets:
                proved = base[leg][0] != "panic" and result[0] == "panic"
            else:
                proved = result == base[leg]
            if base[leg][0] == "not valid" or not proved:
                if not quiet:
                    print(f"inferred-override: a leg's option not proved: {option}, {leg}")
                return 2
        if not quiet:
            print(f"inferred-override proof: {option}: {', '.join(sorted(targets))} panic, other legs equal")

    sides = ["base"]
    if (out / "head.sha256").exists():
        sides.append("head")
    for p in (out / "runs").glob("*/*/*"):
        side, leg, cell = p.relative_to(out / "runs").parts
        known_leg = (side, leg) == ("scalac", "jvm") or (side in sides and leg in LEGS)
        if cell not in expected or not known_leg:
            issues[cell].append(f"stray record {side}/{leg}")

    counts = defaultdict(Counter)
    details, regressions = [], []
    oracles = defaultdict(Counter)
    wrong = invalid = False
    differences = []
    groups = Counter()
    for cell, axes in expected.items():
        ref = observe(out / "runs/scalac/jvm" / cell, "scalac", "jvm")
        if ref[0] == "ran":
            nlines = 2 if axes[1] == "var" or axes[3] == "overload" else 1
            if len(ref[1].splitlines()) != nlines:
                ref = "not valid", f"expected {nlines} scalac output lines, got {ref[1]!r}", ""
        oracle_line = f"{cell}\tscalac\t{ref[0]}\t{ref[1]}"
        details.append(oracle_line)
        if ref[0] != "ran":
            differences.append(oracle_line)
        cell_groups = ["all", *(f"{a}={v}" for a, v in zip(AXES, axes))]
        groups.update(cell_groups)
        for group in cell_groups:
            oracles[group][ref[0]] += 1
        for leg in LEGS:
            for side in sides:
                state, reason = verdict(ref, observe(out / "runs" / side / leg / cell, side, leg), str(out))
                if cell in issues:
                    state, reason = "not valid", ", ".join(issues[cell])
                if side == "base":
                    base_right = state == "as scalac"
                elif base_right and state != "as scalac":
                    regressions.append(f"{cell}\t{leg}")
                details.append(f"{cell}\t{side}/{leg}\t{state}\t{reason}")
                if state != "as scalac":
                    differences.append(details[-1])
                for group in cell_groups:
                    counts[side, group, leg][state] += 1
                invalid |= state == "not valid"
                wrong |= side == sides[-1] and state != "as scalac"
    summary = [f"inferred-override: {len(expected)} cells", "scalac: " + ", ".join(f"{n} {k}" for k, n in sorted(oracles["all"].items())),
               "counts in order: " + " / ".join(VERDICTS),
               "group\tcells\tscalac ran/refused/invalid\t" + "\t".join(f"{side}/{leg}" for side in sides for leg in LEGS)]
    ordered_groups = ["all"]
    for i, axis in enumerate(AXES):
        values = dict.fromkeys(axes[i] for axes in expected.values())
        ordered_groups.extend(f"{axis}={value}" for value in values)
    for group in ordered_groups:
        n = groups[group]
        values = ["/".join(str(counts[side, group, leg][v]) for v in VERDICTS) for side in sides for leg in LEGS]
        ran, refused = oracles[group]["ran"], oracles[group]["refuses"]
        summary.append("\t".join([group, str(n), f"{ran}/{refused}/{n - ran - refused}", *values]))
    for cell, reasons in sorted(issues.items()):
        details.append(f"{cell}\trecords\tnot valid\t{', '.join(reasons)}")
        differences.append(details[-1])
    if len(sides) == 2:
        for leg in LEGS:
            lost = [item for item in regressions if item.endswith("\t" + leg)]
            summary.append(f"{leg}: cells right on the base and not right on the head: {len(lost)}")
            summary.extend("  " + item for item in lost)
    summary.append(f"inferred-override: {sides[-1]} " + ("differs from scalac" if wrong or issues else "as scalac"))
    if invalid or issues:
        # Fails closed: a missing, malformed, duplicate or unknown record, or the oracle's or the harness's own failure.
        summary.append("inferred-override: FAILED: invalid records (missing, malformed, duplicate, unknown cell, or the oracle's or the harness's failure)")
    (out / "verdicts.tsv").write_text("\n".join(details) + "\n")
    (out / "differences.tsv").write_text("\n".join(differences) + "\n")
    (out / "summary.txt").write_text("\n".join(summary) + "\n")
    if not quiet:
        print("\n".join(differences + summary))
    return 2 if invalid or issues else int(wrong)


BOX = "-- [E007] Type Mismatch Error: X.scala:2:3 ----\n2 | val x\n  | ^^^\n  | Found: X\n  | Required: Y\n"


def selftest(tmp):
    """Three stages: matching records judged 0; the compiler's own differences (refusals judged by the tree's judge, a
    throw, a wrong value, its timeout) judged 1, each verdict as planted; then each kind of invalid record (missing,
    malformed, duplicate and unknown cells, the oracle's failure and timeout, the harness's failure) FAILS the run, 2."""
    tmp.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=tmp) as d:
        out = Path(d)
        names = ("ok", "mismatch", "apart", "same_error", "throws", "wrong", "timeout", "passes_refusal",
                 "missing", "duplicate", "stray_run", "bad_oracle", "oracle_timeout", "harness")
        axes = next(cells())
        expected = dict.fromkeys(names, axes)
        manifest = [name + "\t" + "\t".join(axes) for name in names]
        (out / "cells.tsv").write_text("\n".join(manifest) + "\n")
        (out / "head.sha256").touch()
        def plant(side, leg, cell, step, rc, stdout="", stderr="", diag=None):
            p = out / "runs" / side / leg / cell
            p.mkdir(parents=True, exist_ok=True)
            for suffix, data in (("exit", f"{rc}\n"), ("out", stdout), ("err", stderr)):
                (p / f"{step}.{suffix}").write_text(data)
            if diag is not None:
                (p / f"{step}.diag.jsonl").write_text(json.dumps({"severity": "error", "file": "X.scala", **diag}) + "\n")
        for cell in names:
            for side, leg in [("scalac", "jvm"), *itertools.product(("base", "head"), LEGS)]:
                if leg != "interp":
                    plant(side, leg, cell, "build", 0)
                plant(side, leg, cell, "run", 0, "4\n")
        for option, (targets, _) in proof_options(LEGS).items():
            for leg in LEGS:
                directory = out / "proof" / option / leg
                shutil.copytree(out / "runs/base" / leg / names[0], directory)
                if leg in targets:
                    (directory / ("run.exit" if leg == "interp" else "build.exit")).write_text("101\n")
        proof = out / "proof/--std=scala-library"
        for label, leg, status in (("dropped option", "jvm", "0"), ("leaked option", "js", "101"),
                                   ("missing proof result", "js", None)):
            path = proof / leg / "build.exit"
            previous = path.read_text()
            if status is None:
                path.unlink()
            else:
                path.write_text(status + "\n")
            if judge(out, expected, quiet=True) != 2:
                raise ValueError(f"selftest missed {label}")
            print(f"inferred-override selftest: {label} fails the run (2)")
            path.write_text(previous)
        if judge(out, expected, quiet=True) != 0:
            raise ValueError("matching records rejected")
        _, _, line, col, msg = scalac_diagnostics(BOX)[0]
        for cell in ("apart", "same_error", "passes_refusal"):
            plant("scalac", "jvm", cell, "build", 1, stderr=BOX)
        plant("base", "jvm", "apart", "build", 1, diag={"line": line, "col": col, "message": "other"})
        plant("base", "jvm", "same_error", "build", 1, diag={"line": line, "col": col, "message": "\n".join(msg)})
        plant("base", "jvm", "mismatch", "build", 1, diag={"line": 2, "col": 2, "message": "bad"})
        plant("base", "jvm", "throws", "run", 1, "4\n", "Exception in thread main")
        plant("base", "jvm", "wrong", "run", 0, "3\n")
        plant("base", "jvm", "timeout", "build", 124)
        plant("head", "js", "ok", "build", 124)
        # The review's P1: a panic and a signal keeping a diagnostic equal to scalac's are the compiler's own end, not a refusal.
        plant("head", "jvm", "same_error", "build", 101, stderr="thread 'main' panicked at planted", diag={"line": line, "col": col, "message": "\n".join(msg)})
        plant("head", "js", "same_error", "build", 139, diag={"line": line, "col": col, "message": "\n".join(msg)})
        if judge(out, expected, quiet=True) != 1:
            raise ValueError("the compiler's own differences, its timeout among them, not judged as differences alone")
        (out / "cells.tsv").write_text("\n".join([*manifest, manifest[9], "unknown\tend"]) + "\n")
        plant("base", "jvm", "extra", "run", 0)
        (out / "runs/base/jvm/missing/run.exit").unlink()
        (out / "runs/base/jvm/stray_run/run.exit").write_text("0\n0\n")
        (out / "runs/scalac/jvm/bad_oracle/build.exit").unlink()
        plant("scalac", "jvm", "oracle_timeout", "build", 124)
        plant("base", "jvm", "harness", "build", 127, stderr="timeout: failed to run command")
        plant("scalac", "jvm", "passes_refusal", "build", 101, stderr=BOX)  # the oracle's panic keeping its diagnostic
        if judge(out, expected, quiet=True) != 2 or "FAILED" not in (out / "summary.txt").read_text():
            raise ValueError("invalid records did not fail the run")
        lines = (out / "verdicts.tsv").read_text().splitlines()
        results = {}
        for line in lines:
            cell, leg, state, _ = line.split("\t", 3)
            if leg == "base/jvm":
                results[cell] = state
        want = ("as scalac", "refuses", "refuses apart", "as scalac", "throws", "wrong value", "timeout", "not valid",
                "not valid", "not valid", "not valid", "not valid", "not valid", "not valid")
        heads = {l.split("\t")[1]: l.split("\t")[2] for l in lines if l.startswith("same_error\thead/")}
        if heads.get("head/jvm") != "panic" or heads.get("head/js") != "signal":
            raise ValueError(f"a panic or a signal keeping scalac's diagnostic read as a refusal: {heads}")
        fence = (out / "summary.txt").read_text().splitlines()
        want_fence = {"  ok\tjs", "  same_error\tjvm", "jvm: cells right on the base and not right on the head: 1",
                      "js: cells right on the base and not right on the head: 1",
                      "interp: cells right on the base and not right on the head: 0"}
        if results != dict(zip(names, want)) or not want_fence <= set(fence):
            raise ValueError((results, lines))
        if not {"extra\trecords\tnot valid\tstray record base/jvm", "unknown\trecords\tnot valid\tstray manifest cell"} <= set(lines):
            raise ValueError("stray records accepted")
    print("inferred-override selftest: matching 0; the compiler's own differences 1 (refusals by dotty.py's judge, a throw, a wrong value, a timeout); "
          "missing, malformed, duplicate, unknown cell, oracle failure, oracle timeout, the oracle's panic keeping its diagnostic and harness failure each FAIL the run (2); a head panic and signal keeping scalac's diagnostic read as their kinds")


if __name__ == "__main__":
    verb, path = sys.argv[1], Path(sys.argv[2])
    if verb == "gen":
        gen(path)
    elif verb == "wrappers":
        for option, (_, condition) in proof_options(LEGS).items():
            print(write_wrapper(path / "proof" / option, sys.argv[3], option, condition))
    elif verb == "selftest":
        selftest(path)
    elif verb == "judge":
        selftest(path / "tmp")
        sys.exit(judge(path, {cell_name(a): a for a in cells()}))
    else:
        sys.exit("usage: inferred_override.py gen|judge|selftest <dir> or wrappers <dir> <base teq>")
