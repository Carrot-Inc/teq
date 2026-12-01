"""Fail-closed plants through the table's readers, comparison and protocol entry points."""
from collections import Counter
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
from unittest.mock import patch


def selftest(run, teq, records, scratch):
    counts = Counter()

    def expect(kind, condition, label):
        if not condition:
            raise run.Harness(f"self-test: {label}")
        counts[kind] += 1

    def refused(kind, label, f, *args):
        try:
            f(*args)
        except run.Harness:
            counts[kind] += 1
            return
        raise run.Harness(f"self-test: {label} passed")

    path = scratch / "records"
    rows = list(records.values())

    def read(rows, header=run.HEADER):
        path.write_text("\n".join([header, *(json.dumps(r) for r in rows)]) + "\n")
        return run.read_records(path)

    refused("record", "missing record", read, rows[1:])
    path.write_text(run.HEADER + "\n{")
    refused("record", "malformed record", run.read_records, path)
    refused("record", "missing header", read, rows, "")
    refused("record", "inexact header", read, rows, run.HEADER + " ")
    refused("record", "duplicate record", read, rows + rows[:1])
    refused("record", "unknown record", read, rows + [dict(rows[0], case="elsewhere")])
    for code, diag in [(0, rows[0]["comparable"]), (1, None)]:
        refused("record", "inconsistent scalac refusal", read, [dict(rows[0], exit=code, comparable=diag), *rows[1:]])
    refused("record", "a record without its inputs' digest", read, [{k: v for k, v in rows[0].items() if k != "inputs"}, *rows[1:]])
    # The same cell, its program's source changed, its scalac record kept: the run refuses before it judges.
    with patch.object(run, "edit_a", lambda src: (src / "A.scala").write_text("object A { val x: Int = 2 }\n")):
        refused("record", "a scalac record kept for a changed program", run.verify_records, records, scratch / "changed")
    # The same case, the library's rewrite after javac changed, its scalac record kept: refused the same way.
    with patch.object(run, "RACY_REWRITE", ("()I", "()J")):
        refused("record", "a scalac record kept for a changed library rewrite", run.verify_records, records, scratch / "rewrite")

    cell = "deleted-plain/js"
    known = run.read_known(run.HERE / "known.tsv", records)
    diag = {"severity": "error", "message": "wrong value"}
    answer = {"ok": False, "diagnostics": [diag]}
    want = records["missing"]["comparable"]
    wrong = run.compare_answer(answer, scratch, want)
    expect("diagnostic", wrong == "diagnostic" and run.problem(cell, known[cell]._replace(kind=wrong), {}),
           "unlisted wrong diagnostic")
    diag["message"] = want[4][0]
    kind = run.compare_answer(answer, scratch, want)
    expect("listing", kind is None and run.problem(cell, known[cell]._replace(kind=kind), known), "listed equal cell")
    answer["ok"] = True
    expect("diagnostic", run.compare_answer(answer, scratch, want) == "diagnostic", "accepted with an error")
    expect("diagnostic", run.compare_answer({"ok": False, "diagnostics": []}, scratch, want) == "diagnostic",
           "refusal without its diagnostic")
    with patch.object(run, "run_program", side_effect=[(0, "wrong"), (0, "right")]):
        got = run.difference(teq, "unchanged/js", scratch, records)
        expect("run", got.kind == "run" and run.problem("unchanged/js", got, known), "unlisted wrong run")

    listed = scratch / "list"
    listed.write_text(run.render_known({cell: known[cell]}))
    changed = [dict(r, comparable=["error", None, 0, 0, ["other error"]]) if r["case"] == "missing" else r
               for r in rows]
    refused("listing", "changed listed record", run.read_known, listed, read(changed))
    changed = [dict(r, comparable=["error", None, 0, 0, ["other error"]]) if r["case"] == "dir-dependent" else r
               for r in rows]
    got = run.difference(teq, "dir-dependent/js", scratch, read(changed))
    expect("diagnostic", got.kind == "diagnostic" and run.problem("dir-dependent/js", got, known), "changed unlisted record")
    for line in (cell, "\t".join((cell, "bogus", known[cell].judge, known[cell].resident))):
        listed.write_text(line + "\n")
        refused("listing", "missing or unknown kind", run.read_known, listed, records)

    for result in (subprocess.TimeoutExpired("teq", run.BOUND), subprocess.CompletedProcess([], 101, b"", b"panic")):
        kwargs = {"side_effect": result} if isinstance(result, Exception) else {"return_value": result}
        with patch("subprocess.run", **kwargs):
            refused("fresh", "abnormal fresh process", run.fresh, teq, "js", [], [], scratch, run.Observation(scratch))

    for code, errors in [(0, [diag]), (1, [])]:
        def inconsistent(args, **kw):
            Path(args[-1]).write_text("".join(json.dumps(d) + "\n" for d in errors))
            return subprocess.CompletedProcess(args, code, b"", b"")
        with patch("subprocess.run", side_effect=inconsistent):
            refused("fresh", "inconsistent fresh refusal", run.fresh, teq, "js", [], [], scratch, run.Observation(scratch))

    fresh_plant(run, teq, records, scratch, expect)
    protocol_plants(run, cell, records, known, scratch, expect)
    option_plants(run, teq, records, scratch, expect)
    admission_plants(run, teq, records, scratch, expect)
    racy_plant(run, teq, records, scratch, expect)
    output_plants(run, teq, records, known, scratch, expect)
    print("watch-unchanged self-test: " + ", ".join(f"{k} {counts[k]}" for k in sorted(counts)), flush=True)


