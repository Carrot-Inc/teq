"""Generate and judge one Scala program per public JDK overload. See jdk-oneof.sh."""
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path
import re
import subprocess
import sys
import tempfile


NAMES = """\
java.io.File	createTempFile	2
java.lang.Character	codePointAt	3
java.lang.Character	codePointBefore	3
java.lang.Character	codePointCount	2
java.lang.Character	getDirectionality	2
java.lang.Character	getType	2
java.lang.Character	isDefined	2
java.lang.Character	isISOControl	2
java.lang.Character	isIdentifierIgnorable	2
java.lang.Character	isMirrored	2
java.lang.Character	isSpaceChar	2
java.lang.Character	isTitleCase	2
java.lang.Character	offsetByCodePoints	2
java.lang.Character	toTitleCase	2
java.lang.Integer	getInteger	3
java.lang.Integer	parseUnsignedInt	3
java.lang.Long	getLong	3
java.lang.Long	parseUnsignedLong	3
java.lang.Long	toUnsignedString	2
java.lang.Math	absExact	2
java.lang.Math	ceilDiv	3
java.lang.Math	ceilDivExact	2
java.lang.Math	ceilMod	3
java.lang.Math	clamp	4
java.lang.Math	copySign	2
java.lang.Math	decrementExact	2
java.lang.Math	divideExact	2
java.lang.Math	floorDivExact	2
java.lang.Math	fma	2
java.lang.Math	getExponent	2
java.lang.Math	incrementExact	2
java.lang.Math	nextAfter	2
java.lang.Math	scalb	2
java.lang.Math	ulp	2
java.lang.String	copyValueOf	2
java.lang.String	join	2
java.lang.System	getLogger	2
java.lang.invoke.MethodHandles	countedLoop	2
java.lang.invoke.MethodHandles	dropArguments	2
java.lang.invoke.MethodHandles	foldArguments	2
java.lang.invoke.MethodType	genericMethodType	2
java.net.InetAddress	getByAddress	2
java.nio.channels.Channels	newChannel	2
java.nio.channels.Channels	newReader	3
java.nio.channels.Channels	newWriter	3
java.nio.file.FileSystems	newFileSystem	6
java.text.NumberFormat	getCompactNumberInstance	2
java.text.NumberFormat	getCurrencyInstance	2
java.time.OffsetDateTime	parse	2
java.time.ZonedDateTime	parse	2
java.time.format.DateTimeFormatter	ofLocalizedDateTime	2
java.util.Arrays	compare	20
java.util.Arrays	compareUnsigned	8
java.util.Arrays	mismatch	20
java.util.Arrays	parallelPrefix	8
java.util.Arrays	parallelSetAll	4
java.util.Arrays	parallelSort	18
java.util.Arrays	setAll	4
java.util.Arrays	spliterator	8
java.util.Arrays	stream	8
java.util.Collections	binarySearch	2
java.util.Collections	max	2
java.util.Collections	min	2
java.util.Collections	reverseOrder	2
java.util.Collections	shuffle	3
java.util.Comparator	comparing	2
java.util.HexFormat	fromHexDigits	2
java.util.HexFormat	fromHexDigitsToLong	2
java.util.Locale	filter	2
java.util.Locale	filterTags	2
java.util.Locale	getISOCountries	2
java.util.Map	of	11
java.util.Objects	checkFromIndexSize	2
java.util.Objects	checkFromToIndex	2
java.util.TimeZone	getAvailableIDs	2
java.util.concurrent.CompletableFuture	delayedExecutor	2
java.util.concurrent.Executors	newWorkStealingPool	2
java.util.logging.Logger	getAnonymousLogger	2
java.util.stream.Collectors	groupingByConcurrent	3
java.util.stream.Collectors	partitioningBy	2
java.util.stream.Collectors	reducing	3
java.util.stream.Collectors	toConcurrentMap	3
java.util.stream.Collectors	toUnmodifiableMap	2
java.util.stream.StreamSupport	doubleStream	2
java.util.stream.StreamSupport	intStream	2
java.util.stream.StreamSupport	longStream	2
""".splitlines()

