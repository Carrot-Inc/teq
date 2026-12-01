#!/usr/bin/env python3
"""Exercise resident compiler requests against a fresh build and scalac 3.8.4.

run.sh runs the plants and the table. run.sh --record renders both baselines.
known.tsv holds sorted cell, first difference, judge SHA-256 and resident SHA-256.
The judge is the scalac record for a refusal, otherwise the normalised fresh build.
Output files contribute their names and equality to the fresh files.

js holds -o, split holds --split, and check holds --check.
jvm1 and jvm8 hold --target jvm. --threads 1/8 NOT YET HELD: the watch answer gives no worker count.
products1 and products8 hold --target jvm and --products. --threads 1/8 NOT YET HELD: the products give no worker count.

outputs covers file membership or bytes, run covers exit status or stdout when the
files match. accepted and refused are opposite answers from the judge. diagnostic
means a missing, inconsistent or different first error. The admission cells compare
every error with its source and caret. A refused edit preserves the last output,
and removing the refusal restores a fresh build's bytes and run. A live session can be
silent (silence) or exceed a process deadline (timeout). EOF or an unexpected exit
is ended, except for a Rust panic signature with exit 101 (panic) or death by
signal (signal). A resident executable that cannot be found is missing-binary.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from typing import NamedTuple
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests/board"))
from dotty import comparable  # noqa: E402
from watch_protocol import Difference, Harness, LanguageServer, Session, exit_kind

BOUND = 120  # seconds for any one process or answer
SCALA = "3.8.4"
HEADER = json.dumps({"scala": SCALA})
TARGETS = {
    "js": lambda w: ["-o", str(w / "out.js")],
    "split": lambda w: ["--split", str(w / "out")],
    "jvm1": lambda w: ["--target", "jvm", "--threads", "1", "-o", str(w / "out")],
    "jvm8": lambda w: ["--target", "jvm", "--threads", "8", "-o", str(w / "out")],
}
# "unchanged" is the control: a second build with nothing changed, equal to a fresh build on every target.
SOURCE_CHANGES = ["unchanged", "mtime-restored", "deleted-named", "deleted-plain", "unreadable",
                  "dir-dependent", "dir-independent"]
OUTPUT_CHANGES = {"js": "output-js", "split": "output-split", "jvm1": "output-class", "jvm8": "output-class"}
JAR_CHANGES = ["jar-republished", "jar-in-place", "jar-racy-inside", "jar-racy-before"]
CLASS_CHANGES = {"class-dir", "manifest-dir", "racy-semantic"}
REFUSALS = {"deleted-named": "missing", "deleted-plain": "missing", "unreadable": "unreadable",
            "racy-semantic": "racy-semantic", "class-dir": "class-dir",
            "export-restored": "class-dir", "export-new": "class-dir", "manifest-dir": "manifest-dir",
            "dir-dependent": "dir-dependent", "named-request": "named-request"}

ADMISSION = ("no-entry", "java-default", "product-collision")

KINDS = {"outputs", "run", "accepted", "refused", "diagnostic", "silence", "ended",
         "timeout", "panic", "signal", "missing-binary"}


def cells():
    out = []
    for t in TARGETS:
        out += [f"{c}/{t}" for c in SOURCE_CHANGES]
        out.append(f"{OUTPUT_CHANGES[t]}/{t}")
        if t.startswith("jvm"):
            out += [f"{c}/{t}" for c in JAR_CHANGES]
        if t in ("js", "split"):
            out += [f"{row}{edit}/{t}" for row in ADMISSION for edit in ("", "-edit")]
        out.append(f"deleted-output/{t}")
        if t != "js":
            out.append(f"empty-output-dir/{t}")
        if t.startswith("jvm"):
            out.append(f"removed-class/{t}")
    return out + ["unchanged/daemon", "class-dir/daemon", "export-restored/daemon",
                  "unchanged/lsp", "export-restored/lsp", "export-new/lsp", "unchanged/check", "named-request/check", "racy-semantic/check", "class-dir/check",
                  "manifest-dir/check", "root-module/split", "scala2-alias/jvm1",
                  "unchanged/products1", "overwritten/products1", "unchanged/products8", "overwritten/products8"]


def call(args, resident=False, **kw):
    try:
        return subprocess.run(args, capture_output=True, timeout=BOUND, stdin=subprocess.DEVNULL, **kw)
    except subprocess.TimeoutExpired as e:
        if resident:
            raise Difference("timeout") from e
        raise Harness(f"{args[0]} timed out after {BOUND} s") from e
    except OSError as e:
        if resident and isinstance(e, FileNotFoundError):
            raise Difference("missing-binary") from e
        raise Harness(f"{args[0]}: {e}") from e


def scalac_library_jar():
    jar = Path(os.environ["SL"]).resolve(strict=True)
    return str(jar)


def write_program(src, change):
    src.mkdir(parents=True)
    if change in ("dir-independent", "no-entry"):
        (src / "Keep.scala").write_text("class Keep\n")
        (src / "Gone.scala").write_text("class Gone\n")
        if change == "dir-independent":
            (src / "Main.scala").write_text('@main def main(): Unit = println("keep")\n')
    elif change in CLASS_CHANGES:
        (src / "Use.scala").write_text("object Use { val x: Int = p.Lib.value() }\n")
    elif change in ("deleted-output", "empty-output-dir", "root-module"):
        (src / "Main.scala").write_text("object Main { def main(args: Array[String]): Unit = println(1) }\n")
    elif change == "removed-class":
        (src / "Keep.scala").write_text("class Keep { def value: Int = 1 }\n")
        (src / "Gone.scala").write_text("class Gone\n")
    elif change == "named-request":
        (src / "A.scala").write_text("object A { val x: Int = 1 }\n")
        (src / "B.scala").write_text("object B {}\n")
    elif change.startswith("jar"):
        (src / "Main.scala").write_text("@main def main(): Unit = println(dep.Dep.value)\n")
    elif change == "scala2-alias":
        (src / "Main.scala").write_text(SCALA2_ALIAS_CLIENT.format(touch="1"))
    else:
        (src / "Main.scala").write_text("@main def main(): Unit = println(Lib.value)\n")
        (src / "Lib.scala").write_text("object Lib:\n  def value: Int = 1\n")


def dep_jar(work, value):
    """A jar of `dep.Dep`, compiled by scalac 3.8.4, whose `value` is `value`."""
    d = work / f"dep{value}"
    if not (d / "dep.jar").exists():
        (d / "src").mkdir(parents=True, exist_ok=True)
        # A constant: the client inlines it into its own class, so a session that misses the jar's change keeps the old one.
        (d / "src" / "Dep.scala").write_text(f"package dep\nobject Dep:\n  final val value = {value}\n")
        p = call(["scala-cli", "--power", "compile", "-S", SCALA, "--server=false", "--offline", "-q",
                  "--workspace", str(d / "ws"), "-d", str(d / "classes"), str(d / "src" / "Dep.scala")])
        if p.returncode:
            raise Harness(f"scalac: the dependency did not compile: {p.stderr.decode()[:300]}")
        # Stored, not compressed, at one date: two values of one instruction's length make jars of one size.
        p = call(["jar", "--create", "--no-compress", "--date=2026-01-01T00:00:02Z", "--file", str(d / "dep.jar"),
                  "-C", str(d / "classes"), "."])
        if p.returncode:
            raise Harness("jar failed")
    return (d / "dep.jar").read_bytes()


# A Scala 2.13 library's value class whose parent is an alias of AnyVal: scalac 3.8.4 erases a client's V to Int; a
# client built at one go and one a kept session rebuilt after an edit must agree, whichever they emit.
SCALA2_ALIAS_LIB = "package lib\nobject A { type AV = AnyVal }\nclass V(val x: Int) extends A.AV\n"
SCALA2_ALIAS_CLIENT = ("import lib.V\nobject Probe:\n  def id(v: V): V = v\n  def touch(v: V): Int = {touch}\n"
                       "@main def main(): Unit = println(\"ok\")\n")


def scala2_alias_jar(work):
    """The jar of SCALA2_ALIAS_LIB, compiled by scalac 2.13.18."""
    d = work / "scala2-alias"
    if not (d / "lib.jar").exists():
        (d / "src").mkdir(parents=True, exist_ok=True)
        (d / "src" / "V.scala").write_text(SCALA2_ALIAS_LIB)
        p = call(["scala-cli", "--power", "compile", "-S", "2.13.18", "--server=false", "--offline", "-q",
                  "--workspace", str(d / "ws"), "-d", str(d / "classes"), str(d / "src" / "V.scala")])
        if p.returncode:
            raise Harness(f"scalac 2.13: the library did not compile: {p.stderr.decode()[:300]}")
        p = call(["jar", "--create", "--no-compress", "--date=2026-01-01T00:00:02Z", "--file", str(d / "lib.jar"),
                  "-C", str(d / "classes"), "."])
        if p.returncode:
            raise Harness("jar failed")
    return d / "lib.jar"


def java_library(base, result, compile=True):
    src = base / "Lib.java"
    src.parent.mkdir(parents=True, exist_ok=True)
    value = {"int": "1", "String": '"x"'}[result]
    src.write_text(f"package p; public class Lib {{ public static {result} value() {{ return {value}; }} }}\n")
    classes = base / "classes"
    if not compile:
        return classes
    p = call(["javac", "-d", classes, src])
    if p.returncode:
        raise Harness(f"javac exited {p.returncode}: {p.stderr.decode()}")
    return classes


def classpath_fixture(w, change, compile=True):
    classes = java_library(w, "int", compile)
    if not compile:
        return w / "lib.jar" if change == "racy-semantic" else classes
    if change == "manifest-dir":
        abi = re.search(r"pub const PRODUCTS_ABI: u32 = (\d+);", (ROOT / "src/products.rs").read_text())
        manifest = {"identity": "0123456789abcdef", "abi": int(abi[1]), "teq": "0.1.11", "target": "jvm",
                    "root": str(w), "products": [], "std": []}
        (classes / "teq-products.json").write_text(json.dumps(manifest, separators=(",", ":")))
    if change == "racy-semantic":
        jar = w / "lib.jar"
        jar.write_bytes(pack_class((classes / "p/Lib.class").read_bytes()))
        return jar
    return classes


# What run.py does to a library after javac, one definition each for the code that does it and for the records'
# inputs (classpath_transforms): the jar's one entry, and the racy library's descriptor rewrite, int's to boolean's.
LIB_CLASS = "p/Lib.class"
RACY_REWRITE = ("()I", "()Z")


def pack_class(data):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as jar:
        jar.writestr(zipfile.ZipInfo(LIB_CLASS), data)
    return buf.getvalue()


def replacement_jar(w):
    raw = (w / "classes" / LIB_CLASS).read_bytes()
    old, new = (d.encode() for d in RACY_REWRITE)
    if raw.count(old) != 1:
        raise Harness("expected one int method descriptor")
    return pack_class(raw.replace(old, new))


def jar_stamp(jar):
    try:
        st = jar.stat()
    except OSError as e:
        raise Harness(f"racy-semantic/check: cannot make its state here: {e}") from e
    return st.st_size, st.st_mtime_ns, st.st_ino, st.st_ctime_ns


def change_classpath(w, change, initial=None, replacement=None, compile=True):
    if change != "racy-semantic":
        java_library(w, "String", compile)
        return
    if not compile:
        return
    jar = w / "lib.jar"
    try:
        jar.write_bytes(replacement if replacement is not None else replacement_jar(w))
        if initial is not None:
            os.utime(jar, ns=(jar.stat().st_atime_ns, initial[1]))
    except OSError as e:
        raise Harness(f"racy-semantic/check: cannot make its state here: {e}") from e


def check_stamp(cell, before, after):
    names = ("size", "mtime", "inode", "ctime")
    equal = [name for name, a, b in zip(names, before, after) if a == b]
    print(f"{cell}: equal between requests: {', '.join(equal) or 'none'}", flush=True)
    if missing := [name for name in names[:3] if name not in equal]:
        raise Harness(f"{cell}: cannot make its state here: {', '.join(missing)} differs between requests")


def outputs(w, target):
    """The output's files and their bytes (one-file: the file; a directory: every file in it)."""
    if target == "js":
        f = w / "out.js"
        return {"out.js": f.read_bytes()} if f.exists() else {}
    d = w / "out"
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()} if d.exists() else {}


