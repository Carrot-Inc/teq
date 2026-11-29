"""Generate and judge the cyclic bound table run by cyclic-bound.sh."""
import csv
import re
import sys
import tempfile
import textwrap
from collections import Counter
from pathlib import Path
from typing import NamedTuple

PARAMS = {
    "two": "A <: B, B <: A",
    "three": "A <: B, B <: C, C <: A",
    "self": "A <: A",
    "lower": "A >: B, B >: A",
    "mixed": "A <: B, B >: A",
    "alias": "A <: T[B], B <: A",
    "f_bound": "A <: Comparable[A]",
    "earlier": "A, B <: A",
    "mutual_f": "A <: Ordered[B], B <: Ordered[A]",
}
BODIES = {"a": "a", "getClass": "a.getClass", "toString": "a.toString"}
LEGS = ("check", "jvm", "js", "interp")
VERDICTS = ("as scalac", "refuses apart", "crash", "accepts", "refuses", "wrong value", "timeout")


def cells():
    for form in (*PARAMS, "member"):
        for owner in ("method", "class", "given", "type_alias"):
            if form == "member" and owner != "class":
                continue
            for body in BODIES:
                if owner == "type_alias" and body != "a":
                    continue
                label = "class_params" if (form, owner) == ("two", "class") else form
                yield f"cb_{label}_{owner}_{body}", label, owner, body


def program(name, form, owner, body):
    params = PARAMS.get(form, PARAMS["two"])
    expr = BODIES[body]
    result = "A" if body == "a" else "Any"
    method = f"(a: A): {result} = {expr}"
    decls = ["type T[X] = X"] if form == "alias" else []
    if form == "member":
        decls.append("trait T { type A <: B; type B <: A; def f" + method + " }")
    elif owner == "method":
        decls.append(f"def f[{params}]{method}")
    elif owner == "class":
        decls.append(f"class C[{params}] {{ def f{method} }}")
    elif owner == "given":
        decls += ["trait X", f"given [{params}]: X = new X {{ def f{method} }}"]
    else:
        decls.append(f"type F[{params}] = A")
    decls.append('def main(args: Array[String]): Unit = println("ok")')
    return f"package {name}\nobject Main {{\n  " + "\n  ".join(decls) + "\n}\n"


def gen(d):
    rows = list(cells())
    for row in rows:
        path = d / row[0] / "Main.scala"
        path.parent.mkdir(parents=True, exist_ok=True)
        source = program(*row)
        if path.exists() and path.read_text() != source:
            raise ValueError(f"{path} changed; use a fresh output directory")
        path.write_text(source)
    manifest = "".join("\t".join(row) + "\n" for row in rows)
    (d / "cells.tsv").write_text(manifest)
    print(f"cyclic-bound: {len(rows)} cells")


def diagnostic(side, err):
    if side == "scalac":
        # The header position can point inside the underline. Use its first caret.
        header = re.search(r"^-- [^\n]*Error: .*Main\.scala:(\d+):\d+", err, re.M)
        if not header:
            return None
        block = err[header.end():].split("\n-- ", 1)[0]
        caret = re.search(r"^ *\|( *)\^+ *\n", block, re.M)
        if not caret:
            return None
        pos = f"{header[1]}:{len(caret[1]) + 1}"
        lines = []
        for line in block[caret.end():].splitlines():
            msg = re.fullmatch(r" *\|(.*)", line)
            if not msg:
                break
            lines.append(msg[1])
        message = textwrap.dedent("\n".join(lines))
    else:
        error = re.search(r"^(?:(?:.*Main\.scala:(\d+):(\d+): |teq: ))?error: (.*)$", err, re.M)
        if not error:
            return None
        if not error[1]:
            return error[0]
        pos = f"{error[1]}:{error[2]}"
        message = error[3] + err[error.end():]
        message = re.split(r"\n  [^\n]*\n  [ \t]*\^|\n\d+ errors? found", message, maxsplit=1)[0]
    message = re.sub(r"\n\n *Run with -explain\S* for more details\.\s*$", "", message).strip()
    return f"{pos}: {message}" if message else None


class Outcome(NamedTuple):
    kind: str
    detail: bytes | str
    step: str


def outcome(side, step, status, output, err):
    if status == 0:
        return Outcome("ok", output, step)
    if status == 124 or (status == 137 and "timeout: sending signal KILL" in err):
        return Outcome("timeout", f"{step} timed out", step)
    if status in (125, 126, 127):
        raise ValueError(f"{side}/{step}: cannot execute command: {err.strip()}")
    if status == 1 and step not in ("run", "js-run", "jvm-run"):
        msg = diagnostic(side, err)
        if msg is not None:
            return Outcome("refusal", msg, step)
    first = next((s for s in err.splitlines() if s.strip()), f"exit {status}")
    return Outcome("crash", first, step)


