"""The suite's self-test, first in every run: each plant must turn the run red for its own reason, and the green
plants must stay green. Plants into the judge's inputs are made over a green set from scalac's record (this
compiler's observation copied from scalac's); a plant that needs the compiler to misbehave runs through a wrapper
of the binary, on one small cell. The last line counts each kind of plant.

A build's validity, its end, its capture and its outputs, each kind through the suite's own entry beside its control: `verified` (a class whose constructor's
`max_stack` a wrapper sets to 0: the build abnormal, the class named); `verdict` (a compiler that cannot start, exit
127, on a program both compilers refuse; a refusal with no located error against scalac's refusal; the diagnostics
file's option dropped); `capture` (a capture made from other source bytes is made again into an emptied directory,
and its binding is read as stale); `fresh` (a wrapper that ends 0 without running the compiler, in the directory of
an earlier build of the same cell).

A PLANT's SUBJECT (`subject`): a plant whose subject the record or a build does not hold is a named red, `the plant
<name> has no subject: <why>`, counted as `no subject` in the last line, and the other plants go on; a plant that could
not run never counts as one that was caught. The class oracle's self-test holds the same rule (tests/class-oracle/
plants.py); the two share no module of their self-tests."""
import contextlib
import copy
import json
import os
import stat
from collections import Counter
from pathlib import Path

import capture
import jvm
import observe
import lifted_rows as rows
import run

SMALL = "closure_val"


def wrapper(d, name, body, teq):
    p = Path(d) / name
    p.write_text(f"#!/usr/bin/env bash\n{body}\nexec {teq} \"$@\"\n")
    p.chmod(p.stat().st_mode | stat.S_IXUSR)
    return str(p)


class NoSubject(Exception):
    pass


def subject(found, why):
    """The first of `found`, or NoSubject saying why there is none."""
    for x in found:
        return x
    raise NoSubject(why)


def run_all(teq, work, records):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    kinds, lines = Counter(), []

    @contextlib.contextmanager
    def section(name):
        try:
            yield
        except NoSubject as e:
            kinds["no subject"] += 1
            lines.append(f"self-test: the plant {name} has no subject: {e}")

    with section("every plant (each is made over the small cell's record)"):
        subject([records[SMALL]] if SMALL in records else [], f"the record holds no cell {SMALL}")
        return plants(teq, work, records, kinds, lines, section)
    return False, f"self-test: plants 0 of 0 caught, green NOT OK; no subject {kinds['no subject']} ({lines[-1]})"