def run_program(w, target, cp):
    if target == "js":
        cmd = ["node", str(w / "out.js")]
    elif target == "split":
        mains = sorted((w / "out").glob("*.js")) + sorted((w / "out").glob("*.mjs"))
        if not mains:
            return ("no output", "")
        cmd = ["node", str(next((m for m in mains if m.stem in ("main", "index")), mains[0]))]
    else:
        cmd = ["java", "-cp", os.pathsep.join([str(w / "out"), *cp]), "main"]
    p = call(cmd)
    return (p.returncode, p.stdout.decode())


def fresh(teq, target, inputs, cp_args, scratch, observation, unreadable_source=False, whole=False):
    w = scratch / "fresh"
    if w.exists():
        shutil.rmtree(w)
    w.mkdir()
    # A session writes no entry class (TeqMain): its twin is a build with --all-mains, as tests/jvm-watch.sh's is.
    mains = ["--all-mains"] if target.startswith("jvm") else []
    if target == "daemon":
        args = ["--products", str(w / "out")]
    else:
        args = TARGETS["js" if target == "check" else target](w)
    verb = "check" if target == "daemon" else "build"
    answer = build_answer([teq, "compiler", verb, *inputs, *cp_args, *args, *mains], w / "errors", scratch / "w",
                          unreadable_source=unreadable_source)
    observation.answer(answer, fresh=True)
    error = first_error(answer, scratch / "w")
    if compare_answer(answer, scratch / "w", error):
        raise Harness(f"fresh exit status disagrees with its first diagnostic: {answer}")
    return w, (whole_errors(answer) if whole else error)