def read_cell(r, side):
    steps = {}
    for line in (r / "steps.tsv").read_text().splitlines():
        step, code = line.split("\t")
        if step in steps:
            raise ValueError(f"{r}: duplicate record {step}")
        steps[step] = int(code)

    def take(step):
        if step not in steps:
            raise ValueError(f"{r}: missing record {step}")
        return outcome(side, step, steps.pop(step), (r / (step + ".out")).read_bytes(),
                       (r / (step + ".err")).read_text(errors="replace"))

    if side == "scalac":
        answer = take("build")
        if answer.kind == "ok":
            answer = take("run")
    else:
        check = take("check")
        answer = dict.fromkeys(LEGS, check)
        if check.kind == "ok":
            for leg in ("jvm", "js"):
                result = take(leg + "-build")
                answer[leg] = take(leg + "-run") if result.kind == "ok" else result
            answer["interp"] = take("interp")
    if steps:
        raise ValueError(f"{r}: stray record {next(iter(steps))}")
    return answer


def verdict(oracle, observed, leg):
    if oracle.kind in ("crash", "timeout"):
        return oracle.kind
    if observed.kind in ("crash", "timeout"):
        return observed.kind
    if observed.kind == "refusal":
        if oracle.kind == "ok":
            return "refuses"
        return "as scalac" if oracle.detail == observed.detail else "refuses apart"
    if oracle.kind == "refusal":
        return "accepts"
    return "as scalac" if leg == "check" or oracle.detail == observed.detail else "wrong value"


def inventory(d, side, expected):
    root = d / "runs" / side
    actual = {p.name for p in root.iterdir()}
    if actual - expected:
        raise ValueError(f"{root}: stray cell {min(actual - expected)}")
    if expected - actual:
        raise ValueError(f"{root}: missing record for {min(expected - actual)}")


def summary(rows, sides):
    lines = ["Counts in order: " + " / ".join(VERDICTS)]
    oracle_kinds = ("ok", "refusal", "crash", "timeout")
    for side in sides:
        lines += [side, "axis\tvalue\tcells\tscalac run/refusal/crash/timeout\t" + "\t".join(LEGS)]
        for axis in ("all", "form", "owner", "body"):
            groups = {}
            for row in rows:
                if row["side"] != side:
                    continue
                counts = groups.setdefault(row.get(axis, "all"), Counter())
                counts[row["leg"], row["verdict"]] += 1
                if row["leg"] == "check":
                    counts[row["scalac"]] += 1
            for value, counts in groups.items():
                legs = ["/".join(str(counts[leg, v]) for v in VERDICTS) for leg in LEGS]
                oracle = [counts[k] for k in oracle_kinds]
                lines.append("\t".join([axis, value, str(sum(oracle)), "/".join(map(str, oracle)), *legs]))
    if "head" in sides:
        right = {(r["cell"], r["leg"]) for r in rows if r["side"] == "base" and r["verdict"] == "as scalac"}
        for leg in LEGS:
            lost = [r["cell"] for r in rows if r["side"] == "head" and r["leg"] == leg
                    and (r["cell"], leg) in right and r["verdict"] != "as scalac"]
            lines.append(f"{leg}: cells right on the base and not right on the head: {len(lost)}")
            lines.extend(lost)
    return "\n".join(lines) + "\n"


def judge(d):
    selftest(d)
    manifest = [tuple(line.split("\t")) for line in (d / "cells.tsv").read_text().splitlines()]
    if Counter(manifest) != Counter(cells()):
        raise ValueError("cells.tsv: missing, duplicate or stray cell")
    sides = ["base", "head"] if (d / "head.sha256").exists() else ["base"]
    names = {r[0] for r in manifest}
    for side in ["scalac", *sides]:
        inventory(d, side, names)
    if {p.name for p in (d / "runs").iterdir()} != {"scalac", *sides}:
        raise ValueError("unexpected side under runs/")
    rows = []
    for name, form, owner, body in manifest:
        oracle = read_cell(d / "runs/scalac" / name, "scalac")
        for side in sides:
            results = read_cell(d / "runs" / side / name, side)
            for leg, observed in results.items():
                rows.append(dict(cell=name, form=form, owner=owner, body=body, side=side, leg=leg,
                                 scalac=oracle.kind, expected=repr(oracle.detail), step=observed.step,
                                 actual=observed.kind, detail=repr(observed.detail),
                                 verdict=verdict(oracle, observed, leg)))
    with (d / "table.tsv").open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0], delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report = summary(rows, sides)
    (d / "summary.txt").write_text(report)
    print(report, end="")
    differences = sum(r["verdict"] != "as scalac" for r in rows if r["side"] == sides[-1])
    print(f"cyclic-bound: {len(manifest)} cells; {differences} {sides[-1]} cell/leg results differ from scalac")
    return int(bool(differences))