def plants(teq, work, records, kinds, lines, section):
    def plant(kind, name, reds, want):
        hit = any(want in r for r in reds)
        kinds[kind] += hit
        lines.append(f"{'caught' if hit else 'MISSED'} {kind}: {name}" + ("" if hit else f" (reds: {reds[:2]})"))

    rec = {SMALL: records[SMALL]}
    obs = {SMALL: {**copy.deepcopy(records[SMALL]), "verdict": {"kind": "built", "why": None}}}
    reds0 = run.judge(rec, obs, {})[0]
    green = not reds0
    lines.append(f"{'green' if green else 'NOT GREEN'}: the green set {reds0[:2]}")

    # the record
    text = run.EXPECTED.read_text()
    with section("record malformed, record duplicated"):
        first = subject((l for l in text.splitlines() if l and not l.startswith("#")), "the record holds no line")
        for kind, planted, want in (("record malformed", first.split("\t")[0] + "\t{not json\n", "malformed"),
                                    ("record duplicated", first + "\n" + first + "\n", "twice")):
            p = work / "planted.tsv"
            p.write_text(planted)
            saved = run.EXPECTED
            run.EXPECTED = p
            try:
                run.load_record()
                reds = []
            except run.Red as e:
                reds = [str(e)]
            finally:
                run.EXPECTED = saved
            plant(kind, kind, reds, want)
    o = dict(obs)
    o["no_such_cell"] = copy.deepcopy(obs[SMALL])
    plant("record missing", "an observed cell the record lacks", run.judge(rec, o, {})[0], "a cell with no record")
    plant("unknown cell", "a list line of a cell the record lacks", run.judge(rec, obs, {("nowhere", "lifting"): ("0", "0")})[0], "a cell the record lacks")
    plant("listed cell equal", "a line of a cell that is equal", run.judge(rec, obs, {(SMALL, "lifting"): ("0", "0")})[0], "which the run does not observe")
    o = copy.deepcopy(obs)
    with section("the static bit of a lifted method"):
        a_row = subject((r for r in o[SMALL]["rows"] if r["kind"] == "a"), f"the record of {SMALL} holds no lifted method")
        a_row["static"] = not a_row["static"]
        plant("lifted member differs", "the static bit of a lifted method", run.judge(rec, o, {})[0], "lifting differs and is not listed")
    o2 = copy.deepcopy(obs)
    o2[SMALL]["rows"] = [r for r in o2[SMALL]["rows"] if r["kind"] != "a"]
    plant("lifted member differs", "a lifted method this compiler lacks", run.judge(rec, o2, {})[0], "lifting differs")
    good = {(SMALL, "lifting"): (run.sha(rec[SMALL])[:16], run.sha(o2[SMALL])[:16])}
    o3 = copy.deepcopy(o2)
    o3[SMALL]["build"]["stderr"] = "another failure\n"
    plant("listed line changed", "a listed cell whose observation changed", run.judge(rec, o3, good)[0], "line is stale")
    o4 = copy.deepcopy(obs)
    o4[SMALL]["run"]["stdout"] = "planted\n"
    plant("value differs", "the program's output", run.judge(rec, o4, {})[0], "value differs")
    o5 = copy.deepcopy(obs)
    o5[SMALL]["build"] = {"exit": 1, "timed_out": False, "stderr": "error\n", "stdout": ""}
    o5[SMALL]["verdict"] = {"kind": "refused", "why": None}
    o5[SMALL].pop("rows")
    plant("failed process", "this compiler refuses the cell", run.judge(rec, o5, {})[0], "build differs")

    # the recogniser: a lifted method is told by the pickle, not by its name
    cf_rows = [r for r in records[SMALL]["rows"] if r["kind"] == "a"]
    plant("recogniser", "scalac's lifted method is recognised", ["recognised"] if cf_rows else [], "recognised")
    mem, kinds_ = rows.pickled([f"class\t{cf_rows[0]['class']}\tmodule", f"member\t{cf_rows[0]['class']}\t{cf_rows[0]['name']}\t"]) if cf_rows else ({}, {})
    told = "lifted" if cf_rows and cf_rows[0]["name"] not in mem.get(cf_rows[0]["class"], {}) else "member"
    plant("recogniser", "the same name declared by the pickle is no lifted method", ["by the pickle"] if told == "member" else [], "by the pickle")
    try:
        rows.pickled(["member\tC"])
        reds = []
    except ValueError as e:
        reds = [str(e)]
    plant("reader malformed", "a malformed line of the pickle reader", reds, "malformed")
    unrun, said = run_all(teq, work / "no-subject", {c: r for c, r in records.items() if c != SMALL})
    plant("subject", "a record without the small cell, every plant's subject", [] if unrun else [said],
          f"no subject 1 (self-test: the plant every plant (each is made over the small cell's record) has no subject: "
          f"the record holds no cell {SMALL})")

    # the compiler under test through wrappers, on the small cell
    import cells as cells_mod
    with section("every plant through a wrapper of the compiler (each is made on the small cell)"):
        cell = subject((c for c in cells_mod.cells() if c[0] == SMALL), f"the cell {SMALL} is not among the cells")
        wrapped_plants(teq, work, records, rec, obs, cell, plant, kinds, lines, section)
    return verdict(kinds, lines, green)


def wrapped_plants(teq, work, records, rec, obs, cell, plant, kinds, lines, section):
    """The plants through wrappers of the compiler, on the small cell `cell`."""

    def observed(binary):
        return run.teq_observations(binary, work / "obs", [cell], 1)

    plant("tool cannot start", "a missing binary", run.judge(rec, observed(str(work / "no-such-teq")), {})[0], "a tool cannot start")
    saved = observe.sc.LIMIT["teq"]
    observe.sc.LIMIT["teq"] = 5
    try:
        reds = run.judge(rec, observed(wrapper(work, "slow", "sleep 30", teq)), {})[0]
    finally:
        observe.sc.LIMIT["teq"] = saved
    plant("timed out", "a compiler that sleeps past the bound", reds, "timed out")
    plant("panic", "a compiler that panics", run.judge(rec, observed(wrapper(work, "panic", "echo \"thread 'main' panicked at src/x.rs:1:1\" >&2; exit 101", teq)), {})[0], "panicked")
    drop = wrapper(work, "notarget", 'args=(); skip=0; for x in "$@"; do if [ "$x" = "--target" ]; then skip=1; continue; fi; if [ $skip = 1 ]; then skip=0; continue; fi; args+=("$x"); done; set -- "${args[@]}"', teq)
    plant("option dropped", "a wrapper that drops --target jvm", run.judge(rec, observed(drop), {})[0], SMALL)
    once = observed(teq)
    again = run.teq_observations(teq, work / "obs-again", [cell], 1)
    same = run.sha(once) == run.sha(again)
    kinds["green: another work directory"] += same
    lines.append(f"{'green' if same else 'NOT GREEN'}: the same cell in another work directory, one digest")

    build_plants(work, teq, rec, records, observed, plant, lines, section)
    pickle_plants(rec, obs, plant, lines)
    pin_plants(work, teq, cell, plant, lines)