def fresh_plant(run, teq, records, scratch, expect):
    w = scratch / "w"
    lib = w / "src/Lib.scala"
    fresh = run.fresh
    original = []

    @contextmanager
    def edited():
        source = lib.read_text()
        try:
            lib.write_text(source.replace("= 1", "= 2"))
            yield
        finally:
            lib.write_text(source)

    class Edited(run.Session):
        def send(self, command):
            answer = super().send(command)
            original.append(run.run_program(w, "js", []))
            with edited():
                p = run.call([teq, "compiler", "build", lib.parent, "-o", w / "out.js"], cwd=w)
                if p.returncode:
                    raise run.Harness("edited program did not build")
            return answer

    def edited_fresh(*args, **kwargs):
        with edited():
            return fresh(*args, **kwargs)

    with patch.object(run, "Session", Edited), patch.object(run, "fresh", edited_fresh):
        got = run.difference(teq, "unchanged/js", scratch, records)
    expect("fresh", got.kind is None and len(original) == 1 and original[0] != run.run_program(w, "js", []), "equal edited builds")
    print("matching edited programs: unchanged/js equal GREEN")


def protocol_plants(run, cell, records, known, scratch, expect):
    wrapper = scratch / "plant"

    def observe(script):
        if script is None:
            wrapper.unlink()
        else:
            wrapper.write_text("#!/bin/sh\necho '{\"ok\":true}'\nread command\n" + script + "\n")
            wrapper.chmod(0o755)
        with patch.object(run, "BOUND", 0.2):
            return run.difference(str(wrapper), cell, scratch, records)

    scripts = {"panic": """echo "thread 'main' panicked at test" >&2; exit 101""",
               "signal": "kill -TERM $$", "timeout": "exec 1>&-; read command", "ended": "exit 101",
               "silence": "read command", "missing-binary": None}
    pending = {}
    for kind, script in scripts.items():
        got = observe(script)
        pending[kind] = {cell: got}
        expect(kind, got.kind == kind and run.problem(cell, got, known) and not run.problem(cell, got, pending[kind]),
               f"listed cell with {kind}")

    for script, listed, kind, label in [
        ("exit 124", "timeout", "ended", "exit 124"),
        ("""echo "thread 'worker' panicked at test" >&2; exit 101""", "ended", "panic", "worker panic"),
    ]:
        got = observe(script)
        issue = run.problem(cell, got, pending[listed])
        expect(kind, got.kind == kind and issue, label)
        print(f"{label}: {issue} RED")
    got = observe("exit 124")
    expect("ended", run.problem(cell, got, pending["ended"]), "ended with a different exit status")