def build_answer(args, report, base, resident=False, unreadable_source=False):
    p = call([*args, "--diagnostics", report], cwd=base, resident=resident)
    unreadable_input = unreadable_source and p.returncode == 2 and p.stderr.startswith(b"cannot read ")
    if p.returncode not in (0, 1) and not unreadable_input:
        if resident:
            raise Difference(exit_kind(p.returncode, p.stderr), p.returncode)
        raise Harness(f"fresh build exited {p.returncode}: {p.stderr.decode()[:300]}")
    diagnostics = [json.loads(line) for line in report.read_text().splitlines()]
    answer = {"ok": p.returncode == 0, "diagnostics": diagnostics}
    if first_error(answer, base) is None:
        # Driver errors without a source position can precede the first JSON diagnostic.
        for line in p.stderr.decode().splitlines():
            if line.startswith(("error: ", "cannot read ")):
                diagnostics.append({"severity": "error", "message": line.removeprefix("error: ")})
    return answer


def errors_of(answer):
    return [d for field in ("diagnostics", "errors") for d in answer.get(field, [])
            if d.get("severity", "error") == "error"]


def whole_errors(answer):
    errors = []
    for d in answer.get("diagnostics", answer.get("errors", [])):
        if d.get("severity", "error") != "error":
            continue
        if "shown" in d:
            errors.append(d["shown"])
            continue
        place = f"{d['file']}:{d.get('line')}:{d.get('col')}: " if "file" in d else ""
        shown = f"{place}error: {d.get('message')}\n"
        if "source" in d:
            shown += f"  {d['source']}\n  {d.get('caret')}\n"
        errors.append(shown)
    return errors or None


def first_error(answer, base):
    for d in errors_of(answer):
        file = Path(d["file"]).name if d.get("file") else None
        message = d.get("message", "").replace(str(base) + "/", "").split("\n")
        if r := comparable("error", file, d.get("line"), d.get("col"), message):
            return r[0]
    return None