PRIMITIVES = {
    "boolean": ("Boolean", "true"), "byte": ("Byte", "1.toByte"),
    "short": ("Short", "1.toShort"), "char": ("Char", "'a'"),
    "int": ("Int", "1"), "long": ("Long", "1L"),
    "float": ("Float", "1.5f"), "double": ("Double", "1.5"),
}
VALUES = set(PRIMITIVES) | {"java.lang." + name for name in
                            "Boolean Byte Short Character Integer Long Float Double String".split()}
VALUES.update("java.util." + name for name in "Optional OptionalInt OptionalLong OptionalDouble".split())


@cache
def javap(cls):
    return subprocess.check_output(["timeout", "30", "javap", "-public", "-s", cls], text=True)


def split_types(s):
    parts = []
    depth = start = 0
    for i, c in enumerate(s):
        if c == "," and depth == 0:
            parts.append(s[start:i].strip())
            start = i + 1
        elif c == "<":
            depth += 1
        elif c == ">":
            depth -= 1
    return parts + ([s[start:].strip()] if s else [])


def type_witnesses(signature, params, fixed=None):
    # Independent captures suffice for a variable used just once inside a generic.
    # Repeated variables, array elements and method bounds need a common witness.
    uses = Counter(v for param in params for v in set(re.findall(r"\b[A-Z]\b", param)))
    witnesses = {v: "Object" for v, n in uses.items() if n > 1}
    for param in params:
        if re.fullmatch(r"[A-Z](?:\[\])?", param):
            witnesses[param[0]] = "Object"
    witnesses.update(fixed or {})
    for var, bound, arguments in re.findall(r"\b([A-Z]\w*) extends ([\w.$]+)(?:<([^<>]+)>)?", signature):
        if not arguments:
            witnesses[var] = witnesses.get(bound, "Object") if "." not in bound else scala_type(bound, witnesses)
        elif bound == "java.lang.Comparable":
            witnesses[var] = "String"
        else:
            parts = split_types(arguments)
            for a in parts:
                witnesses.setdefault(a, "Object")
            witnesses[var] = f"{bound}[{', '.join(witnesses[a] for a in parts)}]"
    return witnesses


def wildcard(arg, witnesses):
    if arg.startswith("? extends ") or arg.startswith("? super "):
        _, variance, bound = arg.split(" ", 2)
        if re.fullmatch("[A-Z]", bound) and bound not in witnesses:
            return "?"
        relation = "<:" if variance == "extends" else ">:"
        return f"? {relation} {scala_type(bound, witnesses)}"
    if arg in witnesses:
        return f"? >: {witnesses[arg]} <: {witnesses[arg]}"
    if re.fullmatch("[A-Z]", arg):
        return "?"
    return scala_type(arg, witnesses)


def scala_type(t, witnesses):
    if t.endswith("..."):
        return f"Array[{scala_type(t[:-3], witnesses)}]"
    if t.endswith("[]"):
        return f"Array[{scala_type(t[:-2], witnesses)}]"
    if "<" in t:
        raw, args = t.split("<", 1)
        # Keep concrete Java arguments. Each method type variable or Java wildcard
        # is existential at the call site.
        params = [wildcard(a, witnesses) for a in split_types(args[:-1])]
        return f"{scala_type(raw, witnesses)}[{', '.join(params)}]"
    if t in PRIMITIVES:
        return PRIMITIVES[t][0]
    if re.fullmatch("[A-Z]", t):
        return witnesses[t]
    return "String" if t == "java.lang.String" else t.replace("$", ".")


