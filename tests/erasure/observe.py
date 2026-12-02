"""Read the marked members from Probe.class for each source the compiler accepted."""
import os
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "support"))
from compiler_failure import LIMITS, command, compiler, failure_kind
from classdiff import ClassFile
from program_observation import jvm, located, own, portable, run_stage
from refusals import check_success, diagnose

HERE = Path(__file__).resolve().parent
SCALA = "3.8.4"
ACC_BRIDGE = 0x40
# The fixture sources a cell's program is built with, by the cell's variant. A fixture declares outside the package
# of the cell, so a cell that takes one is built alone (tests/erasure/run.sh's header).
FIXTURES = {"Tuple99 alias tail": ("fixtures/Alias.scala",)}


def fixtures(meta):
    return [HERE / path for path in FIXTURES.get(meta[1], ())]


def instructions(method):
    code, = [value for name, value in method[3] if name == "Code"]
    return code[2]


def lambda_methods(cls):
    # LambdaMetafactory's second static argument is the implementation handle.
    # In these sources the lambda body returns 1. An invocation of a method of Probe
    # in the handle target is the adapted thunk's call of that body.
    make, = [m for m in cls.methods if m[1] == "make"]
    site, = [inst[2] for inst in instructions(make) if inst[1] == 0xba]
    factory, args = site[1]
    if factory[2][1][1] != "java/lang/invoke/LambdaMetafactory":
        raise ValueError(f"unexpected lambda bootstrap {factory}")
    methods = {(m[1], m[2]): m for m in cls.methods}
    _, _, (_, owner, (_, name, desc)) = args[1]
    if owner != cls.this:
        raise ValueError(f"implementation outside Probe: {owner}")
    target = methods[name, desc]
    calls = [op[2][2][1:] for op in instructions(target) if op[1] in (0xb6, 0xb7, 0xb8, 0xb9)
             and op[2][1] == cls.this]
    if not calls:
        return {"implementation": [target], "thunk": []}
    callee, = calls
    return {"implementation": [methods[callee]], "thunk": [target]}


def last_local_load(method):
    stored = set()
    last = None
    for _, op, arg, *_ in instructions(method):
        if 0x15 <= op <= 0x19 or 0x36 <= op <= 0x3a:
            store = op >= 0x36
            family, slot = op - (0x36 if store else 0x15), int(arg, 16)
        elif 0x1a <= op <= 0x2d or 0x3b <= op <= 0x4e:
            store = op >= 0x3b
            family, slot = divmod(op - (0x3b if store else 0x1a), 4)
        else:
            continue
        if store:
            stored.add(slot)
        elif slot in stored:
            last = "ilfda"[family] + "load"
    return last


def jvm_text(value):
    # ClassFile preserves the bytes of modified UTF-8. A supplementary character
    # in a JVM name is the encoding of its two UTF-16 code units.
    return value.encode("utf-8", "surrogateescape").decode("utf-8", "surrogatepass").encode(
        "utf-16", "surrogatepass").decode("utf-16")


class DuplicateMember(ValueError):
    def __init__(self, kind, owner, name, descriptor):
        super().__init__(f"duplicate {kind} {owner}.{name}{descriptor}")
        self.record = {"kind": kind, "owner": owner, "name": name, "descriptor": descriptor}


def read_class(dest, owner):
    cls = ClassFile((dest / (owner + ".class")).read_bytes())
    if cls.this != ("class", owner):
        raise ValueError(f"wrong class for {owner}: {cls.this}")
    for kind, members in (("field", cls.fields), ("method", cls.methods)):
        seen = set()
        for _, name, descriptor, _ in members:
            if (name, descriptor) in seen:
                raise DuplicateMember(kind, owner, jvm_text(name), jvm_text(descriptor))
            seen.add((name, descriptor))
    return cls


def member_records(members):
    return [dict(name=jvm_text(m[1]), descriptor=jvm_text(m[2]), flags=m[0])
            for m in sorted(members, key=lambda m: (m[1], m[2]))]