class Observation:
    def __init__(self, base):
        self.base = base
        self.resident = {"answers": []}
        self.fresh = {"answers": []}

    def normalise(self, value):
        if isinstance(value, str):
            for root in (self.base, self.base.parent, ROOT):
                value = value.replace(str(root) + "/", "")
            if library := os.environ.get("SL"):
                value = value.replace(library, Path(library).name)
        return value

    def answer(self, answer, fresh=False):
        result = {"ok": answer["ok"]}
        errors = []
        for field in ("diagnostics", "errors"):
            reported = [
                {key: self.normalise(d[key]) for key in
                 ("file", "line", "col", "endLine", "endCol", "message", "source", "caret") if key in d}
                for d in answer.get(field, []) if d.get("severity", "error") == "error"
            ]
            if reported != errors:
                errors.extend(reported)
        result["errors"] = errors
        (self.fresh if fresh else self.resident)["answers"].append(result)
        return answer

    def files(self, w, fw, target, expected=None):
        actual = outputs(w, target)
        expected = outputs(fw, target) if expected is None else expected
        self.fresh["files"] = sorted(expected)
        files = {name: actual[name] == expected[name] for name in actual.keys() & expected.keys()}
        files.update(dict.fromkeys(actual.keys() - expected.keys(), "resident only"))
        files.update(dict.fromkeys(expected.keys() - actual.keys(), "fresh only"))
        self.resident["files"] = files
        return actual == expected

    def program(self, w, target, cp, fresh=False):
        code, stdout = run_program(w, target, cp)
        result = (code, self.normalise(stdout))
        (self.fresh if fresh else self.resident)["run"] = result
        return result

    def step(self):
        # A cell of several requests keeps each request's files and run, in order.
        for side in (self.resident, self.fresh):
            side.setdefault("steps", []).append({key: side.pop(key) for key in ("files", "run") if key in side})


def observe(teq, cell, scratch, records, observation):
    change, target = cell.split("/")
    w = scratch / "w"
    if w.exists():
        shutil.rmtree(w)
    w.mkdir()
    src = w / "src"
    if target in ("daemon", "lsp"):
        return project(teq, change, target, w, scratch, records, observation)
    if target.startswith("products"):
        return products(teq, change, target, w, scratch, observation)
    if change.removesuffix("-edit") in ADMISSION:
        return admission(teq, change, target, w, scratch, observation)
    jar_user = change.startswith("jar")
    class_control = target.startswith("jvm") and change in ("removed-class", "deleted-output", "empty-output-dir")
    write_program(src, "removed-class" if class_control else change)
    jar = w / "dep.jar"
    cp_extra = []
    if jar_user:
        jar.write_bytes(dep_jar(scratch, 1))
        cp_extra = [str(jar)]
    elif change in CLASS_CHANGES:
        cp_extra = [str(classpath_fixture(w, change))]
    elif change == "scala2-alias":
        cp_extra = [str(scala2_alias_jar(scratch))]
    sl = [scalac_library_jar()] if target.startswith("jvm") else []
    cp_args = ["--classpath", os.pathsep.join(sl + cp_extra)] if sl or cp_extra else []
    named = change in ("deleted-named", "deleted-plain", "unreadable")
    inputs = [str(src / "Main.scala"), str(src / "Lib.scala")] if named else [str(src)]
    if change in CLASS_CHANGES:
        inputs = [str(src / "Use.scala")]
    elif change == "named-request":
        inputs = [str(src / "A.scala"), str(src / "B.scala")]
    args = ["--check"] if target == "check" else TARGETS[target](w)
    # Prepare the replacement before either request so a coarse ctime can stay within one tick.
    replacement = replacement_jar(w) if change == "racy-semantic" else None
    first_stamp = jar_stamp(w / "lib.jar") if replacement is not None else None
    with Session([teq, "compiler", "watch", *inputs, *cp_args, *args], w, BOUND) as s:
        initial = observation.answer(s.answer())
        if compare_answer(initial, w, None):
            raise Harness(f"{cell}: initial watch build failed: {initial}")
        command = "build"
        if change == "mtime-restored":
            lib = src / "Lib.scala"
            st = lib.stat()
            lib.write_text("object Lib:\n  def value: Int = 2\n")
            os.utime(lib, ns=(st.st_atime_ns, st.st_mtime_ns))
        elif change in ("dir-independent", "removed-class"):
            if target.startswith("jvm") and not (w / "out/Gone.class").is_file():
                raise Harness(f"{cell}: initial build did not emit Gone.class")
            (src / "Gone.scala").unlink()
        elif change == "named-request":
            edit_a(src)
            command = f"build {src / 'B.scala'}\n"
        elif change in ("deleted-named", "deleted-plain", "dir-dependent"):
            (src / "Lib.scala").unlink()
            if change == "deleted-named":
                # `build <path>`, further path lines, and the empty line that ends the list (src/watch.rs's protocol).
                command = f"build {src / 'Lib.scala'}\n"
        elif change == "unreadable":
            os.chmod(src / "Lib.scala", 0)
        elif change in CLASS_CHANGES:
            change_classpath(w, change, first_stamp, replacement)
        elif change == "scala2-alias":
            (src / "Main.scala").write_text(SCALA2_ALIAS_CLIENT.format(touch="v.x"))
        elif change == "root-module":
            module = w / "out/_root_.mjs"
            if not module.is_file():
                raise Harness("split build did not emit _root_.mjs")
            module.write_text("WRONG\n")
        elif change == "deleted-output":
            victim = {"js": "out.js", "split": "out/_root_.mjs"}.get(target, "out/Keep.class")
            (w / victim).unlink()
        elif change == "empty-output-dir":
            shutil.rmtree(w / "out")
            (w / "out").mkdir()
        elif change == "output-js":
            (w / "out.js").write_text("console.log(9);\n")
        elif change == "output-split":
            m = sorted(p for p in (w / "out").rglob("*") if p.is_file())[0]
            m.write_text("// written over by another tool\n")
        elif change == "output-class":
            c = w / "out" / "Lib$.class"
            c.write_bytes((w / "out" / "main.class").read_bytes())
        elif change == "jar-republished":
            new = w / "dep.jar.new"
            new.write_bytes(dep_jar(scratch, 22))
            new.replace(jar)
        elif change == "jar-in-place":
            data = dep_jar(scratch, 33)
            with open(jar, "r+b") as f:
                f.write(data)
                f.truncate()
        elif change in ("jar-racy-inside", "jar-racy-before"):
            st = jar.stat()
            data = dep_jar(scratch, 4)
            if len(data) != st.st_size:
                raise Harness("the racy plant needs a same-size jar")
            with open(jar, "r+b") as f:
                f.write(data)
            tick = 4_000_000 if change == "jar-racy-before" else 0
            os.utime(jar, ns=(st.st_atime_ns, st.st_mtime_ns - tick))
        if first_stamp is not None:
            check_stamp(cell, first_stamp, jar_stamp(w / "lib.jar"))
        got = observation.answer(s.send(command))
        if change == "scala2-alias":
            # B selected V's member; back to A's body: the kept session's A against a fresh build of A
            if compare_answer(got, w, None):
                raise Harness(f"{cell}: the edit's build failed: {got}")
            (src / "Main.scala").write_text(SCALA2_ALIAS_CLIENT.format(touch="1"))
            got = observation.answer(s.send("build"))
    fw, error = fresh(teq, target, inputs, cp_args, scratch, observation, unreadable_source=named)
    kind = None
    if change in REFUSALS:
        if error is None:
            raise Harness(f"{cell}: fresh build accepted a scalac refusal")
        kind = kind or compare_answer(got, w, records[REFUSALS[change]]["comparable"])
    elif error is not None:
        raise Harness(f"{cell}: unexpected fresh result: {error}")
    if not named:
        kind = kind or compare_answer(got, w, error)
    if target == "check":
        return kind
    same_outputs = observation.files(w, fw, target)
    classpath = sl + cp_extra
    if error:
        if got["ok"]:
            observation.program(w, target, classpath)
        return kind
    if class_control:
        return kind or (None if same_outputs else "outputs")
    observed_run = observation.program(w, target, classpath)
    fresh_run = observation.program(fw, target, classpath, fresh=True)
    if fresh_run[0] != 0:
        raise Harness(f"{cell}: fresh program exited {fresh_run[0]}")
    if kind:
        return kind
    if not same_outputs:
        return "outputs"
    if observed_run != fresh_run:
        return "run"
    return None