def argument(t, name, index):
    if t == "String":
        if name in ("getInteger", "getLong"):
            return '"teq.absent"'
        if name.startswith("parse"):
            return '"12"'
        if name == "createTempFile":
            return '"teq"' if index == 0 else '".tmp"'
        if name in ("newReader", "newWriter"):
            return '"UTF-8"'
        return '"java.lang"' if name == "getAnonymousLogger" else '"teq"'
    for primitive, literal in PRIMITIVES.values():
        if t == primitive:
            if name == "getInteger":
                literal = "5"
            if name == "getLong":
                literal = "5L"
            if name.startswith("parseUnsigned") or (name == "toUnsignedString" and index == 1):
                literal = "10"
            return f"({literal}: {t})"
    return f"(null: {t})"


def print_result(result):
    if result == "void":
        return '"done"'
    if result == "java.lang.String[]":
        return "java.util.Arrays.toString(r.asInstanceOf[Array[Object]])"
    if result.endswith("[]") and result[:-2] in PRIMITIVES:
        return "java.util.Arrays.toString(r)"
    if result in VALUES:
        return "r"
    if result.startswith("java.") and "extends java.lang.Enum<" in javap(result).split("{")[0]:
        return "r"
    return 'if r == null then "null" else "non-null"'


def instance_receiver(cls):
    header = javap(cls).partition("{")[0]
    match = re.search(rf"\b{re.escape(cls)}<(.*?)>(?= extends | implements |\s*$)", header)
    receiver = cls.replace("$", ".")
    witnesses = {}
    if match:
        variables = [param.split()[0] for param in split_types(match[1])]
        witnesses = type_witnesses(match[1], variables, dict.fromkeys(variables, "Object"))
        receiver += f"[{', '.join(witnesses[v] for v in variables)}]"
    return f"(null: {receiver})", witnesses


def gen(d, instance=False, resume=False):
    d.mkdir(parents=True, exist_ok=True)
    kind = "instance" if instance else "static"
    marker = d / "kind"
    if (d / "cells.tsv").exists():
        existing = marker.read_text().strip() if marker.exists() else "static"
        if existing != kind:
            sys.exit(f"jdk-oneof: {d} contains {existing} cells")
        if resume:
            return
    if instance:
        declared, _, _ = inventory(d, declared=True)
        names = [(cls, name, len(descs)) for (cls, name), descs in sorted(declared.items()) if len(descs) > 1]
    else:
        names = [row.split() for row in NAMES]
    rows, differences = [], []
    for cls, name, expected in names:
        modifier = r"(?!static )" if instance else "static "
        pattern = rf"^  public {modifier}[^\n]*?\b{re.escape(name)}\((.*)\)[^\n]*;\n    descriptor: (\S+)"
        hits = list(re.finditer(pattern, javap(cls), re.M))
        if instance:
            hits = [hit for hit in hits if hit[2] in declared[cls, name]]
            owner, class_vars = instance_receiver(cls)
        else:
            owner = "Integer" if cls == "java.lang.Integer" else cls
            class_vars = {}
        if len(hits) != int(expected):
            differences.append(f"{cls}\t{name}\t{expected}\t{len(hits)}")
        for hit in hits:
            params, descriptor = hit.groups()
            args = split_types(params)
            witnesses = type_witnesses(hit[0], args, class_vars)
            types = [scala_type(t, witnesses) for t in args]
            values = [(f"(null: {t})" if re.fullmatch("[A-Z]", a) else argument(t, name, i))
                      + ("*" if a.endswith("...") else "")
                      for i, (a, t) in enumerate(zip(args, types))]
            result_desc = descriptor.split(")")[1]
            result = descriptor_type(result_desc)
            cell = f"p{len(rows) + 1:04}"
            selector = f"`{name}`" if instance else name
            call = f"{owner}.{selector}({', '.join(values)})"
            source = (f"package {cell}\nobject Main {{ def main(args: Array[String]): Unit = try {{\n"
                      f"    val r = {call}\n    println({print_result(result)})\n"
                      "  } catch { case e: Throwable => println(e.getClass.getName) }\n}\n")
            (d / f"{cell}.scala").write_text(source)
            rows.append("\t".join((cell, cls, name, descriptor, params)))
    write_lines(d / "count-differences.tsv", differences)
    manifest = d / "cells.tsv.tmp"
    write_lines(manifest, rows)
    if instance:
        marker.write_text("instance\n")
    else:
        marker.unlink(missing_ok=True)
    manifest.replace(d / "cells.tsv")
    print(f"jdk-oneof: {len(rows)} cells, {len(differences)} overload counts differ")


