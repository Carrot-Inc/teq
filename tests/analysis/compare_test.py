#!/usr/bin/env python3
"""compare.py over recorded dumps (tests/analysis/fixtures, runs of tests/analysis.sh), as they
are and with a part of one side taken away, changed or added: every change must fail the
comparison, whatever of the rest still matches.

The API: the dumps of tests/modules/basic/a, scalac's and teq's graphs, their dependencies held
equal (scalac's on both sides), with a part of teq's graph or hashes changed. The dependencies:
scalac's dumps of tests/modules/diamond2/a (class dependencies, and binary ones of two classes of
one file on classes of one jar) and of tests/modules/sealed/b (a used name with `PatMatTarget`)
against themselves, with a tuple or a stored relation changed. A tuple moved between two classes
of one file, or a binary dependency on a class of a jar other than the one zinc keeps for it
taken away, leaves the stored relations as they were: the tuples alone tell them apart. A mapped
difference passes, and fails with the same tuple otherwise wrong beneath the mapping (another
artifact, another context, other scopes, the other side), with the relation zinc stores from it
on the other side, as does a mapping without its side and fields and one with nothing to
explain. Then the invalidation comparator (invalidation.py) over recorded dumps of its
scenarios (`invalidation_tests`).

  compare_test.py"""

import copy
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

here = os.path.dirname(os.path.abspath(__file__))