def admission_fixture(teq, row, src, scratch):
    main = src / "Main.scala"
    flags = ["--std=lean", "--no-cache"]
    if row == "no-entry":
        write_program(src, row)
        main = src / "Keep.scala"
        refused = main.read_text()
        clean = refused + 'object Main { def main(args: Array[String]): Unit = println(1) }\n'
    elif row == "java-default":
        fixture = HERE / "javadefault"
        classes = scratch / "java-classes"
        jar = scratch / "library.jar"
        if not jar.exists():
            classes.mkdir()
            require(["javac", "--release", "8", "-d", classes, fixture / "J.java"])
            require(["scala-cli", "--power", "compile", "-S", SCALA, "--server=false", "--offline",
                     "--suppress-experimental-warning", "-nowarn", "--workspace", scratch / "java-ws",
                     "--classpath", classes, fixture / "Library.scala", "-d", classes])
            with zipfile.ZipFile(jar, "w") as archive:
                for path in sorted(classes.rglob("*")):
                    if path.is_file():
                        archive.writestr(zipfile.ZipInfo(path.relative_to(classes).as_posix()), path.read_bytes())
        flags += ["--classpath", str(jar)]
        refused = (fixture / "Client.scala").read_text()
        clean = refused.replace("new C().f()", "1")
    else:
        fixture = ROOT / "tests/modules/collide"
        products = []
        for module in ("a", "b"):
            root = fixture / module
            dest = scratch / module
            if not dest.exists():
                require([teq, "compiler", "check", *flags, "--products", dest, "--sourceroot", root, root])
            products.append(str(dest))
        flags += ["--classpath", os.pathsep.join(products)]
        refused = (fixture / "c/Main.scala").read_text()
        clean = refused.replace('s"${cla.A.f}, ${clb.B.f}"', 'cla.A.f')

    src.mkdir(exist_ok=True)
    return main, clean, refused, flags