def descriptor_type(desc):
    if desc[0] == "[":
        return descriptor_type(desc[1:]) + "[]"
    if desc[0] == "L":
        return desc[1:-1].replace("/", ".")
    return dict(zip("ZBSCIJFDV", [*PRIMITIVES, "void"]))[desc]


def write_lines(path, lines):
    path.write_text("".join(line + "\n" for line in lines))


TARGETS = ("jvm", "js", "interp")
VERDICTS = ("as scalac", "refuses", "throws", "wrong value", "other overload", "no call found",
            "timeout", "not valid", "unstable")
INVOKE = re.compile(r"^\s*\d+:\s+invoke\w+\s+[^\n]*?// (?:"
                    r"(?:InterfaceMethod|Method) (?:\S+\.)?|InvokeDynamic #\d+:)"
                    r"([^\s:]+):(\(\S+)", re.M)


def step(prefix):
    if not prefix.parent.is_dir():
        raise ValueError(f"missing cell {prefix.parent}")
    def read(ext):
        return prefix.with_suffix("." + ext).read_bytes()
    try:
        return int(read("exit")), read("out"), read("err")
    except (OSError, ValueError) as e:
        raise ValueError(f"incomplete record {prefix}: {e}") from e


def timed_out(run):
    code, _, err = run
    return code == 124 or (code == 137 and b"timeout: sending signal" in err)


def message(run, cell):
    _, stdout, stderr = run
    lines = (stderr + b"\n" + stdout).decode(errors="replace").splitlines()
    for i, line in enumerate(lines):
        teq = re.search(r":(\d+):(\d+): error: (.*)", line)
        if teq:
            number, col, msg = teq.groups()
            for excerpt in lines[i + 1:]:
                if re.fullmatch(r"  *\^+", excerpt):
                    col = excerpt.index("^") - 1  # teq indents both excerpt lines by two.
                    break
                if ": error: " in excerpt:
                    break
            return f"{number}:{col}: {msg}"
        sc = re.search(rf"^-- .*Error: .*\b{cell}\.scala:(\d+):\d+", line)
        if sc:
            for j in range(i + 1, len(lines) - 1):
                caret = re.fullmatch(r"\s*\|( *)\^+", lines[j])
                if caret:
                    return f"{sc[1]}:{len(caret[1]) + 1}: {lines[j + 1].partition('|')[2].strip()}"
    return next((line for line in lines if line.strip()), "(no output)")


def call_error(base, name, desc):
    listing = step(base / "javap")
    if listing[0]:
        raise ValueError(f"javap failed in {base}: {first_line(listing[2])}")
    found = {signature for method, signature in INVOKE.findall(listing[1].decode(errors="replace")) if method == name}
    if desc in found:
        return None
    if found:
        return "other overload", f"{name}: {', '.join(sorted(found))}"
    return "no call found", name


def reference(d, cell, name, desc):
    base = d / "runs/scalac" / cell
    build = step(base / "build")
    if build[0]:
        return ("timeout" if timed_out(build) else "not valid", message(build, cell)), None
    first, again = step(base / "run1"), step(base / "run2")
    mismatch = call_error(base, name, desc)
    if mismatch:
        return ("not valid", " ".join(mismatch)), first
    if first[:2] != again[:2]:
        return ("unstable", f"{first[:2]!r} / {again[:2]!r}"), first
    if timed_out(first):
        return ("timeout", "scalac run"), first
    return None, first