def verdict(kinds, lines, green):
    # Every JVM the suite starts, through tests/support/jvm.py: the helper's planted launches, then the suite's files.
    try:
        for i in range(1, jvm.suite_self_test(run.HERE) + 1):
            kinds["jvm"] += 1
            lines.append(f"caught jvm: the helper's planted launch or helper {i}")
    except AssertionError as e:
        lines.append(f"MISSED jvm: the suite's JVM launches: {e}")

    expected = ["record malformed", "record duplicated", "record missing", "unknown cell", "listed cell equal",
                "lifted member differs", "listed line changed", "value differs", "failed process", "recogniser",
                "reader malformed", "tool cannot start", "timed out", "panic", "option dropped", "jvm",
                "green: another work directory", "verified", "verdict", "capture", "fresh", "pickle read", "pin", "subject"]
    missed = [l for l in lines if l.startswith(("MISSED", "NOT GREEN"))]
    for l in lines:
        if not l.startswith("caught"):
            print(l)
    caught = sum(1 for l in lines if l.startswith("caught"))
    total = sum(1 for l in lines if l.startswith(("caught", "MISSED", "self-test: the plant")))
    same = kinds["green: another work directory"] > 0
    ok = green and same and not missed and not kinds["no subject"] and all(kinds[k] > 0 for k in expected)
    return ok, (f"self-test: plants {caught} of {total} caught, green {'ok' if green and same else 'NOT OK'}; by kind: "
                + ", ".join(f"{k} {kinds[k]}" for k in expected) + f"; no subject {kinds['no subject']}")


PLANTS = Path(__file__).resolve().parents[1] / "class-oracle" / "plants.py"
TWO = """class A(val x: Int) { def f = x + 1 }
class B(val y: Int) { def g = y * 2 }
object Main:
  def main(args: Array[String]): Unit = println(new A(1).f + new B(2).g)
"""