def option_plants(run, teq, records, scratch, expect):
    wrapper = scratch / "option-plant"
    wrapper.write_text('''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys

args = sys.argv[1:]
command, drop = json.loads(os.environ["WATCH_OPTIONS"])
resident = command != ["compiler", "build"] or os.environ["WATCH_PRODUCT_DIR"] in args
if args[:len(command)] == command and resident:
    for i in range(len(args)):
        if args[i:i + len(drop)] == drop:
            del args[i:i + len(drop)]
            Path(os.environ["WATCH_HIT"]).touch()
            break
real = Path(os.environ["WATCH_REAL_TEQ"])
with real.open("rb") as binary:
    if not real.is_absolute() or real.samefile(__file__) or binary.read(2) == b"#!":
        sys.exit("expected the absolute path of the compiler binary")
os.execv(real, [str(real), *args])
''')
    wrapper.chmod(0o755)
    w = scratch / "w"
    watch = ["compiler", "watch"]
    build = ["compiler", "build"]
    for leg, command, drop in [
        ("js", watch, ["-o", str(w / "out.js")]), ("split", watch, ["--split", str(w / "out")]),
        ("check", watch, ["--check"]),
        ("daemon", ["--export"], ["compile", "app"]), ("lsp", ["lsp"], ["lsp"]),
        *((leg, watch, ["--target", "jvm"]) for leg in ("jvm1", "jvm8")),
        *((leg, build, ["--target", "jvm"]) for leg in ("products1", "products8")),
        *((leg, build, ["--products", str(w / "out")]) for leg in ("products1", "products8")),
        *((leg, watch if leg.startswith("jvm") else build, ["--threads", leg[-1]])
          for leg in ("jvm1", "jvm8", "products1", "products8")),
    ]:
        cell = f"unchanged/{leg}"
        hit = scratch / "hit"
        hit.unlink(missing_ok=True)
        with patch.dict(os.environ, WATCH_REAL_TEQ=teq, WATCH_OPTIONS=json.dumps([command, drop]),
                        WATCH_HIT=str(hit), WATCH_PRODUCT_DIR=str(w / "out")):
            try:
                got = run.difference(str(wrapper), cell, scratch, records)
                issue = run.problem(cell, got, {})
            except run.Harness as e:
                issue = str(e)
        option = " ".join(drop) if drop[0] in ("--target", "--threads") else drop[0]
        expect("option", hit.exists() and (issue or drop[0] == "--threads"), f"{cell} dropping {option}: {issue}")
        print(f"{cell}: dropped {option}: {'RED' if issue else 'NOT YET HELD'}")


def racy_plant(run, teq, records, scratch, expect):
    cell = "racy-semantic/check"
    rewrite = run.change_classpath

    jar = scratch / "w/lib.jar"
    stamps = []

    class Capture(run.Session):
        def __init__(self, *args):
            stamps.append(run.jar_stamp(jar))
            super().__init__(*args)

        def send(self, command):
            stamps.append(run.jar_stamp(jar))
            return super().send(command)

    with patch.object(run, "Session", Capture):
        run.difference(teq, cell, scratch, records)
    expect("racy", len(stamps) == 2 and stamps[0][:3] == stamps[1][:3], "jar stamps at the two requests")

    def drift(w, change, initial, replacement):
        rewrite(w, change, initial, replacement)
        jar = w / "lib.jar"
        os.utime(jar, ns=(initial[1], initial[1] + 1_000_000_000))

    with patch.object(run, "change_classpath", drift):
        try:
            run.difference(teq, cell, scratch, records)
        except run.Harness as e:
            expect("racy", str(e) == f"{cell}: cannot make its state here: mtime differs between requests", str(e))
            print(f"{e} RED")
            return
    raise run.Harness("self-test: different jar mtime passed")