def verdict(d, cell, name, desc, side, target, oracle):
    base = d / "runs" / side / target / cell
    if target != "interp":
        build = step(base / "build")
        if build[0]:
            return ("timeout" if timed_out(build) else "refuses"), message(build, cell)
    run = step(base / "run")
    code, out, err = run
    mismatch = call_error(base, name, desc) if target == "jvm" else None
    if timed_out(run):
        return "timeout", message(run, cell)
    if mismatch:
        return mismatch
    if target == "interp" and code and re.search(rb"(?:^|\n).*:\d+:\d+: error: ", err + out):
        return "refuses", message(run, cell)
    if oracle and run[:2] == oracle[:2]:
        return "as scalac", first_line(out)
    if code or re.fullmatch(rb"(?:[\w$]+\.)+[\w$]*(?:Exception|Error|Throwable)\r?\n", out):
        return "throws", message(run, cell)
    return "wrong value", first_line(out)


def first_line(data):
    lines = data.decode(errors="replace").splitlines()
    return lines[0] if lines else "(no output)"


def evaluate(d):
    cells, signatures, issues, table, fence = {}, set(), [], [], []
    places = Counter()
    for row in (d / "cells.tsv").read_text().splitlines():
        cell, cls, name, desc, params = row.split("\t")
        if cell in cells or (cls, name, desc) in signatures:
            issues.append(f"duplicate cell {cell}")
            continue
        signatures.add((cls, name, desc))
        places[cls, name] += 1
        cells[cell] = (cls, name, desc, places[cls, name])
    if not cells:
        issues.append("empty cells.tsv")
    sides = ("base", "head") if (d / "head.sha256").exists() else ("base",)
    roots = [d / "runs/scalac"] + [d / "runs" / s / t for s in sides for t in TARGETS]
    for root in roots:
        if root.exists():
            issues.extend(f"stray cell {p.name} in {root}" for p in sorted(root.iterdir()) if p.name not in cells)
    for cell, (cls, name, desc, place) in cells.items():
        try:
            status, oracle = reference(d, cell, name, desc)
        except ValueError as e:
            issues.append(str(e))
            continue
        expected = status[1] if status else first_line(oracle[1])
        right = set()
        for side in sides:
            for target in TARGETS:
                try:
                    v, detail = verdict(d, cell, name, desc, side, target, oracle)
                except ValueError as e:
                    issues.append(str(e))
                    continue
                if status:
                    v = status[0]
                table.append((cell, cls, name, desc, str(place), side, target, v,
                              detail.replace("\t", " "), expected.replace("\t", " ")))
                if side == "base" and v == "as scalac":
                    right.add(target)
                if side == "head" and target in right and v != "as scalac":
                    fence.append(f"{cell}\t{cls}.{name}\t{desc}\t{target}\t{v}\t{detail}")
    return table, issues, fence


def judge(d):
    table, issues, fence = evaluate(d)
    write_lines(d / "table.tsv", ["cell\tclass\tname\tdescriptor\tplace\tbinary\ttarget\tverdict\tdetail\tscalac"]
                + ["\t".join(row) for row in table])
    summary = []
    for side in dict.fromkeys(row[5] for row in table):
        for label, index in [("target", 6), ("class", 1), ("place", 4)]:
            counts = defaultdict(Counter)
            cells = defaultdict(set)
            for row in table:
                if row[5] == side:
                    counts[row[index]][row[7]] += 1
                    cells[row[index]].add(row[0])
            summary.append("\t".join([side, label, "cells", *VERDICTS]))
            for key in sorted(counts, key=int if label == "place" else str):
                summary.append("\t".join([side, key, str(len(cells[key])), *(str(counts[key][v]) for v in VERDICTS)]))
    if (d / "head.sha256").exists():
        summary += [f"cells right on the base and not right on the head: {len(fence)}", *fence]
    different = sum(row[5] == "base" and row[7] != "as scalac" for row in table)
    summary += issues
    summary.append(f"jdk-oneof: {len(table)} verdicts, {different} base differences, {len(issues)} record errors")
    write_lines(d / "summary.txt", summary)
    print("\n".join(summary))
    return 2 if issues else int(bool(different or fence))