def compare(scalac, teq, case="basic_a", expect=None):
    with tempfile.TemporaryDirectory() as d:
        a, b, e = os.path.join(d, "scalac.json"), os.path.join(d, "teq.json"), os.path.join(d, "expected.txt")
        with open(a, "w") as f:
            json.dump(scalac, f)
        with open(b, "w") as f:
            json.dump(teq, f)
        extra = []
        if expect is not None:
            with open(e, "w") as f:
                f.write(expect)
            extra = ["--expect", e]
        r = subprocess.run([sys.executable, os.path.join(here, "compare.py"), a, b, "--case", case] + extra, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout


def class_index(teq, name, kind):
    for f in teq["api"]["files"]:
        for c in f["classes"]:
            n = teq["api"]["nodes"][c]
            if n[1] == name and n[5] == kind:
                return f, c
    raise KeyError((name, kind))


def hash_entry(teq, name):
    return next(h for h in teq["hashes"] if h["name"] == name)


def drop_companion(teq):
    f, c = class_index(teq, "ma.Rect", "Module")
    f["classes"].remove(c)


def bump(field):
    def change(teq):
        hash_entry(teq, "ma.Rect")[field] += 1
    return change


def drop_hashes_of(teq):
    teq["hashes"] = [h for h in teq["hashes"] if h["name"] != "ma.Util"]


def drop_all_hashes(teq):
    del teq["hashes"]


def drop_name_hashes(teq):
    del hash_entry(teq, "ma.Base")["nameHashes"]


def change_name_hash(teq):
    hash_entry(teq, "ma.Base")["nameHashes"][0][2] += 1


def drop_product(teq):
    for f in teq["api"]["files"]:
        f["products"] = [p for p in f["products"] if p != ["ma.Rect", "ma.Rect$"]]


def add_ghost_product(teq):
    teq["api"]["files"][0]["products"].append(["ghost.C", "ghost.C"])


def move_file(teq):
    teq["api"]["files"][0]["file"] = "wrong-owner/Other.scala"


def drop_declaration(teq):
    _, c = class_index(teq, "ma.Util", "Module")
    nodes = teq["api"]["nodes"]
    structure = nodes[nodes[c][7]]
    twice = next(d for d in structure[2] if nodes[d][1] == "twice")
    structure[2] = [d for d in structure[2] if d != twice]


def deps(side, part):
    return side["deps"][part]


def drop_used_name(side):
    names = deps(side, "usedName")
    names.remove(next(t for t in names if t[0] == "d2a.Circle"))


def add_used_name(side):
    deps(side, "usedName").append(["d2a.Circle", "radius2", ["Default"]])


def narrow_scopes(side):
    t = next(t for t in deps(side, "usedName") if "PatMatTarget" in t[2])
    t[2] = ["Default"]


def drop_class_dependency(side):
    deps(side, "classDependency").pop(0)


def add_class_dependency(side):
    deps(side, "classDependency").append(["d2a.Rect", "d2a.Circle", "DependencyByMemberRef"])


def change_context(side):
    t = deps(side, "classDependency")[0]
    t[2] = "DependencyByMemberRef" if t[2] != "DependencyByMemberRef" else "DependencyByInheritance"


def jar_tuples(side):
    """The binary dependencies on a jar's classes, by source and jar: per referring class the
    binary classes."""
    out = {}
    for entry, binary, cls, source, ctx in deps(side, "binaryDependency"):
        if entry.startswith("jar:"):
            out.setdefault((source, entry), {}).setdefault(cls, set()).add(binary)
    return out


def drop_binary_dependency(side):
    deps(side, "binaryDependency").pop(0)


def add_binary_dependency(side):
    deps(side, "binaryDependency").append(["jar:scala-library", "scala.Option", "d2a.Circle", "Shapes.scala", "DependencyByMemberRef"])


def move_binary_dependency(side):
    """A binary dependency of one class given to another class of its file instead."""
    for (source, entry), by_class in sorted(jar_tuples(side).items()):
        for cls in sorted(by_class):
            for other in sorted(by_class):
                moved = sorted(by_class[cls] - by_class[other])
                if other != cls and moved:
                    t = next(t for t in deps(side, "binaryDependency") if t[0] == entry and t[1] == moved[0] and t[2] == cls)
                    t[2] = other
                    return
    raise AssertionError("no binary dependency to move")


def drop_non_representative(side):
    """A binary dependency on a class of a jar that zinc does not keep as the jar's class, of a
    class whose file depends on the jar through other classes still."""
    for (source, entry), by_class in sorted(jar_tuples(side).items()):
        every = set().union(*by_class.values())
        kept = min(every)
        for cls in sorted(by_class):
            for binary in sorted(by_class[cls] - {kept}):
                if len(every) > 1:
                    tuples = deps(side, "binaryDependency")
                    tuples.remove(next(t for t in tuples if t[0] == entry and t[1] == binary and t[2] == cls))
                    return
    raise AssertionError("no binary dependency to drop")


def drop_stored_class_relation(side):
    deps(side, "relations")["classes"].pop(0)


def change_library_class(side):
    deps(side, "relations")["libraryClasses"][0][1] = "scala.Zzz"


def drop_dependencies(side):
    del side["deps"]


INVALIDATION = os.path.join(here, "fixtures", "invalidation")


def invalidation(dumps, scenarios, expect, pending=None, emit=False):
    """invalidation.py over `dumps` ({file name: dump}) with the scenarios and the expected
    lines given as text, and the pending list's text if any; `emit` asks for --emit-pending."""
    with tempfile.TemporaryDirectory() as d:
        for name, dump in dumps.items():
            with open(os.path.join(d, name), "w") as f:
                json.dump(dump, f)
        sc, ex = os.path.join(d, "scenarios.txt"), os.path.join(d, "expected.txt")
        with open(sc, "w") as f:
            f.write(scenarios)
        with open(ex, "w") as f:
            f.write(expect)
        cmd = [sys.executable, os.path.join(here, "invalidation.py"), d, "--scenarios", sc, "--expect", ex]
        if pending is not None:
            pe = os.path.join(d, "pending.txt")
            with open(pe, "w") as f:
                f.write(pending)
            cmd += ["--pending", pe]
        if emit:
            cmd.append("--emit-pending")
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout


def module(dump, name):
    return next(m for m in dump["modules"] if m["module"] == name)


def invalidation_tests():
    """The invalidation comparator over recorded dumps (tests/analysis/fixtures/invalidation, runs
    of tests/invalidation.sh): they pass with their scenarios and expected lines, and fail with a
    difference beneath an active exception, a changed file owner, a product's owner changed on
    one side, a dropped source batch, a stale relation, a modified name's scope, a removed
    product, an error's message, line or multiplicity in a file both builds report, a run's options, a broken obligation, a frozen batch
    changed or an exception with nothing to explain."""
    base = {}
    for f in sorted(os.listdir(INVALIDATION)):
        if f.endswith(".json"):
            base[f] = json.load(open(os.path.join(INVALIDATION, f)))
    scenarios = open(os.path.join(INVALIDATION, "scenarios.txt")).read()
    expect = open(os.path.join(INVALIDATION, "expected.txt")).read()
    passed = failed = 0

    def check(what, change, want, expect_text=None, pending_text=None):
        nonlocal passed, failed
        dumps = copy.deepcopy(base)
        if change:
            change(dumps)
        code, out = invalidation(dumps, scenarios, expect if expect_text is None else expect_text, pending_text)
        if code == want:
            passed += 1
            return True
        failed += 1
        print("FAIL    invalidation: %s: invalidation.py exited %d\n%s" % (what, code, out))
        return False

    def teq(dumps, scenario):
        return dumps["%s.default.teq.json" % scenario]

    def owner_moved(dumps):
        o = module(teq(dumps, "result-type"), "a")["ownership"]["classes"]
        i = next(i for i, (s, c) in enumerate(o) if c == "rta.UserA")
        o[i] = ["a/NonUserA.scala", "rta.UserA"]

    def batch_dropped(dumps):
        module(teq(dumps, "result-type"), "a")["batches"].pop(1)

    def stale_relation(dumps):
        m = module(teq(dumps, "result-type"), "a")
        m["relations"]["classes"].append(["rta.NonUserA", "internal", "rta.Lib", "DependencyByInheritance"])

    def another_stale(dumps):
        files = module(teq(dumps, "inline-body"), "a")["reference"]["files"]
        f = next(f for f in files if f[0].startswith("iba/PlainUser"))
        f[1] = "differs"

    def compiled_non_user(dumps):
        module(teq(dumps, "result-type"), "a")["batches"][1]["sources"].append("a/NonUserA.scala")

    def product_moved(dumps):
        """A product attributed to another source of the file's project on teq's side, in the run's
        analysis and the fresh build's alike."""
        m = module(teq(dumps, "inline-body"), "a")
        for table in (m["ownership"]["products"], m["reference"]["ownership"]["products"]):
            for row in table:
                if row[2] == "a:iba/Caller$.class":
                    row[0] = "a/PlainUser.scala"
        for row in m["reference"]["files"]:
            if row[0] == "iba/Caller$.class":
                row[2] = "a/PlainUser.scala"

    def scope_changed(dumps):
        change = module(teq(dumps, "result-type"), "a")["cycles"][0]["changes"][0]
        change[2] = [[n, ["PatMatTarget"]] for n, _ in change[2]]

    def removed_product(dumps):
        module(teq(dumps, "result-type"), "a")["initial"]["removedProducts"].append("a:rta/Lib$.class")

    def matching_errors(dumps):
        """The same error in a/UserA.scala given by the run's batch and by the fresh build."""
        m = module(teq(dumps, "result-type"), "a")
        m["batches"][1]["errors"].append(["a/UserA.scala", 4, "type mismatch"])
        m["reference"]["errors"].append(["a/UserA.scala", 4, "type mismatch"])
        return m["reference"]["errors"]

    def error_message(dumps):
        matching_errors(dumps)[0][2] = "value f is not a member of rta.Lib"

    def error_line(dumps):
        matching_errors(dumps)[0][1] = 5

    def error_twice(dumps):
        errors = matching_errors(dumps)
        errors.append(list(errors[0]))

    def other_options(dumps):
        teq(dumps, "result-type")["options"]["transitiveStep"] = 4

    def no_dump(dumps):
        del dumps["result-type.default.teq.json"]

    def driver_failed(dumps):
        dumps["result-type.default.teq.json"] = {"scenario": "result-type", "variant": "default", "side": "teq", "error": "boom"}

    check("the recorded dumps", None, 0)
    check("a class's file owner changed", owner_moved, 1)
    check("a source batch dropped", batch_dropped, 1)
    check("a stale relation in the run's analysis", stale_relation, 1)
    check("another stale file beneath the inline-body exception", another_stale, 1)
    check("a non-user compiled again", compiled_non_user, 1)
    check("a side's dump missing", no_dump, 1)
    check("a product's owner changed on one side, its run and fresh build alike", product_moved, 1)
    check("a modified name's scope changed", scope_changed, 1)
    check("a removed product on one side", removed_product, 1)
    check("the same error in the run and the fresh build", matching_errors, 0)
    check("an error's message other in the fresh build, in the same file", error_message, 1)
    check("an error's line other in the fresh build, in the same file", error_line, 1)
    check("an error the fresh build gives twice and the run once", error_twice, 1)
    check("a run's options other than its variant's", other_options, 1)
    check("the driver's failure", driver_failed, 1)
    lines = expect.splitlines()
    diff_line = next(l for l in lines if l.startswith("inv-diff inline-body/default a teq stale"))
    check("the exception on the other side", None, 1, expect.replace(diff_line, diff_line.replace(" teq ", " scalac ")))
    check("the exception scoped to another cycle", None, 1, expect.replace(diff_line, diff_line.replace(" stale - ", " stale 2 ")))
    check("an exception with nothing to explain", None, 1, expect + "inv-diff result-type/default a teq batch 2 a/NonUserA.scala some-reason\n")
    batch_line = next(l for l in lines if l.startswith("inv-batch result-type/default a both 2"))
    check("a frozen batch changed", None, 1, expect.replace(batch_line, batch_line + ",a/NonUserA.scala"))
    check("a frozen batch missing", None, 1, expect.replace(batch_line + "\n", ""))

    # The pending list (tests/invalidation.sh --update): two of the target's lines taken away, so that the
    # recorded dumps fail on a batch of result-type and a difference of inline-body; --emit-pending lists exactly
    # those two failures with each key's dumps line, and that list is then held both ways. Each plant counts by
    # its kind: red must fail, green must pass.
    kinds = {"red": 0, "green": 0}
    continues_line = next(l for l in lines if l.startswith("inv-diff inline-body/default a teq continues 1 False"))
    target = expect.replace(batch_line + "\n", "").replace(continues_line + "\n", "")
    code, out = invalidation(copy.deepcopy(base), scenarios, target, emit=True)
    listed = [l for l in out.splitlines() if l.startswith("inv-pending ")]
    records = sorted(l for l in listed if " dumps " not in l)
    dumps_lines = [l.split() for l in listed if " dumps " in l]
    want_records = ["inv-pending inline-body/default diff a teq continues 1 False observed",
                    "inv-pending result-type/default batch a both 2 a/UserA.scala not-frozen"]
    targets = [l.split() for l in out.splitlines() if l.startswith("inv-pending-target ")]
    if code == 0 and records == want_records and sorted(d[1] for d in dumps_lines) == ["inline-body/default", "result-type/default"] \
            and all(len(h) == 64 for d in dumps_lines for h in d[3:]) and len(targets) == 1 and len(targets[0][1]) == 64:
        passed += 1
        kinds["green"] += 1
    else:
        failed += 1
        print("FAIL    invalidation: --emit-pending did not list exactly the two failures (exit %d)\n%s" % (code, out))
    pending = out

    def plant(kind, what, change, says, expect_text=target, pending_text=None):
        """A plant of its kind: green exits 0; red exits 1 with a line matching `says`, the plant's own
        failure, so that a red plant never passes on another's."""
        nonlocal passed, failed
        dumps = copy.deepcopy(base)
        if change:
            change(dumps)
        code, out = invalidation(dumps, scenarios, expect_text, pending if pending_text is None else pending_text)
        right = code == 0 if kind == "green" else code == 1 and re.search(says, out, re.M) is not None
        if right:
            passed += 1
            kinds[kind] += 1
        else:
            failed += 1
            print("FAIL    invalidation: %s plant: %s: invalidation.py exited %d\n%s" % (kind, what, code, out))

    def reorder(dumps):
        for name in list(dumps):
            dumps[name] = dict(reversed(list(dumps[name].items())))

    def note(side):
        def change(dumps):
            dumps["result-type.default.%s.json" % side]["note"] = "a field the comparison does not read"
        return change

    def other_batch(dumps):
        module(teq(dumps, "result-type"), "a")["batches"][1]["sources"] = ["a/NonUserA.scala"]

    result_dumps = next(l for l in pending.splitlines() if l.startswith("inv-pending result-type/default dumps "))
    plant("green", "the two failures listed, the dumps unchanged", None, None)
    plant("green", "the same dumps written in another key order", reorder, None)
    plant("red", "a listed failure the run no longer gives", None,
          r"^stale   inv-pending result-type/default batch b both 1 b/UserB\.scala not-frozen: no such failure now$",
          pending_text=pending + "inv-pending result-type/default batch b both 1 b/UserB.scala not-frozen\n")
    plant("red", "a new failure of a listed key, unlisted", None,
          r"^FAIL    result-type/default batch a both 1: a/Lib\.scala is not frozen$",
          expect_text=target.replace("inv-batch result-type/default a both 1 a/Lib.scala\n", ""))
    plant("red", "a listed key's teq dump changed where the comparison does not read", note("teq"),
          r"^FAIL    result-type/default: listed key's observation changed: teq's dump digests ")
    plant("red", "a listed key's scalac dump changed where the comparison does not read", note("scalac"),
          r"^FAIL    result-type/default: listed key's observation changed: scalac's dump digests ")
    plant("red", "a listed failure turned into another", other_batch,
          r"^stale   inv-pending result-type/default batch a both 2 a/UserA\.scala not-frozen: no such failure now$")
    plant("red", "a pending line of no scenario", None,
          r"^stale   inv-pending nowhere/default: no scenario nowhere/default$",
          pending_text=pending + "inv-pending nowhere/default batch a both 1 a/X.scala not-frozen\n")
    plant("red", "a pending line of the wrong width", None,
          r"^FAIL    pending list: inv-pending result-type/default batch a both 2: not an inv-pending line of its kind's width$",
          pending_text=pending + "inv-pending result-type/default batch a both 2\n")
    def both_sides(dumps):
        note("teq")(dumps)
        note("scalac")(dumps)

    plant("red", "a listed key's two sides' dumps both moved, failing as the list says", both_sides,
          r"(?s)^FAIL    result-type/default: listed key's observation changed: scalac's .*^FAIL    result-type/default: "
          r"listed key's observation changed: teq's ")
    plant("red", "the target changed and the list kept (generated against another expected.txt)", None,
          r"^FAIL    pending list: generated against another target ",
          expect_text=target + "inv-diff inline-body/default a teq continues 2 True a-reason-not-there\n")
    plant("red", "a list with no target line", None, r"^FAIL    pending list: no inv-pending-target line",
          pending_text="\n".join(l for l in pending.splitlines() if not l.startswith("inv-pending-target ")) + "\n")
    plant("red", "a listed key without its dumps line", None,
          r"^FAIL    result-type/default: listed records and no dumps line$", pending_text=pending.replace(result_dumps + "\n", ""))
    return passed, failed, kinds


def pending_tests(scalac, teq):
    """Run analysis.sh on the recorded basic dumps supplied by a stand-in for sbt."""
    passed = failed = 0
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        analysis = root / "tests/analysis"
        case = analysis / "cases/basic_a"
        case.mkdir(parents=True)
        (root / "integrations/sbt/analysis").mkdir(parents=True)
        suite = root / "tests/analysis.sh"
        shutil.copy(Path(here).parent / "analysis.sh", suite)
        # the pieces helper the suite refuses to run without, and its dealer
        (root / "tests/support").mkdir(parents=True)
        for helper in ("pieces.sh", "pieces.py", "piece-weights.txt"):
            shutil.copy(Path(here).parent / "support" / helper, root / "tests/support" / helper)
        shutil.copy(Path(here) / "compare.py", analysis)
        (analysis / "compare_test.py").touch()
        expected = analysis / "expected.txt"
        expected.write_text("exact basic_a\n")
        sbt = root / "sbt"
        sbt.write_text('#!/bin/sh\ndir=target/out/jvm/scala-3.8.4/basic_a/analysis\n'
                       'mkdir -p "$dir" && cp "$ANALYSIS_CASES"/* "$dir/"\n')
        sbt.chmod(0o755)
        # a run of its own: none of the outer run's pieces (its stamps, its summary, a dry or stamps-only piece)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PIECES_")}
        env["PATH"] = d + os.pathsep + os.environ["PATH"]
        (case / "scalac.json").write_text(json.dumps(scalac))

        def check(what, options, want, message, records):
            nonlocal passed, failed
            r = subprocess.run(["bash", suite, *options, "basic_a"], env=env, capture_output=True, text=True, timeout=60)
            actual = {line for line in pending.read_text().splitlines() if line and not line.startswith("#")}
            if r.returncode == want and message in r.stdout and actual == records:
                passed += 1
            else:
                failed += 1
                print("FAIL    %s: analysis.sh exited %d\n%s%s\npending: %s" % (what, r.returncode, r.stdout, r.stderr, sorted(actual)))

        pending = analysis / "pending.txt"
        first = "basic_a ma.Util twice pending"
        second = "basic_a ma.Rect <products> pending"
        pending.write_text(first + "\n")
        changed = copy.deepcopy(teq)
        drop_declaration(changed)
        drop_product(changed)
        dump = case / "teq.json"
        dump.write_text(json.dumps(changed))
        check("one more difference", [], 1, "ma.Rect: <products>", {first})
        check("update refuses the addition", ["--update"], 1, second, {first})
        check("update records the addition", ["--update", "--add-new"], 0, "records added 1", {first, second})
        check("the listed differences remain", [], 0, "0 failed", {first, second})
        changed = copy.deepcopy(teq)
        drop_declaration(changed)
        dump.write_text(json.dumps(changed))
        check("one fewer difference", [], 1, "stale   ma.Rect <products> pending", {first, second})
        check("update removes the mended record", ["--update"], 0, "records removed 1, records added 0", {first})
        dump.unlink()
        (case / "teq-error.txt").write_text("build failed")
        missing = "basic_a (no-analysis) - pending"
        check("one more project without analysis", ["--update"], 1, missing, set())
        check("record the missing analysis", ["--update", "--add-new"], 0, "records added 1", {missing})
        check("the listed project still has no analysis", [], 0, "0 failed", {missing})
        dump.write_text(json.dumps(teq))
        check("the listed project now has dumps", [], 1, "stale   (no-analysis) - pending", {missing})
        check("remove the stale no-analysis record", ["--update"], 0, "records removed 1, records added 0", set())

        changed = copy.deepcopy(teq)
        library, representative = deps(scalac, "relations")["libraryClasses"][0]
        change_library_class(changed)
        dump.write_text(json.dumps(changed))
        rel = f"(relation) libraryClasses {library} pending"
        records = {f"basic_a {rel} scalac {representative}", f"basic_a {rel} teq scala.Zzz"}
        check("record both representatives", ["--update", "--add-new"], 0, "records added 2", records)
        check("both representatives still differ", [], 0, "0 failed", records)
        deps(changed, "relations")["libraryClasses"][0][1] = "scala.Int"
        dump.write_text(json.dumps(changed))
        check("a different representative", [], 1, "only teq: scala.Int", records)
        changed = copy.deepcopy(teq)
        drop_binary_dependency(changed)
        change_library_class(changed)
        dump.write_text(json.dumps(changed))
        missing_binary = deps(scalac, "binaryDependency")[0]
        entry, binary, cls, src, ctx = missing_binary
        dependency = f"basic_a binaryDependency {cls} {binary} pending scalac {entry},{src},{ctx}"
        assert entry == library
        kept = {dependency, f"basic_a {rel} teq scala.Zzz"}
        check("a tuple now explains one representative", ["--update", "--add-new"], 0,
              "records removed 1, records added 1", kept)
        check("the tuple and the other representative", [], 0, "0 failed", kept)
        dump.write_text(json.dumps(teq))
        check("a representative no longer differs", [], 1, f"stale   {rel} teq scala.Zzz", kept)

        mapping = "ma.Util twice some-mapping"
        expected.write_text(f"basic_a {mapping}\n")
        stale = f"(stale-mapping) {mapping} pending"
        records = {f"basic_a {stale}"}
        check("record the stale mapping", ["--update", "--add-new"], 0, "records removed 2, records added 1", records)
        check("the mapping is still stale", [], 0, "0 failed", records)
        changed = copy.deepcopy(teq)
        drop_declaration(changed)
        dump.write_text(json.dumps(changed))
        check("the mapping explains a difference again", [], 1, f"stale   {stale}", records)
        dump.write_text(json.dumps(teq))
        expected.write_text("")
        check("the mapping has left expected.txt", [], 1, f"stale   {stale}", records)
        changed = copy.deepcopy(teq)
        bump("apiHash")(changed)
        dump.write_text(json.dumps(changed))
        check("an unexplained hash stops regeneration", ["--update", "--add-new"], 1, "<apiHash>", records)
    return passed, failed


def main():
    scalac = json.load(open(os.path.join(here, "fixtures", "basic_a.scalac.json")))
    teq = json.load(open(os.path.join(here, "fixtures", "basic_a.teq.json")))
    diamond = json.load(open(os.path.join(here, "fixtures", "diamond2_a.scalac.json")))
    sealed = json.load(open(os.path.join(here, "fixtures", "sealed_b.scalac.json")))
    passed = failed = 0
    for (a, b, case) in ((scalac, teq, "basic_a"), (diamond, diamond, "diamond2_a"), (sealed, sealed, "sealed_b")):
        code, out = compare(a, b, case)
        if code == 0:
            passed += 1
        else:
            failed += 1
            print("FAIL    the recorded dumps of %s do not compare equal:\n%s" % (case, out))
    dep_changes = [
        ("a used name taken away", drop_used_name, diamond, "diamond2_a"),
        ("a used name added", add_used_name, diamond, "diamond2_a"),
        ("a used name's PatMatTarget scope taken away", narrow_scopes, sealed, "sealed_b"),
        ("a class dependency taken away", drop_class_dependency, diamond, "diamond2_a"),
        ("a class dependency added", add_class_dependency, diamond, "diamond2_a"),
        ("a class dependency's context changed", change_context, diamond, "diamond2_a"),
        ("a binary dependency taken away", drop_binary_dependency, diamond, "diamond2_a"),
        ("a binary dependency added", add_binary_dependency, diamond, "diamond2_a"),
        ("a binary dependency moved to another class of its file", move_binary_dependency, diamond, "diamond2_a"),
        ("a jar's class other than zinc's kept one taken away", drop_non_representative, diamond, "diamond2_a"),
        ("a stored class dependency taken away", drop_stored_class_relation, diamond, "diamond2_a"),
        ("a library's kept class changed", change_library_class, diamond, "diamond2_a"),
        ("the dependencies taken away", drop_dependencies, diamond, "diamond2_a"),
    ]
    for what, change, base, case in dep_changes:
        changed = copy.deepcopy(base)
        change(changed)
        code, out = compare(base, changed, case)
        if code == 1:
            passed += 1
        else:
            failed += 1
            print("FAIL    %s: compare.py passed it\n%s" % (what, out))
    # A class dependency one side adds with the relation zinc stores from it: a mapping of the
    # tuple explains both, and the same mapping with nothing to explain is stale.
    added = copy.deepcopy(diamond)
    add_class_dependency(added)
    deps(added, "relations")["classes"].append(["d2a.Circle", "internal", "d2a.Rect", "DependencyByMemberRef"])
    mapping = "diamond2_a classDependency d2a.Circle d2a.Rect some-mapping teq DependencyByMemberRef\n"
    # A binary dependency teq lacks, mapped, and the same tuple otherwise wrong beneath the
    # mapping: with another artifact, another context, or on the other side.
    first = deps(diamond, "binaryDependency")[0]
    entry, binary, cls, source, ctx = first
    dropped = copy.deepcopy(diamond)
    deps(dropped, "binaryDependency").pop(0)
    binary_mapping = "diamond2_a binaryDependency %s %s some-mapping scalac %s,%s,%s\n" % (cls, binary, entry, source, ctx)
    wrong_entry = copy.deepcopy(diamond)
    deps(wrong_entry, "binaryDependency")[0][0] = "jar:another"
    wrong_context = copy.deepcopy(diamond)
    deps(wrong_context, "binaryDependency")[0][4] = "DependencyByInheritance"
    # A used name with its scopes, mapped, and the scopes changed beneath the mapping.
    named = next(t for t in deps(sealed, "usedName") if "PatMatTarget" in t[2])
    without = copy.deepcopy(sealed)
    deps(without, "usedName").remove(named)
    name_mapping = "sealed_b usedName %s %s some-mapping scalac %s\n" % (named[0], named[1], ",".join(named[2]))
    # A tuple teq alone has, mapped, with the relation zinc stores from it on scalac's side.
    name_teq = copy.deepcopy(diamond)
    deps(name_teq, "usedName").append(["d2a.Circle", "reviewName", ["Default"]])
    name_scalac = copy.deepcopy(diamond)
    deps(name_scalac, "relations")["names"].append(["d2a.Circle", "reviewName", ["Default"]])
    name_teq_mapping = "diamond2_a usedName d2a.Circle reviewName some-mapping teq Default\n"
    class_teq = copy.deepcopy(diamond)
    add_class_dependency(class_teq)
    class_scalac = copy.deepcopy(diamond)
    deps(class_scalac, "relations")["classes"].append(["d2a.Circle", "internal", "d2a.Rect", "DependencyByMemberRef"])
    narrowed = copy.deepcopy(sealed)
    next(t for t in deps(narrowed, "usedName") if t[0] == named[0] and t[1] == named[1] and "PatMatTarget" in t[2])[2] = ["PatMatTarget"]
    for what, base, teq_side, case, expect, want in (
        ("a mapped class dependency and its relation", diamond, added, "diamond2_a", mapping, 0),
        ("a mapped class dependency's relation unmapped", diamond, added, "diamond2_a", "", 1),
        ("a dependency mapping with nothing to explain", diamond, diamond, "diamond2_a", mapping, 1),
        ("a dependency mapping without its side and fields", diamond, added, "diamond2_a", "diamond2_a classDependency d2a.Circle d2a.Rect some-mapping\n", 1),
        ("a mapped class dependency on the other side", added, diamond, "diamond2_a", mapping, 1),
        ("a mapped binary dependency teq lacks", diamond, dropped, "diamond2_a", binary_mapping, 0),
        ("a mapped binary dependency with another artifact", diamond, wrong_entry, "diamond2_a", binary_mapping, 1),
        ("a mapped binary dependency with another context", diamond, wrong_context, "diamond2_a", binary_mapping, 1),
        ("a mapped used name teq lacks", sealed, without, "sealed_b", name_mapping, 0),
        ("a mapped used name with other scopes", sealed, narrowed, "sealed_b", name_mapping, 1),
        ("a mapped teq-only used name with its relation on scalac's side", name_scalac, name_teq, "diamond2_a", name_teq_mapping, 1),
        ("a mapped teq-only class dependency with its relation on scalac's side", class_scalac, class_teq, "diamond2_a", mapping, 1),
    ):
        code, out = compare(base, teq_side, case, expect)
        if code == want:
            passed += 1
        else:
            failed += 1
            print("FAIL    %s: compare.py exited %d\n%s" % (what, code, out))
    changes = [
        ("a companion object taken away", drop_companion),
        ("apiHash changed", bump("apiHash")),
        ("extraHash changed", bump("extraHash")),
        ("a class's hashes taken away", drop_hashes_of),
        ("every hash taken away", drop_all_hashes),
        ("a class's name hashes taken away", drop_name_hashes),
        ("a name hash changed", change_name_hash),
        ("a product taken away", drop_product),
        ("a product of a class named nowhere else", add_ghost_product),
        ("a declaration taken away", drop_declaration),
        ("a class's source changed", move_file),
    ]
    for what, change in changes:
        changed = copy.deepcopy(teq)
        change(changed)
        code, out = compare(scalac, changed)
        if code == 1:
            passed += 1
        else:
            failed += 1
            print("FAIL    %s: compare.py passed it\n%s" % (what, out))
    p, f = pending_tests(scalac, teq)
    passed += p
    failed += f
    p, f, kinds = invalidation_tests()
    passed += p
    failed += f
    print("compare_test: %d passed, %d failed; the pending list's plants: red %d, green %d" % (passed, failed, kinds["red"], kinds["green"]))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