def output_plants(run, teq, records, known, scratch, expect):
    targets = {"deleted-plain/js", "mtime-restored/js"}

    class Corrupt(run.Session):
        def send(self, command):
            answer = super().send(command)
            (scratch / "w/out.js").write_text('throw new Error("planted bad output");\n')
            return answer

    with patch.object(run, "Session", Corrupt):
        for cell in sorted(targets):
            got = run.difference(teq, cell, scratch, records)
            issue = run.problem(cell, got, known)
            expect("observation", got.kind == known[cell].kind and issue, cell)
            print(f"observation: {issue} RED")

    class CorruptEach(run.Session):
        def answer(self, remaining=None):
            answer = super().answer(remaining)
            (scratch / "w/out.js").write_text('throw new Error("planted bad output");\n')
            return answer

    # The admission cells, of several requests, hold each request's outputs too.
    with patch.object(run, "Session", CorruptEach):
        for cell in ["product-collision-edit/js"]:
            issue = run.problem(cell, run.difference(teq, cell, scratch, records), known)
            expect("observation", issue, f"{cell}: planted output passed")
            print(f"observation: {issue} RED")

    cell = "deleted-plain/js"
    details = {"file": "src/Lib.scala", "line": 2, "col": 3, "message": "another error",
               "source": "  def value = 1", "caret": "  ^^^"}

    class TwoErrors(run.Session):
        def send(self, command):
            super().send(command)
            return {"ok": False, "errors": [{"message": "first error"}, dict(details)]}

    with patch.object(run, "Session", TwoErrors):
        pending = {cell: run.difference(teq, cell, scratch, records)}
        for field, value in details.copy().items():
            changed = value + 1 if isinstance(value, int) else value + "!"
            with patch.dict(details, {field: changed}):
                got = run.difference(teq, cell, scratch, records)
            expect("observation", got.kind == pending[cell].kind == "diagnostic" and run.problem(cell, got, pending),
                   f"second error's {field}")

    observe = run.observe

    def corrupt(teq, cell, scratch, records, observation):
        if cell in targets:
            with patch.object(run, "Session", Corrupt):
                return observe(teq, cell, scratch, records, observation)
        return observe(teq, cell, scratch, records, observation)

    with patch.object(run, "observe", corrupt):
        _, issues, _ = run.table(teq, scratch, records, known)
        expect("listed-table", {i.split(":")[0] for i in issues} == targets, f"listed table: {issues}")
        print(f"listed table: {'; '.join(issues)} RED")

    outputs = run.outputs
    commented = set()

    def comment(w, target):
        files = outputs(w, target)
        for name in files:
            # One comment line, however often a cell reads its outputs.
            if name.endswith((".js", ".mjs")) and not files[name].startswith(b"// comment\n"):
                path = w / name if target == "js" else w / "out" / name
                path.write_bytes(b"// comment\n" + files[name])
                commented.add(w.name)
        return outputs(w, target)

    with patch.object(run, "outputs", comment):
        results, issues, _ = run.table(teq, scratch, records, known)
        expect("shared-js", commented == {"w", "fresh"} and not issues
               and run.render_known(results) == (run.HERE / "known.tsv").read_text(),
               f"shared JavaScript comment: {issues}")
        print(f"shared JavaScript comment: {len(results)} verdicts and {len(known)} listed lines unchanged GREEN")


def admission_plants(run, teq, records, scratch, expect):
    wrapper = scratch / "admission-plant"
    wrapper.write_text('''#!/usr/bin/env python3
import json
import os
from pathlib import Path
import subprocess
import sys

real = Path(os.environ["WATCH_REAL_TEQ"])
assert real.is_absolute() and not real.samefile(__file__)
args = [str(real), *sys.argv[1:]]
if args[1:3] != ["compiler", "watch"]:
    os.execv(real, args)
plant = os.environ["WATCH_ADMISSION_PLANT"]
if plant != "answer":
    os.environ["TEQ_PLANT_ADMIT"] = plant
    os.execv(real, args)
with subprocess.Popen(args, stdout=subprocess.PIPE) as child:
    for line in child.stdout:
        answer = json.loads(line)
        if answer.get("ok") is False:
            answer["ok"] = True
            Path(os.environ["WATCH_HIT"]).touch()
        print(json.dumps(answer), flush=True)
    sys.exit(child.wait())
''')
    wrapper.chmod(0o755)
    hit = scratch / "changed-answer"
    # full-build: the session keeps a refused build's state, so the repair is refused where a fresh build accepts.
    for plant, cell, want in [("entry", "no-entry/js", "accepted"), ("java", "java-default/split", "accepted"),
                              ("collision", "product-collision/js", "accepted"), ("answer", "dir-dependent/js", "diagnostic"),
                              ("full-build", "java-default-edit/js", "refused")]:
        with patch.dict(os.environ, WATCH_REAL_TEQ=teq, WATCH_ADMISSION_PLANT=plant, WATCH_HIT=str(hit)):
            got = run.difference(str(wrapper), cell, scratch, records)
        issue = run.problem(cell, got, {})
        expect("admission", got.kind == want and issue and (plant != "answer" or hit.exists()), f"{plant}: {issue or got.kind}")
        print(f"plant {plant}: {issue} RED", flush=True)