def selftest(d):
    d.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        root = Path(tmp)
        manifest = root / "cells.tsv"
        row = "p0001\tjava.lang.Integer\tgetInteger\t(Ljava/lang/String;)Ljava/lang/Integer;\tjava.lang.String\n"
        manifest.write_text(row)
        (root / "head.sha256").touch()

        def plant(path, code=0, out="", err=""):
            path.parent.mkdir(parents=True, exist_ok=True)
            for ext, value in [("exit", f"{code}\n"), ("out", out), ("err", err)]:
                path.with_suffix("." + ext).write_text(value)

        sc = root / "runs/scalac/p0001"
        invoke = "  3: invokestatic #17  // Method java/lang/Integer.getInteger:(Ljava/lang/String;)Ljava/lang/Integer;\n"
        plant(sc / "javap", out=invoke)
        plant(sc / "build")
        for n in (1, 2):
            plant(sc / f"run{n}", out="5\n")
        for side in ("base", "head"):
            for target in TARGETS:
                p = root / "runs" / side / target / "p0001"
                if target != "interp":
                    plant(p / "build")
                if target == "jvm":
                    plant(p / "javap", out=invoke.replace("java/lang/Integer.", "OtherOwner."))
                plant(p / "run", out="5\n")

        def check(expected, errors=(), regressions=0):
            table, issues, fence = evaluate(root)
            got = Counter(r[7] for r in table)
            if (got != Counter(expected) or len(errors) != len(issues)
                    or any(s not in msg for s, msg in zip(errors, issues)) or len(fence) != regressions):
                raise ValueError(f"selftest: {got}, {issues}, {fence}")
            return table

        clean = ["as scalac"] * 6
        check(clean)
        jvm = root / "runs/head/jvm/p0001"
        other = invoke.replace("(Ljava/lang/String;)", "(Ljava/lang/String;I)")
        absent = invoke.replace(".getInteger:", ".getIntegerX:")
        for listing, label in [(other, "other overload"), (absent, "no call found")]:
            plant(jvm / "javap", out=listing)
            check(clean[:-1] + [label], regressions=1)
            plant(sc / "javap", out=listing)
            check(["not valid"] * 6)
            plant(sc / "javap", out=invoke)
        plant(jvm / "javap", out=invoke)
        for label, code, out, err in [
            ("wrong value", 0, "6\n", ""),
            ("throws", 1, "", 'Exception in thread "main" java.lang.VerifyError\n'),
            ("throws", 0, "java.lang.NullPointerException\n", ""),
            ("timeout", 124, "", ""),
        ]:
            plant(jvm / "run", code, out, err)
            check(clean[:-1] + [label], regressions=1)
        plant(jvm / "run", out="5\n")
        plant(jvm / "build", 1, err="Main.scala:3:24: error: bad call\n      val r = f()\n              ^^^\n")
        rows = check(clean[:-1] + ["refuses"], regressions=1)
        if not any(r[8] == "3:13: bad call" for r in rows):
            raise ValueError("selftest: diagnostic")
        plant(jvm / "build")
        (jvm / "run.exit").unlink()
        check(clean[:-1], ["incomplete record"])
        plant(jvm / "run", out="5\n")
        missing = root / "missing"
        jvm.rename(missing)
        check(clean[:-1], ["missing cell"])
        missing.rename(jvm)
        manifest.write_text(row + row)
        check(clean, ["duplicate cell"])
        manifest.write_text(row)
        stray = jvm.parent / "p9999"
        stray.mkdir()
        check(clean, ["stray cell"])
        stray.rmdir()
        plant(sc / "build", 1, err="-- [E007] Type Mismatch Error: p0001.scala:3:24 ---\n"
              "3 |    val r = f()\n  |            ^^^\n  |Found: Int\n")
        rows = check(["not valid"] * 6)
        if rows[0][9] != "3:13: Found: Int":
            raise ValueError("selftest: scalac diagnostic")
        plant(sc / "build")
        plant(sc / "run2", out="6\n")
        check(["unstable"] * 6)
        plant(sc / "run2", 1, "5\n")
        check(["unstable"] * 6)
        plant(sc / "run2", out="5\n")
        check(clean)
    print("jdk-oneof selftest: all planted differences found, clean copy passes")