def build_plants(work, teq, rec, records, observed, plant, lines, section):
    """The plants of a build's validity, its end, its capture and its outputs (the module's doc). The control is the
    small cell built by this compiler and judged against its listed lines (their digests bind the build's streams,
    which its diagnostics file leaves as they were)."""
    known = {k: v for k, v in run.load_known(run.KNOWN)[0].items() if k[0] == SMALL}
    control = run.judge(rec, observed(teq), known)[0]
    lines.append(f"{'green' if not control else 'NOT GREEN'}: the small cell built again, judged by its listed lines {control[:2]}")

    zero = wrapper(work, "zero_max_stack", f"""'{teq}' "$@"; s=$?
[ $s = 0 ] && {{ python3 -I -B '{PLANTS}' --zero-max-stack "$@" > /dev/null || exit 70; }}
exit $s""", teq)
    unlinked = observed(zero)
    plant("verified", "a class whose constructor's max_stack is 0, the program listed nowhere", run.judge(rec, unlinked, {})[0],
          "does not link differs and is not listed")
    line = {(SMALL, "does not link"): (run.sha(rec[SMALL])[:16], run.sha(unlinked[SMALL])[:16])}
    held = not run.judge(rec, unlinked, line)[0]
    lines.append(f"{'green' if held else 'NOT GREEN'}: a program that does not link, held by its listed line")
    plant("verified", "a listed program that does not link, which links now", run.judge(rec, observed(teq), line)[0],
          "listed under does not link, which the run does not observe")

    def edited(flag):
        return wrapper(work, flag.strip("-").replace("-", "_"), f"""'{teq}' "$@"; s=$?
[ $s = 0 ] && {{ python3 -I -B '{PLANTS}' {flag} "$@" > /dev/null || exit 70; }}
exit $s""", teq)
    two = ("unlinked_two", {"Two.scala": TWO}, None)
    rec2 = {two[0]: records[SMALL]}

    def obs_two(binary):
        return run.teq_observations(binary, work / "obs-two", [two], 1)
    one = obs_two(edited("--zero-max-stack"))
    every = obs_two(edited("--zero-max-stack-every"))
    locals_ = obs_two(edited("--zero-max-locals"))
    held2 = {(two[0], "does not link"): (run.sha(rec2[two[0]])[:16], run.sha(one[two[0]])[:16])}
    first = lambda o: o[two[0]].get("unlinked") or []  # noqa: E731
    green2 = not run.judge(rec2, one, held2)[0] and len(first(one)) == 1
    lines.append(f"{'green' if green2 else 'NOT GREEN'}: a program of two classes, one of which does not link, held by its "
                 f"listed line {first(one)}")
    plant("verified", "a listed program with one class more that does not link",
          run.judge(rec2, every, held2)[0] if len(first(every)) > len(first(one)) else [], "does not link line is stale")
    plant("verified", "a listed program whose verifier's reason changed",
          run.judge(rec2, locals_, held2)[0] if [f[2] for f in first(locals_)] != [f[2] for f in first(one)] else [],
          "does not link line is stale")

    with section("a compiler that cannot start, or refuses with no located error, on a program both refuse"):
        both = subject((c for c in run.all_cells(True) if c[0] == "wf_cats_dispatch_rebuild" and c[0] in records),
                       "the record holds no program wf_cats_dispatch_rebuild")
        brec = {both[0]: records[both[0]]}

        def on_both(binary):
            return run.judge(brec, run.teq_observations(binary, work / "obs-both", [both], 1), {})[0]
        both_control = on_both(teq)
        lines.append(f"{'green' if not both_control else 'NOT GREEN'}: a program both compilers refuse {both_control[:2]}")
        plant("verdict", "a compiler that cannot start (exit 127), on a program both refuse",
              on_both(wrapper(work, "cannot_start", 'exec /nonexistent-compiler "$@"', teq)), "exit 127")
        plant("verdict", "a refusal with no located error against scalac's refusal",
              on_both(wrapper(work, "unrecorded", 'for a do [ "$prev" = --diagnostics ] && : > "$a"; prev=$a; done\n'
                                                  'echo "jvm backend: a planted construct" >&2; exit 1', teq)),
              "build differs")
    for n, (label, body, effect) in enumerate((
            ("exit 1 writing nothing", "exit 1", "no diagnostics file written"),
            ("exit 3 writing nothing", "exit 3", "no diagnostics file written"),
            ("exit 1 with an empty stderr over a diagnostics file with no error",
             'for a do [ "$prev" = --diagnostics ] && : > "$a"; prev=$a; done\nexit 1', "no refusal on stderr's first line"))):
        plant("verdict", f"a refusal with no record but {label}",
              run.judge(rec, observed(wrapper(work, f"refusal_{n}", body, teq)), {})[0], effect)
    drop = wrapper(work, "nodiagnostics", 'args=(); skip=0; for x in "$@"; do if [ "$x" = "--diagnostics" ]; then skip=1; continue; fi; if [ $skip = 1 ]; then skip=0; continue; fi; args+=("$x"); done; set -- "${args[@]}"', teq)
    plant("verdict", "a wrapper that drops --diagnostics", run.judge(rec, observed(drop), {})[0], "no diagnostics file written")

    old, new = b'object Main { def f: String = "old" }\n', b'object Main { def f: Int = 2 }\n'
    cases, out = work / "capture-cases", work / "capture"
    cases.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    source = cases / "Main.scala"
    calls = []

    def stub(srcs, classes):
        calls.append(srcs[0].read_bytes())
        Path(classes).mkdir(parents=True, exist_ok=True)
        (Path(classes) / f"Main{len(calls)}.class").write_bytes(srcs[0].read_bytes())
        return 0, "", ""
    saved = capture.scalac_side.scalac
    capture.scalac_side.scalac = stub
    try:
        source.write_bytes(old)
        first = capture.capture_one(out, source)
        kept = capture.capture_one(out, source)
        source.write_bytes(new)
        again = capture.capture_one(out, source)
    finally:
        capture.scalac_side.scalac = saved
    left = sorted(p.name for p in (out / "Main" / "classes").iterdir())
    status = capture.read_status(out / "Main" / "status.json")
    ok = (first, kept, again) == ("ok", "kept", "ok") and calls == [old, new] and left == ["Main2.class"]
    plant("capture", "a capture made from other source bytes, captured again into an emptied directory",
          ["captured again"] if ok else [f"{first} {kept} {again} {left}"], "captured again")
    stale = capture.binding_faults(dict(status, binding={**status["binding"], "source": "0" * 64}), new)
    plant("capture", "a capture's binding naming other source bytes", [f"stale: {stale}"] if stale == ["source"] else [], "stale")
    lines.append(f"{'green' if not capture.binding_faults(status, new) else 'NOT GREEN'}: a capture's binding that holds")

    noop = wrapper(work, "noop", "exit 0", teq)
    observed(teq)
    plant("fresh", "a build that does not run, over an earlier build's directory", run.judge(rec, observed(noop), {})[0],
          "exit 0 with no")