def admission(teq, change, target, w, scratch, observation):
    row = change.removesuffix("-edit")
    edit = row != change
    src = w / "src"
    main, clean, refused, flags = admission_fixture(teq, row, src, scratch)

    def compare(answer, ok, previous):
        observation.answer(answer)
        fw, errors = fresh(teq, target, [str(src)], flags, scratch, observation, whole=True)
        if bool(errors) == ok:
            raise Harness(f"{change}/{target}: unexpected fresh errors: {errors}")
        kind = compare_answer(answer, w, errors, whole=True)
        # A refused request keeps the last outputs; an accepted one is held to the fresh build's.
        same = observation.files(w, fw, target, None if ok else previous)
        if kind or not ok or not same:
            observation.step()
            return kind or (None if same else "outputs")
        reference = observation.program(fw, target, [], fresh=True)
        if reference[0] != 0:
            raise Harness(f"{change}/{target}: fresh program exited {reference[0]}")
        observed = observation.program(w, target, [])
        observation.step()
        return None if observed == reference else "run"

    main.write_text(clean if edit else refused)
    with Session([teq, "compiler", "watch", src, *flags, *TARGETS[target](w)], w, BOUND) as session:
        if kind := compare(session.answer(), edit, {}):
            return kind
        if edit:
            previous = outputs(w, target)
            main.write_text(refused)
            for _ in range(2):
                if kind := compare(session.send("build"), False, previous):
                    return kind
        elif row == "no-entry":
            (src / "Gone.scala").unlink()
            if kind := compare(session.send("build"), False, {}):
                return kind
        main.write_text(clean)
        return compare(session.send("build"), True, {})


def require(args):
    p = call(args)
    if p.returncode:
        raise Harness(f"{args[0]} exited {p.returncode}: {p.stderr.decode()}")


def products(teq, change, target, w, scratch, observation):
    src = w / "Lib.scala"
    src.write_text("class Lib { def value: Int = 1 }\n")
    args = [teq, "compiler", "build", src, "--target", "jvm", "--classpath", scalac_library_jar(),
            "--threads", target.removeprefix("products"), "--products"]
    twin = scratch / "fresh"
    if twin.exists():
        shutil.rmtree(twin)

    def build(dest):
        answer = build_answer([*args, dest / "out"], w / "product-errors", w, resident=dest == w)
        return observation.answer(answer, fresh=dest == twin)

    if compare_answer(build(w), w, None):
        raise Harness("initial products build failed")
    if change == "overwritten":
        victim = w / "out/Lib.class"
        if not victim.is_file():
            raise Harness("products build did not emit Lib.class")
        victim.write_bytes(b"WRONG")
    answer = build(w)
    if compare_answer(build(twin), w, None):
        raise Harness("fresh products build failed")
    same = observation.files(w, twin, target)
    return compare_answer(answer, w, None) or (None if same else "outputs")


def change_project(root, lock, change):
    if change == "class-dir":
        return java_library(root / "v1", "String")
    if change == "unchanged":
        return root / "v1/classes"
    st = lock.stat()
    lock.write_text(lock.read_text().replace("v1/classes", "v2/classes"))
    mtime = st.st_mtime_ns if change == "export-restored" else st.st_mtime_ns + 1_000_000_000
    os.utime(lock, ns=(st.st_atime_ns, mtime))
    if lock.stat().st_mtime_ns != mtime:
        raise Harness(f"{change}: export mtime was not set")
    return root / "v2/classes"


def daemon(teq, change, root, lock, observation):
    args = [teq, "--export", lock]
    errors = root / "diagnostics"

    def compile_app():
        return observation.answer(build_answer([*args, "compile", "app"], errors, root, resident=True))

    try:
        if compare_answer(compile_app(), root, None):
            raise Harness("initial daemon compile failed")
        cp = change_project(root, lock, change)
        answer = compile_app()
    finally:
        p = call([*args, "stop"], cwd=root)
        if p.returncode:
            raise Harness(f"daemon stop exited {p.returncode}: {p.stderr.decode()}")
    return cp, answer


def published(diagnostics, file):
    errors = []
    for d in diagnostics:
        if d.get("severity") == 1:
            start, end = d["range"]["start"], d["range"]["end"]
            errors.append({"severity": "error", "file": str(file), "line": start["line"] + 1,
                           "col": start["character"] + 1, "endLine": end["line"] + 1, "endCol": end["character"] + 1,
                           "message": d["message"], **{k: d[k] for k in ("source", "caret") if k in d}})
    return {"ok": not errors, "diagnostics": errors}


def project(teq, change, target, w, scratch, records, observation):
    lock = w / "teq.lock"
    shutil.copyfile(HERE / "export.lock", lock)
    write_program(w / "src", "class-dir")
    src = w / "src/Use.scala"
    java_library(w / "v1", "int")
    if change.startswith("export-"):
        java_library(w / "v2", "String")
    if target == "daemon":
        cp, answer = daemon(teq, change, w, lock, observation)
        leg = "daemon" if change == "unchanged" else "check"
        _, error = fresh(teq, leg, [str(src)], ["--classpath", str(cp)], scratch, observation)
    else:
        def publication(params, fresh=False):
            file = unquote(urlsplit(params["uri"]).path)
            observation.answer(published(params["diagnostics"], file), fresh=fresh)

        with LanguageServer([teq, "lsp"], w, BOUND) as server:
            server.open(w, src, publication)
            if compare_answer(observation.answer(published(server.diagnostics, src)), w, None):
                raise Harness("initial language server diagnostics contain an error")
            change_project(w, lock, change)
            if change == "unchanged":
                server.hover(3)
            else:
                server.reload(lock)
            answer = observation.answer(published(server.diagnostics, src))
        try:
            with LanguageServer([teq, "lsp"], w, BOUND) as twin:
                twin.open(w, src, lambda params: publication(params, fresh=True))
                error = first_error(observation.answer(published(twin.diagnostics, src), fresh=True), w)
        except Difference as e:
            raise Harness(f"fresh language server: {e}") from e
    if bool(error) != (change != "unchanged"):
        raise Harness(f"{change}/{target}: unexpected fresh diagnostic: {error}")
    if change in REFUSALS:
        if kind := compare_answer(answer, w, records[REFUSALS[change]]["comparable"]):
            return kind
    return compare_answer(answer, w, error)