def observation(dest, key, position):
    owner = key + "/Probe"
    cls = read_class(dest, owner)
    name = {"constructor": "<init>", "default": "focus$default$1"}.get(position, "focus")
    selected = [m for m in cls.methods if m[1] == name]
    roles = {"method": selected}
    if position == "field":
        roles = {"storage": [m for m in cls.fields if m[1] == "focus"], "getter": selected}
    elif position == "default":
        roles = {"getter": selected, "method": [m for m in cls.methods if m[1] == "focus"]}
    elif position == "override":
        roles = {"implementation": [m for m in selected if not m[0] & ACC_BRIDGE],
                 "bridge": [m for m in selected if m[0] & ACC_BRIDGE]}
    elif position == "lambda":
        roles = lambda_methods(cls)
    row = {"build": "built", "owner": owner}
    for role, members in roles.items():
        row[role] = member_records(members)
    if position == "local":
        method, = selected
        row["load"] = last_local_load(method)
    return row


def checked(args, *, scala=False):
    status, text = compiler(args, True, LIMITS["build"]) if scala else command(args, LIMITS["build"])
    if status:
        raise ValueError(f"{args[0]} exit {status}: {text}")


def scalac(work, dest):
    # Offline and quiet, Scala CLI prints nothing of its own: a recorded stream is the compiler's.
    return jvm("scala-cli", "--power", "compile", "-S", SCALA, "--server=false", "--offline", "-q", "--jvm", "system",
               "--workspace", work, "-d", dest)


# Scala CLI names its project's directory after the workspace's path.
SCALA_BUILD = re.compile(r"\.scala-build/[^/\s]*_[0-9a-f]{10}-[0-9a-f]{10}")


def roots(src, build, library):
    """The tokens of the builds made in `build` from the sources in `src`. `build` is a directory of the run's
    own directory, which also holds the jars every build of the run reads; the library's jar names the cache the
    compiler's own jars come from."""
    jars, found, _ = str(library).partition("/https/")
    return {"$SRC": src, "$BUILD": build, "$WORK": build.parent, "$SUITE": HERE,
            "$JARS": Path(jars) if found else Path(library).parent}


def program_stages(builds, runs, files, abnormal, tokens):
    return portable(own(builds, runs, files, abnormal), tokens["$WORK"], Path.home())


def build_stage(args, oracle, diagnostics, tokens):
    """One build as a stage, with its report and how it failed (None for a build that ended in a verdict).
    scalac failing is the harness's failure."""
    stage, text, _ = run_stage("build", args, LIMITS["build"], tokens)
    if oracle:
        for stream in ("stdout", "stderr"):
            stage[stream] = SCALA_BUILD.sub(".scala-build/<project>", stage[stream])
    status = stage["exit"]
    if stage["timed_out"]:
        if oracle:
            raise subprocess.TimeoutExpired(args, LIMITS["build"])
        failure = "timed out"
    else:
        failure = failure_kind(status, text)
        if failure and oracle:
            raise ValueError(f"compiler exit {status} ({failure}): {text}")
        if not failure and status not in (0, 1):
            raise ValueError(f"compiler exit {status}: {text}")
        if status == 0:
            check_success(text, diagnostics)
    if oracle or diagnostics.exists():
        stage["diagnostics"] = located(text, diagnostics, tokens)
    return stage, text, failure


def producer(root):
    dest = root / "narrow"
    dest.mkdir()
    checked([*scalac(root / "macro-work", dest), HERE / "fixtures/Macro.scala", HERE / "fixtures/Values.scala"], scala=True)
    jar = root / "producer.jar"
    checked(jvm("jar", "--create", "--file", jar, "-C", dest, "."))
    return jar


def unlocated_message(text):
    # An isolated compiler diagnostic has a message and its matching error count.
    lines = text.strip().splitlines()
    if len(lines) < 3 or lines[-1] != "Compilation failed":
        return None
    count = re.fullmatch(r"(\d+) errors? found", lines[-2])
    if count and int(count[1]) == len(lines) - 2 and all(lines[:-2]) and not any(
            line.startswith("--") for line in lines[:-2]):
        return lines[:-2]
    return None