def selftest(d):
    d.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        root = Path(tmp)

        def plant(side, name, steps):
            r = root / "runs" / side / name
            r.mkdir(parents=True)
            with (r / "steps.tsv").open("w") as ledger:
                for step, code, out, err in steps:
                    ledger.write(f"{step}\t{code}\n")
                    (r / (step + ".out")).write_text(out)
                    (r / (step + ".err")).write_text(err)
            return r

        msg = "illegal cyclic type reference: upper bound B of type A refers back to the type itself"
        # The header points past the first caret in this planted underline.
        sc_err = (f"-- [E140] Cyclic Error: Main.scala:1:22 ----\n1 |object Main {{ def f[A <: B, B <: A](a: A) = a }}\n"
                  f"  |                    ^^^\n  |{msg}\n  |\n  | Run with -explain-cyclic for more details.\n"
                  "-- Error: Main.scala:1:30 ----\n  |                              ^\n  |later error\n")
        refused = read_cell(plant("scalac", "bad", [("build", 1, "", sc_err)]), "scalac")
        accepted = read_cell(plant("scalac", "good", [("build", 0, "", ""), ("run", 0, "ok\n", "")]), "scalac")
        if refused != Outcome("refusal", "1:21: " + msg, "build"):
            raise ValueError(f"selftest scalac refusal: {refused}")
        diag = f"Main.scala:1:21: error: {msg}\n"
        rows = [("check", 0, "", ""), ("jvm-build", 0, "", ""), ("jvm-run", 0, "ok\n", ""),
                ("js-build", 0, "", ""), ("js-run", 0, "ok", ""), ("interp", 124, "", "")]
        results = read_cell(plant("base", "runs", rows), "base")
        expected = ["as scalac", "as scalac", "wrong value", "timeout"]
        if [verdict(accepted, results[l], l) for l in LEGS] != expected:
            raise ValueError("selftest: check, run, wrong value or timeout")
        if verdict(refused, results["jvm"], "jvm") != "accepts":
            raise ValueError("selftest: accepts")
        for cell, code, err, oracle, want in [
                ("same", 1, diag, refused, "as scalac"), ("apart", 1, diag.replace(":21:", ":20:"), refused, "refuses apart"),
                ("message", 1, diag.replace(msg, "other"), refused, "refuses apart"),
                ("refuses", 1, diag, accepted, "refuses"), ("abort", 134, "\nstack overflow\nsecond line\n", refused, "crash")]:
            observed = read_cell(plant("base", cell, [("check", code, "", err)]), "base")
            if any(verdict(oracle, observed[l], l) != want for l in LEGS):
                raise ValueError(f"selftest: {want}")
            if cell == "abort" and observed["check"].detail != "stack overflow":
                raise ValueError("selftest: abort first line")

        for cell, steps, problem in [("missing", rows[:-1], "missing record"), ("duplicate", rows + rows[:1], "duplicate record")]:
            try:
                read_cell(plant("base", cell, steps), "base")
            except ValueError as exc:
                if problem not in str(exc):
                    raise
            else:
                raise ValueError(f"selftest missed {problem}")
        try:
            inventory(root, "scalac", {"bad"})
        except ValueError as exc:
            if "stray cell good" not in str(exc):
                raise
        else:
            raise ValueError("selftest missed stray cell")

        fence = [dict(cell="x", side=side, leg=leg, scalac="ok", verdict=v)
                 for side in ("base", "head") for leg, v in zip(LEGS, expected if side == "head" else ["as scalac"] * 4)]
        report = summary(fence, ["base", "head"])
        for leg, losses in zip(LEGS, (0, 0, 1, 1)):
            if f"{leg}: cells right on the base and not right on the head: {losses}\n" not in report:
                raise ValueError(f"selftest: {leg} fence")
    print("cyclic-bound selftest: seven verdicts, missing and duplicate records, stray cell, scalac refusal and head fences passed")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("gen", "judge", "selftest"):
        sys.exit("usage: cyclic_bound.py gen|judge|selftest <dir>")
    try:
        sys.exit({"gen": gen, "judge": judge, "selftest": selftest}[sys.argv[1]](Path(sys.argv[2])))
    except (OSError, ValueError) as error:
        print(f"cyclic-bound: {error}", file=sys.stderr)
        sys.exit(2)