def edit_a(src):
    (src / "A.scala").write_text('object A { val x: Int = "x" }\n')


def compare_answer(answer, base, want, whole=False):
    ok = answer["ok"]
    got = whole_errors(answer) if whole else first_error(answer, base)
    if type(ok) is not bool or (ok and errors_of(answer)) or (not ok and got is None):
        return "diagnostic"
    if ok is True and want is not None:
        return "accepted"
    if ok is False and want is None:
        return "refused"
    if got != want:
        return "diagnostic"
    return None


def read_records(path):
    want = set(REFUSALS.values())
    out = {}
    header, _, body = path.read_bytes().partition(b"\n")
    if header != HEADER.encode():
        raise Harness("missing or wrong scalac version header")
    for n, line in enumerate(body.decode().splitlines(), 2):
        try:
            r = json.loads(line)
            key, code, diag, inputs = r["case"], r["exit"], r["comparable"], r["inputs"]
            if not (isinstance(inputs, str) and re.fullmatch(r"[0-9a-f]{64}", inputs)):
                raise ValueError("no inputs' digest")
            if (type(code) is not int or code != 1 or not isinstance(diag, list) or len(diag) != 5
                    or diag[0] != "error" or not isinstance(key, str)
                    or not (diag[1] is None or isinstance(diag[1], str))
                    or not all(type(i) is int and i >= 0 for i in diag[2:4])
                    or not isinstance(diag[4], list) or not diag[4] or not all(isinstance(m, str) for m in diag[4])):
                raise ValueError("invalid exit status or comparable error")
            r["comparable"] = (*diag[:4], tuple(diag[4]))
        except (ValueError, KeyError, TypeError) as e:
            raise Harness(f"malformed scalac record on line {n}: {e}") from e
        if key not in want or key in out:
            raise Harness(f"unknown or duplicated scalac record: {key}")
        out[key] = r
    if missing := want - out.keys():
        raise Harness(f"missing scalac records: {sorted(missing)}")
    return out


def scalac_first_error(text, base):
    """scalac's first error in its plain output, read by the board's reader, paths relative to `base`."""
    from harness import scalac_diagnostics
    text = text.replace(str(base) + "/", "")
    parsed = [d for d in scalac_diagnostics(text) if d[0] == "error"] if "-- " in text else []
    if parsed:
        _, file, line, col, lines = parsed[0]
        r = comparable("error", Path(file).name if file else None, line, col, lines)
    else:
        first = next((line.strip() for line in text.splitlines() if line.startswith("source file not found: ")), None)
        if first is None:
            return None
        r = comparable("error", None, None, None, [first])
    return list(r[0]) if r else None


def prepare_record(base, case, compile=True):
    """The program scalac's record of `case` refuses, written under base; its scalac arguments."""
    src = base / "src"
    write_program(src, case)
    args = [str(src)]
    lib = src / "Lib.scala"
    if case == "missing":
        lib.unlink()
        # Pass the required missing input through the launcher's own source discovery to dotc.
        args = [str(src / "Main.scala"), f"--scalac-option={lib}"]
    elif case == "unreadable":
        lib.chmod(0)
        args = [str(src / "Main.scala"), f"--scalac-option={lib}"]
    elif case == "dir-dependent":
        lib.unlink()
    elif case == "named-request":
        edit_a(src)
    elif case in CLASS_CHANGES:
        cp = classpath_fixture(base, case, compile)
        change_classpath(base, case, compile=compile)
        args += ["--classpath", str(cp)]
    return args


def classpath_transforms(case):
    """What run.py does to scalac's classpath after javac, by name: for the racy library, its jar's entry and its
    descriptor's rewrite. Nothing else made for scalac besides the sources can move its answer: javac's classes are
    the Java sources' (digested); the manifest written into manifest-dir's classes is read by no scalac; a source's
    mode (unreadable) and its absence (missing, dir-dependent) show in the sources' map."""
    return {"jar": [LIB_CLASS], "rewrite": list(RACY_REWRITE)} if case == "racy-semantic" else {}


def record_inputs(base, args, case):
    """The digest of what a record judged: every Scala and Java source under base by path and bytes (an unreadable
    one as such), scalac's arguments, base's own path left out, and the classpath's transformations."""
    files = {}
    for f in sorted(base.rglob("*")):
        rel = f.relative_to(base)
        if f.is_file() and f.suffix in (".scala", ".java") and rel.parts[0] != "ws":
            try:
                files[str(rel)] = hashlib.sha256(f.read_bytes()).hexdigest()
            except PermissionError:
                files[str(rel)] = "unreadable"
    inputs = {"files": files, "args": [a.replace(str(base), "<base>") for a in args]}
    if transforms := classpath_transforms(case):
        inputs["classpath"] = transforms
    return digest(inputs)


def scalac_answer(r):
    """A record as a judge: scalac's answer, not the inputs' digest that binds it to its program."""
    return {k: v for k, v in r.items() if k != "inputs"}


def verify_records(records, scratch):
    """Each record judges only the program it was taken from: its inputs' digest is this tree's, else no run."""
    for case, r in sorted(records.items()):
        base = scratch / "inputs" / case
        if r["inputs"] != record_inputs(base, prepare_record(base, case, compile=False), case):
            raise Harness(f"the scalac record of {case} is not of its program as this tree writes it: run.sh --record")


