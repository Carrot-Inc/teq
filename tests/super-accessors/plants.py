import json
import os
from pathlib import Path
import re
import shlex
import struct
import sys
import tempfile

from cells import Cell, TESTS
from identities import accessors, fence, identities, twin_fence
from judge import judge, table, validate
from runner import Failure, compilation, digest, execute, record, required, Run


def red(name, action, reason=None):
    try:
        action()
    except ValueError as exc:
        if reason and reason not in str(exc):
            raise Failure(f"{name}: unexpected failure: {exc}") from exc
        return
    raise Failure(f"plant escaped: {name}")


def option_wrapper(work, binary, plant):
    path = work / plant
    command = [sys.executable, "-B", __file__, plant, str(binary)]
    path.write_text("#!/bin/sh\nexec " + shlex.join(command) + ' "$@"\n')
    path.chmod(0o755)
    return path


def planted_command(plant, binary, args):
    if plant == "source-for-jar":
        if args[:2] == ["compiler", "build"] and "--classpath" in args:
            i = args.index("--classpath") + 1
            paths = args[i].split(os.pathsep)
            if "library.jar" in paths:
                args[i] = os.pathsep.join(p for p in paths if p != "library.jar")
                args.append("Library.scala")
    elif plant == "raise-threads":
        if "--threads" in args:
            i = args.index("--threads") + 1
            if args[i] == "1":
                args[i] = "8"
    elif plant in ("drop-threads", "drop-products"):
        option = "--threads" if plant == "drop-threads" else "--products"
        while option in args:
            i = args.index(option)
            del args[i:i + 2]
    else:
        raise Failure(f"unknown plant {plant}")
    os.execv(binary, [binary, *args])


def change_reference(original, listing):
    operands = re.findall(r"= InterfaceMethodref\s+#(\d+)\.#(\d+)\s+// Base\.value:\(\)Ljava/lang/String;$",
                          listing, re.M)
    if len(operands) != 1:
        raise Failure("expected one InterfaceMethodref to Base.value")
    owner, signature = map(int, operands[0])
    entry = struct.pack(">BHH", 11, owner, signature)
    if original.count(entry) != 1:
        raise Failure("expected unique bytes for the Base.value reference")
    return original.replace(entry, struct.pack(">BHH", 10, owner, signature))