def pickle_plants(rec, obs, plant, lines):
    """A failed read of this compiler's pickles, observed by its stable part (run.pickle_failure): the same exception's
    class with another message is the same observation (green); another class is red by name; a pickle that reads now
    where a failure is listed is red by name."""
    def failed(said):
        o = copy.deepcopy(obs)
        o[SMALL].pop("rows")
        o[SMALL]["pickle_error"] = said
        return {SMALL: run.normalised(o[SMALL])}
    first = failed("dotty.tools.dotc.core.RecursionOverflow: TypeError")
    fam = "pickle read alone: dotty.tools.dotc.core.RecursionOverflow"
    line = {(SMALL, fam): (run.sha(rec[SMALL])[:16], run.sha(first[SMALL])[:16])}
    held = not run.judge(rec, first, line)[0]
    same = not run.judge(rec, failed("dotty.tools.dotc.core.RecursionOverflow: Recursion limit exceeded."), line)[0]
    lines.append(f"{'green' if held and same else 'NOT GREEN'}: a listed failed read, read again with another message "
                 "of the same exception's class")
    plant("pickle read", "a failed read listed, read again failing by another exception's class",
          run.judge(rec, failed("java.lang.AssertionError: NoDenotation.owner"), line)[0] if held else [],
          "pickle read alone: java.lang.AssertionError differs and is not listed")
    plant("pickle read", "a failed read listed, the pickle read now",
          run.judge(rec, obs, line)[0] if held else [], f"listed under {fam}, which the run does not observe")
    reported = failed("the reading reported errors")
    plant("pickle read", "a failed read listed by its exception's class, the reading reporting errors now",
          run.judge(rec, reported, line)[0] if held else [], "pickle read alone: the reading reported errors differs")


def pin_plants(work, teq, cell, plant, lines):
    """The pin of a capture whose class of scalac's does not link, through the record's own capture reading
    (run.capture_records): pinned by a line that holds, the program is left out (green); a pin naming another reason,
    or no pin, fails the record by name."""
    zero = wrapper(work, "zero_max_stack_pin", f"""'{teq}' "$@"; s=$?
[ $s = 0 ] && {{ python3 -I -B '{PLANTS}' --zero-max-stack "$@" > /dev/null || exit 70; }}
exit $s""", teq)
    run.teq_observations(zero, work / "obs-pin", [cell], 1)
    built = work / "obs-pin" / "cells" / cell[0] / "tq"
    source = 'object Main { def main(args: Array[String]): Unit = () }\n'
    cases = work / "pin-cases"
    cases.mkdir(parents=True, exist_ok=True)
    (cases / "Main.scala").write_text(source)
    cap = work / "pin-capture"
    classes = observe.sc.emptied(cap / "Main") / "classes"
    for p in built.rglob("*.class"):
        to = classes / p.relative_to(built)
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(p.read_bytes())
    (cap / "Main" / "status.json").write_text(json.dumps({"exit": 0, "timed_out": False, "stderr": "",
                                                           "binding": capture.binding(source.encode())}))
    names = [str(p.relative_to(classes))[:-len(".class")] for p in sorted(classes.rglob("*.class"))]
    faults = observe.class_file_rows.unlinked(classes, names, [observe.sc.SL])
    wf = [("wf_Main", {"Main.scala": source}, None)]

    def read(pin_faults):
        pins = work / "pins.tsv"
        pins.write_text("" if pin_faults is None else
                        f"wf_Main\t{observe.sides.PIN}\t{observe.sides.pin_digest(pin_faults)}\t-\t{len(pin_faults)}\t-\n")
        try:
            return run.capture_records(cap, wf, work / "pin-read", 1, cases, pins), []
        except run.Red as e:
            return None, [str(e)]
    got, reds = read(faults)
    held = bool(faults) and got == {} and not reds
    lines.append(f"{'green' if held else 'NOT GREEN'}: a capture whose class does not link, pinned by a line that holds {reds[:1]}")
    plant("pin", "a pin naming another reason", read([[f[0], f[1], f[2] + " (another)"] for f in faults])[1] if held else [],
          "its pinned `no oracle: scalac's class does not link` line is stale")
    plant("pin", "a capture whose class does not link, pinned by no line", read(None)[1] if held else [], "no line pins it")