def record(scratch):
    out = [HEADER]
    for case in sorted(set(REFUSALS.values())):
        base = scratch / case
        args = prepare_record(base, case)
        inputs = record_inputs(base, args, case)
        p = call(["scala-cli", "--power", "compile", "-S", SCALA, "--server=false", "--offline", "-q",
                  "--workspace", str(base / "ws"), "--scalac-option=-color:never", *args], cwd=base)
        diag = scalac_first_error((p.stdout + p.stderr).decode(), base)
        if p.returncode != 1 or diag is None:
            raise Harness(f"scalac did not refuse {case}: {(p.stdout + p.stderr).decode()[:300]}")
        out.append(json.dumps({"case": case, "exit": p.returncode, "comparable": diag, "inputs": inputs}))
    return "\n".join(out) + "\n"


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


class Result(NamedTuple):
    kind: str | None
    judge: str
    resident: str
    status: int | None = None


def read_known(path, records):
    known = {}
    for line in path.read_text().splitlines():
        fields = line.split("\t")
        if len(fields) != 4 or not all(re.fullmatch("[0-9a-f]{64}", d) for d in fields[2:]):
            raise Harness(f"expected cell, kind and two digests: {line}")
        cell, kind, judge, resident = fields
        if cell not in cells() or cell in known or kind not in KINDS:
            raise Harness(f"unknown or duplicate cell or unknown difference kind: {line}")
        case = REFUSALS.get(cell.split("/")[0])
        if case and judge != digest(scalac_answer(records[case])):
            raise Harness(f"{cell}: listed scalac record changed")
        known[cell] = Result(kind, judge, resident)
    if list(known) != sorted(known):
        raise Harness("known.tsv is out of order")
    return known


def difference(teq, cell, scratch, records):
    observation = Observation(scratch / "w")
    status = None
    try:
        kind = observe(teq, cell, scratch, records, observation)
    except Difference as e:
        kind = str(e)
        status = e.status
        observation.resident["process"] = (kind, status)
    case = REFUSALS.get(cell.split("/")[0])
    judge = scalac_answer(records[case]) if case else observation.fresh
    return Result(kind, digest(judge), digest(observation.resident), status)


def problem(cell, result, known):
    expected = known.get(cell)
    if result.kind != (expected.kind if expected else None):
        status = f" (exit {result.status})" if result.status is not None else ""
        return f"{cell}: observed {result.kind or 'equal'}{status}, expected {expected.kind if expected else 'equal'}"
    if expected and result.judge != expected.judge:
        return f"{cell}: {result.kind}, judge changed"
    if expected and result.resident != expected.resident:
        return f"{cell}: {result.kind}, resident observation changed"


def table(teq, scratch, records, known):
    results, problems, times = {}, [], {}
    for cell in cells():
        before = time.monotonic()
        results[cell] = difference(teq, cell, scratch, records)
        times[cell] = time.monotonic() - before
        if issue := problem(cell, results[cell], known):
            problems.append(issue)
    return results, problems, times


def render_known(results):
    return "".join("\t".join((cell, r.kind, r.judge, r.resident)) + "\n" for cell, r in sorted(results.items()) if r.kind)


def main():
    start = time.monotonic()
    try:
        with tempfile.TemporaryDirectory(dir=ROOT / "out") as tmp:
            scratch = Path(tmp)
            teq = str(Path(os.environ.get("TEQ", ROOT / "target/release/teq")).resolve(strict=True))
            records_path = HERE / "scalac.jsonl"
            known_path = HERE / "known.tsv"
            records = read_records(records_path)
            if "--record" not in sys.argv:
                verify_records(records, scratch)
            known = read_known(known_path, records)
            if "--self-test" in sys.argv:
                from selftest import selftest
                selftest(sys.modules[__name__], teq, records, scratch)
                return 0
            recording = "--record" in sys.argv
            if recording:
                rendered = record(scratch)
                if rendered.encode() != records_path.read_bytes():
                    raise Harness("scalac records changed")
            results, problems, times = table(teq, scratch, records, known)
            if recording:
                # A listed line's digests are re-rendered where its kind stands, each such cell named; a kind that
                # changed fails the recording as it fails the table.
                moved = [c for c, r in results.items() if c in known and r.kind == known[c].kind
                         and (r.judge, r.resident) != (known[c].judge, known[c].resident)]
                problems = [i for i in problems if i.split(": ")[0] not in moved]
                if not problems:
                    records_path.write_text(rendered)
                    known_path.write_text(render_known(results))
                    for cell in moved:
                        print(f"watch-unchanged: {cell}: digests re-rendered")
                    print(f"watch-unchanged: {len(records)} scalac records and {len(known)} listed cells written")
    except (Harness, OSError, ValueError) as e:
        print(f"FAIL watch-unchanged: {e}")
        return 1
    for issue in problems:
        print("FAIL " + issue)
    equal_times = {cell: times[cell] for cell, r in results.items() if r.kind is None}
    if equal_times:
        slow = max(equal_times, key=equal_times.get)
        print(f"slowest equal cell: {slow}, {times[slow]:.1f} s (bound {BOUND} s)")
    elapsed = time.monotonic() - start
    if elapsed > 60:
        for cell, seconds in times.items():
            print(f"{cell}: {seconds:.1f} s")
    print(f"watch-unchanged: {len(times)} cells, {len(equal_times)} equal, {len(known)} listed, {elapsed:.1f} s "
          f"{'RED' if problems else 'GREEN'}")
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