def self_test(binary):
    scratch = TESTS.parent / "out" / "super-accessors"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        work = Path(tmp)
        path = work / "records"
        key = "cell/jvm"
        want = record("run", 0, "value\n", None)
        line = json.dumps(dict(cell=key, **want)) + "\n"

        def read(contents):
            path.write_text(contents)
            validate(table(path, {key})[key])

        red("missing", lambda: read(""))
        red("malformed", lambda: read(line.replace('"status": 0', '"status": false')))
        red("duplicate", lambda: read(line + line))
        red("unknown", lambda: read(line.replace(key, "unknown")))
        sleeper = [sys.executable, "-c", "import time; time.sleep(1)"]
        for oracle in (True, False):
            red("timeout", lambda: compilation(work, sleeper, oracle, limit=0.05), "timed out")
        red("failed process", lambda: required(work, [sys.executable, "-c", "raise SystemExit(1)"]))

        wrong = dict(want, output="wrong\n")
        red("wrong value", lambda: judge(key, want, wrong, None))
        listed = dict(kind="wrong value", row="", observed=wrong, oracle=digest(want))
        judge(key, want, wrong, listed)
        for args in (["-c", "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"],
                     ["-c", "print('panicked at'); raise SystemExit(1)"], ["-c", "raise SystemExit(101)"]):
            red("abnormal listed compiler", lambda: judge(key, want, compilation(work, [sys.executable, *args]), listed),
                "abnormal compiler exit")
        red("missing binary", lambda: judge(key, want, compilation(work, [work / "absent"]), listed))

        failed = record("compile", 1, "", ["error", "Main.scala", 2, 7, ["first", "last"]])
        other = ["error", "Main.scala", 2, 7, ["first", "changed"]]
        judge(key, failed, failed, None)
        for changed in (dict(failed, status=3), dict(failed, diagnostic=other)):
            red("refusal", lambda: judge(key, failed, changed, None))
            red("oracle refusal", lambda: judge(key, changed, failed, None))
        red("stale digest", lambda: judge(key, dict(want, output="new\n"), wrong, listed))

        (work / "Library.scala").write_text(
            'trait Base { def value: String = "ok"; def other: String = "other" }\n'
            'trait Next extends Base { override def value: String = super.value }')
        (work / "Client.scala").write_text(
            'class C extends Next\n'
            'object Main { def main(args: Array[String]): Unit = { val c = new C; println("ok") } }')
        cell = Cell("3.8.4", "option control", ())

        def wrapper(option):
            path = work / ("reject-" + option.replace(" ", "-").lstrip("-"))
            path.write_text(f'#!/bin/sh\ncase " $* " in *" {option} "*) exit 72;; esac\n'
                            + "exec " + shlex.quote(str(binary.resolve(strict=True))) + ' "$@"\n')
            path.chmod(0o755)
            return Run(work, cell, path)

        dropped = Run(work, cell, option_wrapper(work, binary, "drop-products"))
        red("dropped products", lambda: dropped.product(1), "producer did not write products-1/teq-products.json")
        worker_dir = work / "workers"
        worker_dir.mkdir()
        for name in ("Client.scala", "Library.scala"):
            (worker_dir / name).write_bytes((work / name).read_bytes())
        stripped = Run(worker_dir, cell, option_wrapper(work, binary, "drop-threads"))
        raised = Run(worker_dir, cell, option_wrapper(work, binary, "raise-threads"))
        red("dropped producer threads", lambda: stripped.product(8), "--threads 8: workers section absent")
        red("raised producer threads", lambda: raised.product(1), "--threads 1: workers section present")
        interpreter = wrapper("interp")
        control = interpreter.actual("whole")
        if control != record("run", 0, "ok\n", None):
            raise Failure(f"interpreter wrapper failed its control: {control}")
        for n in (1, 8):
            workers = wrapper(f"--threads {n}")
            workers.products[n] = interpreter.product(n)
            leg = "interp-product" if n == 1 else "interp-product-8"
            red(f"product interpreter {n}", lambda: workers.actual(leg), "abnormal compiler exit 72")
        for leg in ("interp-source", "interp-jar", "interp-product", "interp-product-8"):
            red(leg, lambda: interpreter.actual(leg), "abnormal compiler exit 72")
        interpreter.oracle("whole")
        baseline = identities(interpreter, "whole")
        cls = work / "whole" / "C.class"
        original = cls.read_bytes()
        listing = required(work, ["javap", "-p", "-c", "-s", cls])
        interpreter.inspections["whole"]["C"] = accessors(listing.replace("// InterfaceMethod ", "// Method "), "C")
        red("listing reference kind", lambda: fence(key, baseline, identities(interpreter, "whole")), "identities changed")
        verbose = required(work, ["javap", "-v", cls])
        cls.write_bytes(change_reference(original, verbose))
        del interpreter.inspections["whole"]
        red("class reference kind", lambda: fence(key, baseline, identities(interpreter, "whole")), "identities changed")
        for plant, old, new in (("omitted accessor", b"$$super$", b"$$other$"),
                                ("reassigned target", b"\0\x05value", b"\0\x05other")):
            if old not in original:
                raise Failure(f"{plant}: no such name in C.class")
            cls.write_bytes(original.replace(old, new))
            if execute(work, os.pathsep.join(("whole", interpreter.library)), "TeqMain") != control:
                raise Failure(f"{plant}: control value changed")
            interpreter.inspections.pop("whole")
            measured = identities(interpreter, "whole")
            red(plant, lambda: fence(key, baseline, measured))
        cls.write_bytes(original)
        del interpreter.builds["whole"]
        red("omitted compilation", lambda: identities(interpreter, "whole"))

        interpreter.oracle("jvm")
        for leg in ("jvm", "product-1", "product-8"):
            if interpreter.actual(leg) != control:
                raise Failure(f"{leg}: twin control failed")
        stripped.products[8] = str(work / interpreter.products[8])
        raised.products[1] = str(work / interpreter.products[1])
        red("dropped client threads", lambda: stripped.actual("product-8"), "--threads 8: workers section absent")
        red("raised client threads", lambda: raised.actual("product-1"), "--threads 1: workers section present")
        for jar in interpreter.jars:
            (worker_dir / jar).hardlink_to(work / jar)
        substituted = Run(worker_dir, cell, option_wrapper(work, binary, "source-for-jar"))
        substituted.jars = interpreter.jars
        red("source for jar", lambda: substituted.actual("jvm"), "client emitted classes from library.jar")
        twin_fence(interpreter)
        cls = work / "product-8" / "C.class"
        cls.write_bytes(cls.read_bytes().replace(b"\0\x05value", b"\0\x05other"))
        del interpreter.inspections["product-8"]
        red("different product binding", lambda: twin_fence(interpreter), "product-8: C binds")
    print("super-accessors: 10 fail-closed rules passed (wrong value, both refusals and option wrappers included)")
    print("super-accessors: 10 plant kinds passed (omitted accessor, omitted compilation, reassigned target, "
          "different product binding, listing reference kind, class reference kind, source for jar, "
          "dropped threads, raised threads, dropped products)")


if __name__ == "__main__":
    planted_command(sys.argv[1], sys.argv[2], sys.argv[3:])