# The Java layer uses package blocks and indented templates. Keep class and companion
# scopes separate, including nested types inside a companion.
DECL = re.compile(r"^(?:(?:abstract|sealed|final|private(?:\[\w+\])?|protected|override|open) )*"
                  r"(class|trait|object|enum) (\w+)")
MEMBER = re.compile(r"^(?:(?:@\w+|override|final|abstract|lazy|inline|implicit|infix|transparent|"
                    r"private(?:\[\w+\])?|protected(?:\[\w+\])?) )*(?:def|val|var) (`\w+`|\w+)")


def std_classes():
    root = Path(__file__).resolve().parents[2] / "std"
    members, inherited, parents, candidates = {}, {}, {}, {}
    for file in sorted(root.rglob("*.scala")):
        pkg = ""
        stack = []
        lines = file.read_text().splitlines()
        header_end = 0
        for i, raw in enumerate(lines):
            if i < header_end:
                continue
            line = raw.strip().split("//", 1)[0].rstrip()
            if raw.startswith("package "):
                pkg = line.split()[1].rstrip(":")
                stack = []
                continue
            if not pkg.startswith("java.") or not line:
                continue
            indent = len(raw) - len(raw.lstrip())
            while stack and indent <= stack[-1][0]:
                stack.pop()
            if indent != (stack[-1][0] + 2 if stack else 2):
                continue
            decl = DECL.match(line)
            if decl:
                kind, simple = decl.groups()
                binary = stack[-1][1] + "$" + simple if stack else pkg + "." + simple
                stack.append((indent, binary, kind))
                if kind == "object":
                    continue
                key = binary.replace("$", ".")
                names = members[key] = set()
                visible = inherited[key] = set()
                if file.parent == root / "javalib" and kind in ("class", "trait"):
                    candidates[binary] = key
                header = line
                j = i + 1
                while j < len(lines) and (header.count("(") > header.count(")") or header.endswith(",")
                                          or lines[j].lstrip().startswith("extends ")):
                    header += " " + lines[j].strip()
                    j += 1
                header_end = j
                for priv, name in re.findall(r"(private(?:\[\w+\])? )?(?:val|var) (\w+)", header):
                    names.add(name)
                    if priv != "private ":
                        visible.add(name)
                flat = header
                while re.search(r"[\[(]", flat):
                    flat, n = re.subn(r"\([^()]*\)|\[[^\[\]]*\]", "", flat)
                    if not n:
                        break
                supers = flat.partition(" extends ")[2].rstrip(":")
                parents[key] = [s.strip() for s in re.split(r",|\bwith\b", supers) if s.strip()]
            elif stack and stack[-1][2] != "object":
                member = MEMBER.match(line)
                if member:
                    key = stack[-1][1].replace("$", ".")
                    name = member[1].strip("`")
                    members[key].add(name)
                    if not re.search(r"\bprivate ", line[:member.start(1)]):
                        inherited[key].add(name)

    @cache
    def base_members(key):
        # Object.wait is overloaded in the JDK and built into teq's AnyRef.
        names = {"wait", "equals", "hashCode", "toString", "getClass", "notify", "notifyAll"}
        scope = key.split(".")[:-1]
        for parent in parents[key]:
            scopes = [".".join(scope[:i] + [parent]) for i in range(len(scope), -1, -1)]
            for q in [*scopes, "java.lang." + parent]:
                if q in members:
                    names.update(inherited[q], base_members(q))
                    break
        return names

    return {binary: members[key] | base_members(key) for binary, key in candidates.items()}