def compile_cells(root, src, pending, oracle, build, read, times, tokens):
    """Bisect a failed batch until a source accounts for its failure. A row carries its own program's stages:
    the builds it took part in, as `own` reads them, and the run that `read` may leave under "stages"."""
    result = {}
    attempts = {key: [] for key in pending}
    abnormal = set()
    step = 0

    def compile_group(inputs):
        nonlocal step
        while inputs:
            step += 1
            dest = root / str(step)
            dest.mkdir()
            diag = None if oracle else root / f"errors-{step}.jsonl"
            start = monotonic()
            stage, text, failure = build_stage(build(dest, diag, inputs), oracle, diag, tokens)
            for key in inputs:
                attempts[key].append(stage)
            if failure:
                (dest / "compiler.log").write_text(text)
                isolate(inputs, {"compiler_failure": failure})
                return
            status = stage["exit"]
            elapsed = monotonic() - start
            if status == 0:
                for key, meta in inputs.items():
                    before = monotonic()
                    try:
                        result[key] = read(dest, key, meta)
                    except DuplicateMember as error:
                        if oracle:
                            raise
                        result[key] = {"duplicate_member": error.record}
                    times[key] = elapsed + monotonic() - before
                return
            (dest / "compiler.log").write_text(text)
            crash = re.search(r"^  unhandled exception while running (\S+) on (.+\.scala)$", text, re.M)
            if oracle and crash and "An unhandled exception was thrown in the compiler." in text:
                source = Path(crash[2])
                if source.parent != src or source.stem not in inputs:
                    raise ValueError(f"scalac crash outside batch: {crash[0]}")
                key = source.stem
                failure = {"no_oracle": "scalac crashed in " + crash[1]}
                if len(inputs) == 1:
                    result[key] = failure
                    abnormal.add(key)
                else:
                    compile_group({key: inputs[key]})
                    if result[key] != failure:
                        raise ValueError(f"{key}: scalac crash confined to a batch")
                del inputs[key]
                continue
            try:
                errors = diagnose(text, src, inputs, diag)
            except ValueError:
                if not oracle or not re.search(r"^\d+ errors? found$", text, re.M):
                    raise
                if len(inputs) == 1:
                    key, = inputs
                    message = unlocated_message(text)
                    if message is None:
                        raise
                    result[key] = {"no_oracle": "unlocated scalac error", "message": message}
                    abnormal.add(key)
                else:
                    isolate(inputs, None)
                return
            for key, error in errors.items():
                result[key] = {"build": error}
                times[key] = elapsed
                del inputs[key]

    def isolate(inputs, failure):
        if len(inputs) == 1:
            key, = inputs
            result[key] = failure
            abnormal.add(key)
            return
        entries = list(inputs.items())
        middle = len(entries) // 2
        for part in (entries[:middle], entries[middle:]):
            compile_group(dict(part))
        if failure is None:
            reproduced = any(result[k].get("no_oracle") == "unlocated scalac error" for k in inputs)
        else:
            reproduced = any(result[k] == failure for k in inputs)
        if not reproduced:
            raise ValueError(f"compiler failure confined to a batch: {list(inputs)}")

    compile_group(dict(pending))
    for key, row in result.items():
        result[key] = row | {"stages": program_stages(attempts[key], row.get("stages", []), {key + ".scala"},
                                                      key in abnormal, tokens)}
    return result


def measure(root, group, oracle, binary, library, jar, times, neighbours=()):
    """`neighbours`: sources built beside the group's programs in every build, no cell's (the batch check's plant)."""
    src = root / "src"
    src.mkdir(parents=True)
    pending = {}
    for key, meta, source in group:
        (src / (key + ".scala")).write_text(source)
        pending[key] = meta
    cp = os.pathsep.join(map(str, (library, jar)))

    def build(dest, diag, inputs):
        args = (scalac(root / "work", dest) if oracle else
                [binary, "compiler", "build", "--target", "jvm", "--products", dest, "--diagnostics", diag])
        files = [src / (k + ".scala") for k in inputs]
        files += dict.fromkeys(path for meta in inputs.values() for path in fixtures(meta))
        files += neighbours
        return [*args, "--classpath", cp, *files]

    return compile_cells(root, src, pending, oracle, build,
                         lambda dest, key, meta: observation(dest, key, meta[3]), times, roots(src, root, library))