PUBLIC_MEMBERS = """\
import java.lang.invoke.MethodType;
import java.lang.reflect.*;
import java.util.*;
class PublicMembers {
    public static void main(String[] args) throws Exception {
        boolean declared = args[0].equals("declared");
        for (String name : Arrays.copyOfRange(args, 1, args.length)) {
            Class<?> c;
            try { c = Class.forName(name, false, ClassLoader.getPlatformClassLoader()); }
            catch (ClassNotFoundException e) { continue; }
            System.out.println(name + "\\tclass");
            for (var m : c.getMethods()) {
                if (m.isBridge() || (declared && m.getDeclaringClass() != c)) continue;
                String kind = Modifier.isStatic(m.getModifiers()) ? "static" : "instance";
                var params = m.getParameterTypes();
                String signature = declared ? MethodType.methodType(m.getReturnType(), params).descriptorString()
                                            : Arrays.toString(params);
                System.out.println(String.join("\\t", name, kind, m.getName(), signature));
            }
            for (var f : c.getFields())
                System.out.println(String.join("\\t", name, "field", f.getName()));
        }
    }
}
"""


def inventory(d, declared=False):
    std = std_classes()
    static = {row.split()[0] for row in NAMES}
    with tempfile.TemporaryDirectory(dir=d) as tmp:
        source = Path(tmp) / "PublicMembers.java"
        source.write_text(PUBLIC_MEMBERS)
        output = subprocess.check_output(["timeout", "60", "java", str(source),
                                          "declared" if declared else "all", *sorted(std.keys() | static)],
                                         text=True)
    counts = defaultdict(set)
    fields, methods = defaultdict(set), defaultdict(set)
    scanned = 0
    for line in output.splitlines():
        cls, kind, *rest = line.split("\t")
        if kind == "class":
            scanned += cls in std
        elif kind == "field":
            fields[cls].add(rest[0])
        else:
            name, signature = rest
            methods[cls].add(name)
            if kind == "instance" and cls in std and name not in std[cls]:
                counts[cls, name].add(signature)
    collisions = [f"{cls}\t{name}" for cls in sorted(static) for name in sorted(fields[cls] & methods[cls])]
    return counts, collisions, scanned


def census(d):
    d.mkdir(parents=True, exist_ok=True)
    counts, collisions, scanned = inventory(d)
    rows = [(cls, name, len(params)) for (cls, name), params in sorted(counts.items()) if len(params) > 1]
    write_lines(d / "instance.tsv", (f"{cls}\t{name}\t{n}" for cls, name, n in rows))
    write_lines(d / "field-method.tsv", collisions)
    print(f"jdk-oneof census: {scanned} std classes or traits, {len(rows)} names in "
          f"{len({cls for cls, _, _ in rows})} classes, {len(collisions)} field/method collisions")


if __name__ == "__main__":
    verb, directory = sys.argv[1], Path(sys.argv[2])
    if verb in ("gen", "gen-instance"):
        gen(directory, instance=verb == "gen-instance", resume=sys.argv[3:] == ["--resume"])
    elif verb == "selftest":
        selftest(directory)
    elif verb == "judge":
        selftest(directory)
        sys.exit(judge(directory))
    elif verb == "census":
        census(directory)
    else:
        sys.exit("usage: jdk_oneof.py gen|gen-instance|selftest|judge|census <dir>")
