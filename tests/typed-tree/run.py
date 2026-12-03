"""tests/typed-tree/run.py --sample | --whole | --write-expected | --self-test [--legs a,b] [--range i:j] [--update]

The typed tree's dump (`typer::dump`): the program the typer hands the interpreter, the pickles and the back ends,
each node with its kind, type, member, children and span. The suite starts no JVM and no Node: the compiler alone,
whose JVM builds write class files and products without running them. Every process starts through the tree's one
launcher (tests/support/program_observation.py `bounded`: a process group of its own, ended at its bound), with the
null device for its input; a bound that falls is a named failure. README.md says what the dump prints and does not,
and the mode each leg builds in.

--sample, the gate's line: the plants of the self-test, each kind of them counted and every kind required; the table
of roots (roots.py against roots.tsv); then every program of programs/ and every cell of cells/ (a cell added there
is one, whatever CELLS says; SUPPORT's inputs are judged by their own records), each record made by TEQ
(target/release/teq by default) and held byte for byte to expected.txt, the review's pairs (PAIRS) held apart in
every mode, and each program's products (a JVM build's, a Scala.js module's check build's) the same with the dump
asked for as without it. Each record and each comparison is a test the run reports through tests/support/pending.py,
which holds it to the suite's board list (tests/board/suites/typed-tree.tsv): --update writes that list.
--whole: the sample, then the suite's programs and the first 300 one-file programs of tests/cases dumped by a JVM
build with products at one worker and at eight (the dumps byte-equal), the 300 by a JavaScript build the same way,
the one-file programs of tests/cases (WORKERS_CORPUS) by a check at one worker and at eight, each with its own
`// teq:` flags, held to workers.tsv (`judge_workers`), and the 300 in every mode of MODES without a panic (exit
101) or a signal, the JVM build's products and the JavaScript build's file the same as without the dump, both made;
a program that fails (no dump, a build that fails after it, an interpreted program's own exit) fails as the same run
without the dump, by its exit and its diagnostics. The corpus absent, or holding fewer programs than the legs take,
and workers.tsv absent are red: a leg over no program is no pass. --legs and --range run a part of the 300's legs,
and the last lines say so. --write-expected writes expected.txt from TEQ's records and the digests of workers.tsv's
listed lines (`workers_written`); nothing else writes them.

A record whose run cannot start, times out, panics, ends by a signal (told before the dump's text is read), writes
no dump or an incomplete one, or whose program does not build is VOID and fails; so do a record expected.txt lacks or
holds twice, one of no cell, one that differs, and one holding an id or a path of the run.
"""
import argparse
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests" / "support"))
sys.path.insert(0, str(HERE))
from program_observation import bounded  # noqa: E402
from roots import VERDICTS, labels as root_labels, read_verdicts, table as roots_table  # noqa: E402

EXPECTED = HERE / "expected.txt"
WORKERS = HERE / "workers.tsv"
# The dump's options as the compiler spells them (a working spelling; the compiler reads them in
# `typer::dump::Given::take`): where the dump goes, and one record a node in the place of the indented tree.
SPELLING = {"to": "--typed-tree={}", "nodes": "--typed-tree-format=nodes"}
# The modes a dump is made in, each the command before the sources (`{work}` the run's own directory): a JVM build
# with products, which records types and spans; a check, whose tree has neither, as the JavaScript emitter receives
# it; a Scala.js module's check build with products; a JavaScript build; the interpreter, whose program runs after
# the dump.
MODES = {
    "products": ["compiler", "build", "--target", "jvm", "--products", "{work}/products"],
    "check": ["compiler", "check"],
    "js-products": ["compiler", "check", "--products", "{work}/products"],
    "js": ["compiler", "build", "-o", "{work}/main.js"],
    "interp": ["interp"],
}
# Each program's records: (mode, form), of every program of programs/ and every cell of cells/ (each file of it, under
# it too, by its path from cells/ without the extension), but a cell that names its own here, and the inputs that
# SUPPORT names, each judged by its own record.
RECORDS = [("products", "tree"), ("products", "nodes"), ("check", "tree")]
# The review's pairs, each two programs that differ in one fact the typed program holds (a catch's guard, a member's
# packages, a retained inline body, a top-level val's initialiser, a quote's body): recorded in every mode, the tree
# form, and a JVM build's records too.
EVERY_MODE = [(mode, "tree") for mode in MODES] + [("products", "nodes")]
PAIRS = [("GuardOne", "GuardTwo"), ("OwnerOne", "OwnerTwo"), ("RetainedOne", "RetainedTwo"), ("TopValOne", "TopValTwo"),
         ("QuoteOne", "QuoteTwo")]
CELLS = {
    "ClassPattern": RECORDS,
    "Escapes": [("products", "tree"), ("products", "nodes")],
    "Js": [("check", "tree"), ("check", "nodes")],
    "Vars": [("products", "tree"), ("products", "nodes")],
    **{cell: EVERY_MODE for pair in PAIRS for cell in pair},
}
# The cells that are inputs of a record of their own, with it: a client and its library (`two_modules`), a program
# that does not type (`type_error`).
SUPPORT = {"Client": "TwoModules", "lib/L": "TwoModules", "TypeError": "TypeError"}
# A command that never reaches the dump refuses its options by name (the compiler's `typer::dump::refusal`), then
# gives its usage; so does a command that takes it, beside an option of a run that types nothing.
NOT_TAKEN = {
    "watch": ["compiler", "watch", "U.scala"],
    "fix": ["compiler", "fix", "U.scala", "--rules", "DisableSyntax", "--check"],
    "lsp": ["lsp"],
    "tasty": ["tasty", "U.scala"],
    "classfile": ["classfile", "U.scala"],
    "nir": ["nir", "U.scala"],
    "dump-defs": ["compiler", "check", "U.scala", "--dump-defs"],
    "products-alone": ["compiler", "check", "--products", "{work}/products"],
}
UNKNOWN = "--no-such-option"
# The usages a refusal ends with, each as its command prints it: (the command's name, its arguments, the stream).
USAGES = [
    ("teq compiler fix", ["compiler", "fix", "--help"], "stdout"),
    ("teq compiler", ["compiler", "--help"], "stdout"),
    ("teq interp", ["interp", "--help"], "stdout"),
    ("teq lsp", ["lsp", UNKNOWN], "stderr"),
    ("teq tasty", ["tasty", UNKNOWN], "stderr"),
    ("teq classfile", ["classfile", UNKNOWN], "stderr"),
    ("teq nir", ["nir", UNKNOWN], "stderr"),
]
CORPUS = ROOT / "tests" / "cases"
CORPUS_SIZE = 300
# The programs the check at one worker and at eight runs over: every one-file program of tests/cases (README.md).
WORKERS_CORPUS = None
LEGS = ["determinism", "check-workers", "check", "js", "products", "interp"]
LIMIT = int(os.environ.get("TYPED_TREE_TIMEOUT", "300"))
REFUSAL_LIMIT = 60
IDS = re.compile(r"\b(?:SymId|ClassId|TypeId|TExprId|TPatId|ListRef|FileId)\(")
# An absolute path where the dump writes a file: a definition's or a span's place, a unit's line, a local's place.
ABSOLUTE = re.compile(r"(?:@|\t|^|unit |\()/(?!/)", re.M)
# The dump's last line's count of the nodes whose type holds an inference variable (`typer::dump`).
VARS = re.compile(r"; holding an inference variable, instantiated/open (\d+)/(\d+)(?: \((.*)\))?$")

# One run: `dumped` (a whole dump written), `built` (exit 0, no dump asked), `not built` (exit 1, no dump), `panic`
# (exit 101, Rust's panic, or 134, an abort's status relayed, or ended by a signal) or `void`; the exit (a signal's as its number
# negated, as the launcher has it), the dump's text or why, stderr, and the outputs (products, main.js). A signal is
# told before the dump's text is read: a whole dump written before it is no verdict of a run that ended well.
Run = namedtuple("Run", "verdict code text err outputs")


def crashed(code):
    """Whether an exit is a crash: Rust's panic (101), an abort's status as a wrapper relays it (134), or a signal (a
    negative exit)."""
    return code is not None and (code in (101, 134) or code < 0)


def shown_exit(code):
    """An exit as a row says it: `exit <n>`, or the signal that ended the process."""
    if code is not None and code < 0:
        try:
            name = signal.Signals(-code).name
        except ValueError:
            name = "a signal"
        return f"{name} (signal {-code})"
    return f"exit {code}"


def last_line(text):
    lines = text.rstrip("\n").split("\n")
    return lines[-1] if lines else ""


def snapshot(directory):
    """The files under a directory, by relative path, with their bytes."""
    return {str(p.relative_to(directory)): p.read_bytes() for p in sorted(directory.rglob("*")) if p.is_file()}


def launch(args, cwd, limit):
    """One process by the tree's one launcher: its exit (a signal's as its number negated) and its two streams, or
    None for the exit with why it has none: it could not start, or its bound fell (the bound named)."""
    try:
        code, timed_out, stdout, stderr = bounded([str(a) for a in args], limit, cwd=cwd)
    except OSError as e:
        return None, f"cannot start: {e}", b"", b""
    if timed_out:
        return None, f"the bound of {limit} s fell", stdout, stderr
    return code, None, stdout, stderr


def dump(binary, mode, sources, cwd, work, form="tree", threads=None, asked=True, limit=LIMIT, flags=(), prefix=()):
    """One run of `mode` over `sources` in `cwd`, the dump asked for or not; `prefix` before the compiler (the census's
    `env TEQ_SHAKE=<seed>`)."""
    run_dir = Path(tempfile.mkdtemp(dir=work))
    try:
        out = run_dir / "dump.txt"
        args = list(prefix) + [str(binary)] + [a.format(work=run_dir) for a in MODES[mode]] + [str(s) for s in sources] + list(flags)
        if asked:
            args.append(SPELLING["to"].format(out))
            if form == "nodes":
                args.append(SPELLING["nodes"])
        if threads:
            args += ["--threads", str(threads)]
        code, why, _, stderr = launch(args, cwd, limit)
        if code is None:
            return Run("void", None, why, "", None)
        err = stderr.decode("utf-8", "replace")
        text = out.read_text(encoding="utf-8") if out.exists() else None
        products, js = run_dir / "products", run_dir / "main.js"
        outputs = (snapshot(products) if products.is_dir() else None, js.read_bytes() if js.exists() else None)
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
    if crashed(code):
        first = err.strip().splitlines()[0] if err.strip() else "no message"
        return Run("panic", code, f"{shown_exit(code)}: {first}", err, outputs)
    if not asked:
        return Run("built" if code == 0 else "not built" if code == 1 else "void", code, f"exit {code}", err, outputs)
    if text is not None and last_line(text).startswith("// nodes "):
        return Run("dumped", code, text, err, outputs)
    if text is None and code in (1, 2):
        return Run("not built", code, f"exit {code}: the program does not build", err, outputs)
    return Run("void", code, f"exit {code} and {'no dump' if text is None else 'an incomplete dump'}", err, outputs)


def as_record(run):
    """A dump as a record of the suite: VOID unless a whole dump of a build that ended well."""
    if run.verdict == "dumped" and run.code == 0:
        return "record", run.text
    if run.verdict == "dumped":
        return "void", f"exit {run.code} after the dump"
    return ("panic" if run.verdict == "panic" else "void"), run.text


def record_name(program, mode, form):
    return f"{program} {mode} {form}"


def parse_expected(text):
    """expected.txt's records by name, and its malformed or repeated headers."""
    records, problems, name = {}, [], None
    for line in text.splitlines(keepends=True):
        if line.startswith("=== "):
            name = line[4:].rstrip("\n")
            if not name or name.strip() != name:
                problems.append(f"a malformed header {line.rstrip()!r}")
            if name in records:
                problems.append(f"{name}: recorded twice")
            records[name] = ""
        elif name is None:
            problems.append(f"a line before any record: {line.rstrip()!r}")
        else:
            records[name] += line
    return records, problems


def judge(expected_text, observed, cells, work):
    """The red rows: every record made (`observed`, name to (verdict, text)) against expected.txt's, `cells` the
    programs and cells of the suite, each of which must have its records listed."""
    listed, problems = parse_expected(expected_text)
    reds = [f"expected.txt: {p}" for p in problems]
    held = {name.split(" ")[0] for name in listed}
    for cell in cells:
        if cell not in held:
            reds.append(f"{cell}: not listed in expected.txt (no record of it)")
    for name, (verdict, text) in sorted(observed.items()):
        if verdict != "record":
            reds.append(f"{name}: {verdict.upper()} {text}")
            continue
        leak = IDS.search(text) or ABSOLUTE.search(text)
        if leak or str(work) in text:
            reds.append(f"{name}: the record holds an id or a path of the run ({leak.group(0) if leak else work})")
        if name.split(" ")[0] not in held:
            continue
        if name not in listed:
            reds.append(f"{name}: no record in expected.txt")
        elif listed[name] != text:
            want, got = listed[name].splitlines(), text.splitlines()
            at = next((i for i, (a, b) in enumerate(zip(want, got)) if a != b), min(len(want), len(got)))
            reds.append(f"{name}: differs at line {at + 1}: expected {want[at] if at < len(want) else '<end>'!r}, "
                        f"made {got[at] if at < len(got) else '<end>'!r}")
    for name in sorted(set(listed) - set(observed)):
        reds.append(f"{name}: a record of no cell of the suite")
    return reds


def pairs_apart(observed, pairs=None):
    """The red rows of the pairs (PAIRS): for each mode and form both are recorded in, the two records must differ
    with each one's own file name taken out of it (the dump names its unit's file), and both must be whole records."""
    reds = []
    for one, two in pairs or PAIRS:
        for name in sorted(n for n in observed if n.split(" ")[0] == one):
            other = two + name[len(one):]
            a, b = observed.get(name), observed.get(other)
            if not a or not b or a[0] != "record" or b[0] != "record":
                reds.append(f"{name}: the pair {one} and {two}: not both recorded ({a and a[0]}, {b and b[0]})")
            elif a[1].replace(f"{one}.scala", "<cell>") == b[1].replace(f"{two}.scala", "<cell>"):
                reds.append(f"{name}: the pair {one} and {two}: the same dump, where the programs differ")
    return reds


def labels_unseen(observed, labels=None):
    """The red rows of the root labels (roots.tsv's `root` lines, `roots.labels`) that start no line of any record: a
    root of the dump's list that no program of the suite shows is a root no record holds to its print."""
    lines = set()
    for verdict, text in observed.values():
        if verdict == "record":
            for line in text.splitlines():
                line = line.strip()
                line = line[2:] if line.startswith("# ") else line
                lines.add(line.split("  @", 1)[0])
    pending = labels if labels is not None else root_labels(read_verdicts(VERDICTS)[0])
    return [f"roots.tsv's label `{label}` starts no line of any record" for label, rx in sorted(pending.items())
            if not any(rx.fullmatch(line) for line in lines)]


def programs_of(directory):
    return sorted(p.stem for p in directory.glob("*.scala"))


def cells_of(directory):
    """The cells of a directory, each file under it by its path from it without the extension."""
    return sorted(str(p.relative_to(directory).with_suffix("")) for p in directory.rglob("*.scala"))


def targets():
    """The programs whose records the suite holds, each with its directory and its records: every program of
    programs/, and every cell of cells/ but the inputs SUPPORT names, each with the records CELLS names for it or
    RECORDS. A cell added to the directory is a target whatever the map says: its records are made, and held to
    expected.txt."""
    return ([(p, HERE / "programs", RECORDS) for p in programs_of(HERE / "programs")]
            + [(c, HERE / "cells", CELLS.get(c, RECORDS)) for c in cells_of(HERE / "cells") if c not in SUPPORT])


def var_counts(texts):
    """The dumps' counts of the nodes whose type holds an inference variable, summed: instantiated ones alone, an open
    one, and both by kind; None where a dump's last line holds no count."""
    total, kinds = [0, 0], {}
    for text in texts:
        m = VARS.search(last_line(text))
        if not m:
            return None
        total[0] += int(m.group(1))
        total[1] += int(m.group(2))
        for part in (m.group(3) or "").split(", ") if m.group(3) else []:
            kind, counts = part.rsplit(" ", 1)
            i, o = counts.split("/")
            k = kinds.setdefault(kind, [0, 0])
            k[0] += int(i)
            k[1] += int(o)
    return total, kinds


def shown_counts(counts):
    if counts is None:
        return "a dump without the count"
    (i, o), kinds = counts
    by_kind = ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(kinds.items()))
    return f"instantiated/open {i}/{o}" + (f" ({by_kind})" if by_kind else "")


def records(binary, work, jobs):
    """Every record of the suite, by name: the programs' and the cells'."""
    wanted = {record_name(p, mode, form): (mode, form, [f"{p}.scala"], cwd) for p, cwd, modes in targets() for mode, form in modes}
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        made = pool.map(lambda w: dump(binary, w[0], w[2], w[3], work, form=w[1]), wanted.values())
        observed = {name: as_record(run) for name, run in zip(wanted, made)}
    observed.update(to_stdout(binary, work, observed.get(record_name("U", "products", "tree"))))
    observed.update(two_modules(binary, work))
    observed.update(type_error(binary, work))
    observed.update(not_taken(binary, work))
    return observed


def to_stdout(binary, work, record):
    """The dump to stdout (`-`): U's, the same text as its record in a file."""
    name = record_name("Stdout", "products", "tree")
    run_dir = Path(tempfile.mkdtemp(dir=work))
    args = [str(binary)] + [a.format(work=run_dir) for a in MODES["products"]] + ["U.scala", SPELLING["to"].format("-")]
    try:
        code, why, stdout, _ = launch(args, HERE / "programs", LIMIT)
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)
    if code is None:
        return {name: ("void", why)}
    if code != 0 or record is None or record[0] != "record":
        return {name: ("panic" if crashed(code) else "void", f"{shown_exit(code)}, the file's record {record and record[0]}")}
    same = stdout.decode("utf-8", "replace") == record[1]
    return {name: ("record", f"exit 0\nthe same as U's dump to a file: {'yes' if same else 'no'}\n")}


# The records whose library built (`two_modules`): its test passes by them (`tests_of`).
LIBRARY_BUILT = []


def two_modules(binary, work):
    """A client built against a library's products: its inline body's nodes come from a file the build does not hold."""
    cells = HERE / "cells"
    names = [record_name("TwoModules", "products", form) for form in ("tree", "nodes")]
    library = dump(binary, "products", ["lib/L.scala"], cells, work, asked=False)
    if library.verdict != "built" or not library.outputs[0]:
        return {n: ("void", f"the library's build: {library.text}") for n in names}
    LIBRARY_BUILT.append(names[0])
    lib = Path(tempfile.mkdtemp(dir=work)) / "lib"
    for path, data in library.outputs[0].items():
        (lib / path).parent.mkdir(parents=True, exist_ok=True)
        (lib / path).write_bytes(data)
    return {n: as_record(dump(binary, "products", ["--classpath", lib, "Client.scala"], cells, work, form=form))
            for n, form in zip(names, ("tree", "nodes"))}


def type_error(binary, work):
    """A program that does not type: the diagnostics and the exit the build has without the option, and no dump."""
    cells = HERE / "cells"
    asked = dump(binary, "products", ["TypeError.scala"], cells, work)
    plain = dump(binary, "products", ["TypeError.scala"], cells, work, asked=False)
    name = record_name("TypeError", "products", "tree")
    if asked.verdict not in ("not built", "dumped", "void") or asked.code is None:
        return {name: ("panic" if asked.verdict == "panic" else "void", asked.text)}
    text = (f"exit {asked.code}\n"
            f"dump written: {'yes' if asked.verdict == 'dumped' or 'incomplete' in asked.text else 'no'}\n"
            f"diagnostics and exit as without the option: {'yes' if (plain.code, plain.err) == (asked.code, asked.err) else 'no'}\n"
            + asked.err)
    return {name: ("record", text)}


def usages(binary, work):
    """Each command's usage as it prints it (USAGES), by the command's name; a usage that cannot be read is VOID."""
    found, void = {}, []
    for name, args, stream in USAGES:
        code, why, stdout, stderr = launch([binary] + args, work, REFUSAL_LIMIT)
        text = (stdout if stream == "stdout" else stderr).decode("utf-8", "replace")
        if code is None or crashed(code) or not text.strip():
            void.append(f"{name}'s usage: {why or shown_exit(code)}")
        else:
            found[name] = text
    return found, void


def shown_refusal(stderr, found):
    """A refusal's stream as a record: its lines before the usage it ends with, then that usage by its command's name
    (the longest of USAGES it ends with); the whole stream where it ends with none."""
    ends = sorted(((len(u), n) for n, u in found.items() if stderr.endswith(u)), reverse=True)
    if not ends:
        return stderr + ("" if stderr.endswith("\n") else "\n") + "then no usage of a command\n"
    size, name = ends[0]
    return stderr[:-size] + f"then the usage of `{name}`\n"


def not_taken(binary, work):
    """Each command that never reaches the dump given the dump's option (NOT_TAKEN), and the option itself malformed
    (a form other than `nodes`, a form without the file): the exit, the stream's refusal before its usage, and whether
    a dump was written."""
    out = {}
    found, void = usages(binary, work)
    cases = {n: (args, [SPELLING["to"]]) for n, args in NOT_TAKEN.items()}
    cases["malformed"] = (["compiler", "check", "U.scala"], [SPELLING["to"], SPELLING["nodes"].replace("nodes", "records")])
    cases["format-alone"] = (["compiler", "check", "U.scala"], [SPELLING["nodes"]])
    for name, (args, options) in cases.items():
        record = record_name(f"refused-{name}", "-", "-")
        if void:
            out[record] = ("void", "; ".join(void))
            continue
        run_dir = Path(tempfile.mkdtemp(dir=work))
        target = run_dir / "dump.txt"
        argv = [binary] + [a.format(work=run_dir) for a in args] + [o.format(target) for o in options]
        code, why, _, stderr = launch(argv, HERE / "programs", REFUSAL_LIMIT)
        written = target.exists()
        shutil.rmtree(run_dir, ignore_errors=True)
        if code is None or crashed(code):
            out[record] = ("panic" if code else "void", why or f"{shown_exit(code)}: {stderr.decode('utf-8', 'replace')[:200]}")
            continue
        out[record] = ("record", f"exit {code}\n{shown_refusal(stderr.decode('utf-8', 'replace'), found)}"
                                 f"dump written: {'yes' if written else 'no'}\n")
    return out


def outputs_alike(binary, work, jobs):
    """The red rows of each program of the suite whose products differ with the dump asked for and without it, or
    are not made on either side: a JVM build's where its records are a JVM build's, and a Scala.js module's check
    build's; and each comparison's test (`<program>@<mode>-alike`) with its red row or None."""
    def one(target):
        program, cwd, modes = target
        tests = {}
        for mode in [m for m in ("products", "js-products") if m != "products" or ("products", "tree") in modes]:
            plain = dump(binary, mode, [f"{program}.scala"], cwd, work, asked=False)
            with_dump = dump(binary, mode, [f"{program}.scala"], cwd, work)
            row = None
            if plain.verdict != "built" or with_dump.verdict != "dumped" or with_dump.code != 0 or not plain.outputs[0] \
                    or not with_dump.outputs[0]:
                row = f"{program} {mode}: VOID: without the dump {plain.text}, with it {with_dump.verdict} {with_dump.code}"
            elif plain.outputs != with_dump.outputs:
                row = f"{program} {mode}: the products differ with the dump asked for"
            tests[f"{program}@{mode}-alike"] = row
        return tests
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        tests = {k: v for ts in pool.map(one, targets()) for k, v in ts.items()}
    return [r for r in tests.values() if r], len(targets()), tests


def write_expected(observed):
    bad = {n: v for n, v in observed.items() if v[0] != "record"}
    for n, (verdict, why) in sorted(bad.items()):
        print(f"FAIL {n}: {verdict.upper()} {why}")
    if bad:
        sys.exit("typed-tree: expected.txt not written: a record is VOID")
    EXPECTED.write_text("".join(f"=== {name}\n{observed[name][1]}" for name in sorted(observed)), encoding="utf-8")
    print(f"typed-tree: wrote {len(observed)} records to {EXPECTED.relative_to(ROOT)}")


def fails_alike(binary, mode, sources, cwd, work, run, threads=None, flags=()):
    """Whether a run that failed (no dump, or a build that failed after it) fails as the same run without the option
    does, by its exit and its diagnostics: the compiler's own failure, not the dump's."""
    plain = dump(binary, mode, sources, cwd, work, threads=threads, asked=False, flags=flags)
    return plain.verdict != "panic" and (plain.code, plain.err) == (run.code, run.err)


# workers.tsv: the programs whose check dumps differ between one worker and eight, a line each: the program, the
# digest (sha256) of its dump at one worker, its dump's at eight, the mechanism that makes them differ and the part it
# belongs to. A listed difference is satisfied by that difference alone: under a line of one form, equal dumps are red,
# and so is a dump at eight that is not the line's.
# Where which dump eight workers make follows the schedule, the line is of more than one form:
# `schedule:<digest>=<count>,<digest>=<count>[,...]` (SCHEDULE, then two or more forms, each with the number of the
# census's runs that made it). Such a line is written by the census leg alone (`--census`), never by hand and never by
# a check run; its forms are what the compiler does today and no more. The one-worker dump may be one of them. A dump
# at eight that is none of them is red, and a red in a hosted run is read (the run's dump is kept) and entered by a
# census, not rerun until green. Every such line names, as its mechanism, the list line of the mechanism that makes it
# (SCHEDULE_MECHANISM), whose part runs the census at its Ready and takes these lines as its cells. The census's
# record of each (census.tsv: its batches, sealed by their own digest) stands beside it, and the line's counts are its
# totals. Every run prints the count of such lines and the list line they name; the count grows only by a census.
SCHEDULE = "schedule"
SCHEDULE_MECHANISM = ("burn-down line 451: an inline definition typed more than once where dotty types it once "
                      "(PrepareInlineable's one tree), the winner a race at more than one worker")
CENSUS = HERE / "census.tsv"
# The census: batches of CENSUS_BATCH runs at eight workers, the first CENSUS_SHAKEN of each under TEQ_SHAKE (a seed
# a run), until two batches in a row add no form, at most CENSUS_MAX batches.
CENSUS_BATCH, CENSUS_SHAKEN, CENSUS_MAX = 300, 100, 10
DIGEST = re.compile(r"[0-9a-f]{64}")


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def form_counts(field):
    """A line of more than one form's forms with their counts, by digest, or None: `schedule:<digest>=<count>,...`, two
    forms or more, each digest once, each count a positive number."""
    if not field.startswith(SCHEDULE + ":"):
        return None
    out = {}
    for f in field[len(SCHEDULE) + 1:].split(","):
        d, sep, n = f.partition("=")
        if not sep or not DIGEST.fullmatch(d) or not n.isdigit() or int(n) < 1 or d in out:
            return None
        out[d] = int(n)
    return out if len(out) >= 2 else None


def eight_forms(field):
    """The digests a line names for the dump at eight workers, or None for a field that names none: one digest, or a
    line of more than one form's (`form_counts`)."""
    if DIGEST.fullmatch(field):
        return [field]
    counts = form_counts(field)
    return sorted(counts) if counts else None


def census_seal(program, one, batches):
    """The digest a census record is sealed by: of its program, its one-worker digest and its batches as written."""
    return digest(f"{program}\t{one}\t{batches}")


def census_text(program, one, batches):
    """A census record's line: the program, the one-worker digest, the batches (each `<digest>=<count>,...`, `;` between
    batches), its seal."""
    written = ";".join(",".join(f"{d}={n}" for d, n in sorted(b.items())) for b in batches)
    return f"{program}\t{one}\t{written}\t{census_seal(program, one, written)}\n"


def read_census(text):
    """census.tsv's records by program, (the one-worker digest, its batches as maps of digest to count), and the lines
    refused: malformed, repeated, or whose seal is not their record's (a count edited by hand)."""
    records, problems = {}, []
    for n, line in enumerate(text.splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        batches = []
        if len(fields) == 4 and DIGEST.fullmatch(fields[1]):
            for b in fields[2].split(";"):
                counts = {}
                for f in b.split(","):
                    d, sep, k = f.partition("=")
                    if sep and DIGEST.fullmatch(d) and k.isdigit() and int(k) > 0 and d not in counts:
                        counts[d] = int(k)
                    else:
                        counts = None
                        break
                if not counts:
                    batches = None
                    break
                batches.append(counts)
        if len(fields) != 4 or not batches:
            problems.append(f"census.tsv line {n}: malformed: {line[:100]!r}")
        elif fields[3] != census_seal(fields[0], fields[1], fields[2]):
            problems.append(f"census.tsv line {n}: {fields[0]}: its seal is not its record's (a count edited by hand)")
        elif fields[0] in records:
            problems.append(f"census.tsv: {fields[0]} recorded twice")
        else:
            records[fields[0]] = (fields[1], batches)
    return records, problems


def census_verdict(one, batches):
    """What a census's batches write, as `--census` decides it: (the field of the program's line, or None, and why).
    `continue` while no two batches in a row have added no form and fewer than CENSUS_MAX ran; none after CENSUS_MAX
    batches still adding forms; none where the only form is the one-worker dump (no difference: its line goes); a
    line of one form where one other form alone was seen; else a line of more than one form with each form's total."""
    seen, added = set(), []
    for b in batches:
        added.append(set(b) - seen)
        seen |= set(b)
    if not (len(added) >= 3 and not added[-1] and not added[-2]):
        if len(batches) < CENSUS_MAX:
            return None, "continue"
        return None, f"{len(batches)} batches and a form still added in the last two: no line written"
    totals = {}
    for b in batches:
        for d, n in b.items():
            totals[d] = totals.get(d, 0) + n
    if set(totals) == {one}:
        return None, f"its only form in {sum(totals.values())} runs at eight workers is its one-worker dump: no difference, no line"
    if len(totals) == 1:
        return next(iter(totals)), "one form, not the one-worker dump"
    return SCHEDULE + ":" + ",".join(f"{d}={totals[d]}" for d in sorted(totals)), "more than one form"


def census_check(listed, records):
    """The lines of more than one form against the census's records: each has its record, its counts the record's
    totals as `census_verdict` writes them, its one-worker digest the record's, and as its mechanism the list line
    SCHEDULE_MECHANISM; a record of no such line is refused. (red rows, the count line every run prints)."""
    reds = []
    many = {name: line for name, line in listed.items() if form_counts(line[1])}
    for name, line in sorted(many.items()):
        if line[2] != SCHEDULE_MECHANISM:
            reds.append(f"{name}: a line of more than one form that does not name the list line of its mechanism")
        record = records.get(name)
        if record is None:
            reds.append(f"{name}: a line of more than one form with no census record (written by hand)")
            continue
        field, why = census_verdict(*record)
        if record[0] != line[0] or field != line[1]:
            reds.append(f"{name}: a line of more than one form that is not its census's ({why})")
    for name in sorted(set(records) - set(many)):
        reds.append(f"{name}: a census record of no line of more than one form")
    return reds, (f"typed-tree workers.tsv: {len(many)} lines of more than one form, each written by the census and "
                  f"naming the list line \"{SCHEDULE_MECHANISM}\"")


def case_flags(path):
    """A case's own flags, its first `// teq:` line's words, as tests/run.sh gives them."""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if line.startswith("// teq: "):
            return line[len("// teq: "):].split()
    return []


def read_workers(text):
    """workers.tsv's lines by program, (one, eight, mechanism, part), and its malformed or repeated lines."""
    lines, problems = {}, []
    for n, line in enumerate(text.splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 5 or not all(fields) or not DIGEST.fullmatch(fields[1]) or eight_forms(fields[2]) is None:
            problems.append(f"workers.tsv line {n}: malformed: {line[:120]!r}")
        elif fields[0] in lines:
            problems.append(f"workers.tsv: {fields[0]} listed twice")
        else:
            lines[fields[0]] = tuple(fields[1:])
    return lines, problems


def judge_workers(listed, observed, programs):
    """The red rows of the check at one worker and at eight: `observed` the programs dumped at both counts, by name
    (one's text, eight's text), `programs` every program the run covers. A program whose dumps differ and is not
    listed; a listed program whose dumps are equal (its difference is gone), whose digest at one worker is not the
    line's, whose dump at eight is none of the forms its line names (a line that names none, as a bare SCHEDULE, is
    red whatever eight made), or that the run covers and did not dump at both counts; and a line of no program the
    run covers."""
    reds = []
    for name, (one, eight) in sorted(observed.items()):
        line = listed.get(name)
        if line is None:
            if one != eight:
                reds.append(f"{name}: the check's dumps at one worker and at eight differ, not listed in workers.tsv")
            continue
        forms = eight_forms(line[1])
        if one == eight and not (forms and len(forms) > 1 and digest(one) in forms):
            reds.append(f"{name}: listed in workers.tsv, its dumps at one worker and at eight equal")
        elif digest(one) != line[0]:
            reds.append(f"{name}: listed in workers.tsv, a dump's digest changed (one worker {digest(one)[:12]})")
        elif forms is None:
            reds.append(f"{name}: listed in workers.tsv with no form of the dump at eight ({line[1][:30]!r})")
        elif digest(eight) not in forms:
            reds.append(f"{name}: listed in workers.tsv, a dump's digest changed (eight workers {digest(eight)[:12]}, none of "
                        f"the line's {len(forms)} form{'s' if len(forms) > 1 else ''})")
    for name in sorted(set(listed) - set(observed)):
        reds.append(f"{name}: listed in workers.tsv, " + ("not dumped at both counts" if name in programs else "a program the run does not cover"))
    return reds


def workers_corpus():
    files = sorted(CORPUS.glob("*.scala"))
    return files if WORKERS_CORPUS is None else files[:WORKERS_CORPUS]


def inputs_missing(ledger=True):
    """The red rows of the inputs the legs over tests/cases need: the corpus (absent, or holding fewer one-file
    programs than the legs take) and, with `ledger`, workers.tsv (absent). A leg over no program is no pass of it."""
    reds = []
    if not CORPUS.is_dir():
        reds.append(f"the corpus {CORPUS.name}: absent")
    elif len(list(CORPUS.glob("*.scala"))) < CORPUS_SIZE:
        reds.append(f"the corpus {CORPUS.name}: {len(list(CORPUS.glob('*.scala')))} one-file programs, fewer than the "
                    f"{CORPUS_SIZE} its legs take")
    if ledger and not WORKERS.is_file():
        reds.append(f"{WORKERS.name}: absent")
    return reds


def check_workers(binary, work, jobs, files, eights=1):
    """Each program's check at one worker and its checks at eight (`eights` of them, or as many as `eights` gives its
    name), with its own flags: (the run at one, the runs at eight) by name."""
    def one(f):
        flags = case_flags(f)
        n = eights.get(f.stem, 1) if isinstance(eights, dict) else eights
        at_one = dump(binary, "check", [f.name], CORPUS, work, threads=1, flags=flags)
        return at_one, [dump(binary, "check", [f.name], CORPUS, work, threads=8, flags=flags) for _ in range(n)]
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return dict(zip((f.stem for f in files), pool.map(one, files)))


def workers_written(binary, work, jobs):
    """workers.tsv with the digests TEQ's dumps have now, of the lines it lists (a line is added or taken away by hand,
    with its mechanism and part): (the problems that refuse it, its text or None, its lines). Each listed program is
    checked at one worker and at eight, twice at eight for a line of one form, which must agree, and SCHEDULE_RUNS
    times for a schedule's line, which must show two forms or more, each then named. Refused: the inputs missing
    (`inputs_missing`), a listed program not dumped at both counts or whose dump at eight equals its dump at one in
    any run (its difference is gone), a program not listed whose dumps differ, and a line of no program."""
    problems = inputs_missing()
    if problems:
        return problems, None, 0
    text = WORKERS.read_text(encoding="utf-8")
    listed, problems = read_workers(text)
    files = workers_corpus()
    runs = check_workers(binary, work, jobs, files, eights=2)
    fields = {}
    for name, (a, eights) in sorted(runs.items()):
        dumped = all(r.verdict == "dumped" and r.code == 0 for r in (a, *eights))
        texts = sorted({r.text for r in eights}) if dumped else []
        line = listed.get(name)
        if line is None:
            if any(t != a.text for t in texts):
                problems.append(f"{name}: the check's dumps at one worker and at eight differ, not listed")
        elif not dumped:
            problems.append(f"{name}: listed, not dumped at both counts ({a.verdict} {a.code}, {eights[0].verdict} {eights[0].code})")
        elif form_counts(line[1]):
            # the census's line: kept as it is, its one-worker dump and the dumps at eight held to it
            forms = eight_forms(line[1])
            if digest(a.text) != line[0] or any(digest(t) not in forms for t in texts):
                problems.append(f"{name}: a line of more than one form the compiler no longer makes (its one-worker dump or a "
                                f"form at eight not the line's): a census writes it again (`--census {name}`)")
            else:
                fields[name] = (line[0], line[1])
        elif a.text in texts:
            problems.append(f"{name}: listed, its dumps at one worker and at eight equal")
        elif len(texts) > 1:
            problems.append(f"{name}: a line of one form, its {len(eights)} runs at eight workers differ (a line of more than "
                            f"one form is written by the census, `--census {name}`)")
        else:
            fields[name] = (digest(a.text), digest(texts[0]))
    problems += [f"{name}: listed, a program the run does not cover" for name in sorted(set(listed) - set(runs))]
    if problems:
        return problems, None, 0
    out = []
    for line in text.splitlines(keepends=True):
        parts = line.rstrip("\n").split("\t")
        if line.startswith("#") or not line.strip():
            out.append(line)
        else:
            out.append("\t".join([parts[0], *fields[parts[0]]] + parts[3:]) + "\n")
    return [], "".join(out), len(fields)


def census(binary, work, jobs, names):
    """`--census <program,...>`: each named program of the corpus checked at one worker, then in batches of
    CENSUS_BATCH at eight workers (the first CENSUS_SHAKEN of each under `TEQ_SHAKE`, a seed a run) until two batches in
    a row add no form, at most CENSUS_MAX; each batch printed. Its line written as `census_verdict` decides (a line of
    more than one form with the list line SCHEDULE_MECHANISM as its mechanism and its record in census.tsv; a line of
    one form; none), the other lines and records kept. Refused: the inputs missing, a name of no program of the corpus
    or not listed, and a run at either count that is not a whole dump of exit 0."""
    problems = inputs_missing()
    if problems:
        return problems
    text = WORKERS.read_text(encoding="utf-8")
    listed, problems = read_workers(text)
    records, more = read_census(CENSUS.read_text(encoding="utf-8") if CENSUS.exists() else "")
    problems += more
    files = {f.stem: f for f in workers_corpus()}
    problems += [f"{n}: no program of the corpus" for n in names if n not in files]
    problems += [f"{n}: not listed in workers.tsv (a line is added by hand, with its mechanism and part)" for n in names if n not in listed]
    if problems:
        return problems
    written = {}
    for name in names:
        f = files[name]
        flags = case_flags(f)
        a = dump(binary, "check", [f.name], CORPUS, work, threads=1, flags=flags)
        if a.verdict != "dumped" or a.code != 0:
            problems.append(f"{name}: at one worker {a.verdict} {a.code}")
            continue
        one, batches, start = digest(a.text), [], 1
        while True:
            def run(i, base=start):
                prefix = ["env", f"TEQ_SHAKE={base + i}"] if i < CENSUS_SHAKEN else []
                return dump(binary, "check", [f.name], CORPUS, work, threads=8, flags=flags, prefix=prefix)
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                runs = list(pool.map(run, range(CENSUS_BATCH)))
            start += CENSUS_SHAKEN
            bad = [r for r in runs if r.verdict != "dumped" or r.code != 0]
            if bad:
                problems.append(f"{name}: batch {len(batches) + 1}: {len(bad)} runs at eight not a whole dump of exit 0 ({bad[0].verdict} {bad[0].text[:80]})")
                break
            counts = {}
            for r in runs:
                counts[digest(r.text)] = counts.get(digest(r.text), 0) + 1
            batches.append(counts)
            print(f"typed-tree census: {name}: batch {len(batches)}: " + ", ".join(
                f"{'the one-worker dump' if d == one else d[:12]} {n}" for d, n in sorted(counts.items(), key=lambda x: -x[1])), flush=True)
            field, why = census_verdict(one, batches)
            if why != "continue":
                print(f"typed-tree census: {name}: {why}", flush=True)
                written[name] = (one, batches, field)
                break
    if problems:
        return problems
    out = []
    for line in text.splitlines(keepends=True):
        parts = line.rstrip("\n").split("\t")
        if line.startswith("#") or not line.strip() or parts[0] not in written:
            out.append(line)
            continue
        one, batches, field = written[parts[0]]
        if field is None:
            continue
        mechanism, part = (SCHEDULE_MECHANISM, parts[4]) if form_counts(field) else (parts[3], parts[4])
        out.append("\t".join([parts[0], one, field, mechanism, part]) + "\n")
    keep = [l for l in (CENSUS.read_text(encoding="utf-8").splitlines(keepends=True) if CENSUS.exists() else [])
            if l.startswith("#") or not l.strip() or l.split("\t")[0] not in written]
    if not any(l.startswith("#") for l in keep):
        keep.insert(0, "# The census's records (run.py --census): a program, its one-worker digest, its batches at eight workers\n"
                       "# (each form's digest with its count, `;` between batches), the record's seal. Written by the census alone.\n")
    keep += [census_text(n, one, batches) for n, (one, batches, field) in sorted(written.items()) if field and form_counts(field)]
    WORKERS.write_text("".join(out), encoding="utf-8")
    CENSUS.write_text("".join(keep), encoding="utf-8")
    return []


def write_workers(binary, work, jobs):
    """workers.tsv written (`workers_written`), or refused, each problem named."""
    problems, text, n = workers_written(binary, work, jobs)
    for p in problems:
        print(f"FAIL {p}")
    if problems:
        sys.exit("typed-tree: workers.tsv not written")
    WORKERS.write_text(text, encoding="utf-8")
    print(f"typed-tree: wrote the digests of {n} lines to {WORKERS.relative_to(ROOT)}")


def whole(binary, work, jobs, legs, span):
    """The legs over the first 300 one-file programs of tests/cases: their red rows and their count lines."""
    files = sorted(CORPUS.glob("*.scala"))[:CORPUS_SIZE][span[0]:span[1]]
    reds, lines = inputs_missing(ledger=False), []

    def place(mode, f):
        # The interpreter runs the program: in a directory of its own, the source by its absolute path.
        return ([f], Path(tempfile.mkdtemp(dir=work))) if mode == "interp" else ([f.name], CORPUS)

    def runs(mode, threads=None, asked=True):
        def one(f):
            sources, cwd = place(mode, f)
            return dump(binary, mode, sources, cwd, work, threads=threads, asked=asked)
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            return dict(zip((f.stem for f in files), pool.map(one, files)))

    def own(mode, name, run, threads=None):
        sources, cwd = place(mode, CORPUS / f"{name}.scala")
        return fails_alike(binary, mode, sources, cwd, work, run, threads)

    def failed(run, mode):
        # The interpreter's program's own exit too: it fails as the same run without the dump, or the run is red.
        return run.verdict == "not built" or (run.verdict == "dumped" and run.code != 0)

    def no_panic(mode, results, threads=None):
        counts = {"dumped": 0, "not built": 0, "panic": 0, "void": 0}
        failing = []
        for name, r in results.items():
            counts[r.verdict] += 1
            if r.verdict in ("panic", "void"):
                reds.append(f"{name}: {mode}: {r.verdict.upper()} {r.text}")
            elif failed(r, mode):
                if own(mode, name, r, threads):
                    failing.append(name)
                else:
                    reds.append(f"{name}: {mode}: fails with the dump asked for otherwise than without it ({shown_exit(r.code)})")
        return counts, failing

    def alike(mode, results, index):
        """The outputs of the programs built with the dump, against the same build without it."""
        plain = runs(mode, threads=1 if mode in at_one else None, asked=False)
        same = 0
        for name, r in results.items():
            if r.verdict == "dumped" and r.code == 0:
                # Both artifacts are made before their bytes are compared: none on either side is no equality.
                lacking = [side for side, o in (("with the dump", r.outputs[index]), ("without it", plain[name].outputs[index])) if not o]
                if plain[name].verdict != "built" or lacking:
                    reds.append(f"{name}: {mode}: the outputs not made {' nor '.join(lacking) or ''} ({plain[name].verdict} without the dump)")
                elif plain[name].outputs[index] == r.outputs[index]:
                    same += 1
                else:
                    reds.append(f"{name}: {mode}: the outputs differ with the dump asked for")
        return same

    # The runs at one worker, which the legs of no panic reuse: a JVM build with products and a JavaScript build.
    at_one = {mode: runs(mode, threads=1) for mode in ("products", "js") if "determinism" in legs or mode in legs}
    if "determinism" in legs:
        for mode, what in (("products", "a JVM build with products"), ("js", "a JavaScript build")):
            at_eight = runs(mode, threads=8)
            dumped = equal = 0
            failing = []
            for name, a in at_one[mode].items():
                b = at_eight[name]
                if a.verdict == "dumped" and b.verdict == "dumped":
                    dumped += 1
                    if a.text == b.text:
                        equal += 1
                    else:
                        reds.append(f"{name}: {mode}: the dumps at one worker and at eight differ")
                for r, t in ((a, 1), (b, 8)):
                    if r.verdict in ("panic", "void"):
                        reds.append(f"{name}: {mode} at {t}: {r.verdict.upper()} {r.text}")
                if (failed(a, mode) or failed(b, mode)) and {a.verdict, b.verdict} <= {"dumped", "not built"}:
                    if all(own(mode, name, r, t) for r, t in ((a, 1), (b, 8)) if failed(r, mode)):
                        failing.append(name if a.verdict == b.verdict else f"{name} ({a.verdict} at one worker, {b.verdict} at eight)")
                    else:
                        reds.append(f"{name}: {mode}: fails with the dump asked for otherwise than without it")
            lines.append(f"typed-tree determinism: {len(files)} programs by {what} at one worker and at eight: {dumped} "
                         f"dumped at both, {equal} equal; {len(failing)} failing, as without the dump (the compiler's "
                         f"own errors): {', '.join(failing) or 'none'}")
        # The suite's own programs, at one worker and at eight alike, each in its first record's mode.
        def own_pair(t):
            program, cwd, modes = t
            return (program, modes[0][0], dump(binary, modes[0][0], [f"{program}.scala"], cwd, work, threads=1),
                    dump(binary, modes[0][0], [f"{program}.scala"], cwd, work, threads=8))
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            pairs = list(pool.map(own_pair, targets()))
        own_equal = 0
        for name, mode, a, b in pairs:
            if a.verdict == b.verdict == "dumped" and a.code == b.code == 0 and a.text == b.text:
                own_equal += 1
            else:
                reds.append(f"{name}: the suite's program at one worker and at eight ({mode}): {a.verdict} {a.code}, "
                            f"{b.verdict} {b.code}" + (", the dumps differ" if a.verdict == b.verdict == "dumped" else ""))
        lines.append(f"typed-tree determinism: the suite's {len(pairs)} programs, each in its first record's mode, at one "
                     f"worker and at eight: {own_equal} equal")
    if "check-workers" in legs:
        reds_w, line = check_workers_leg(binary, work, jobs)
        reds += [r for r in reds_w if r not in reds]
        lines.append(line)
    for mode in ("check", "js", "products", "interp"):
        if mode not in legs:
            continue
        results = at_one[mode] if mode in at_one else runs(mode)
        counts, failing = no_panic(mode, results, threads=1 if mode in at_one else None)
        leaked = [name for name, r in results.items() if r.verdict == "dumped" and (IDS.search(r.text) or (mode != "interp" and ABSOLUTE.search(r.text)))]
        for name in leaked:
            reds.append(f"{name}: {mode}: the dump holds an id or a path of the run")
        line = (f"typed-tree no panic, {mode}: {len(files)} programs: {counts['dumped']} dumped, {counts['not built']} "
                f"not built, {counts['panic']} panicked or ended by a signal, {counts['void']} void; {len(failing)} failing "
                f"as without the dump; {len(leaked)} holding an id or a path")
        if mode in ("products", "js"):
            same = alike(mode, results, 0 if mode == "products" else 1)
            built = sum(1 for r in results.values() if r.verdict == "dumped" and r.code == 0)
            line += f"; outputs the same as without the dump: {same} of the {built} built"
        lines.append(line)
        if mode == "products":
            texts = [r.text for r in results.values() if r.verdict == "dumped"]
            lines.append(f"typed-tree inference variables, products: the nodes of {len(texts)} dumps whose type holds "
                         f"one, {shown_counts(var_counts(texts))}")
    return reds, lines


def check_workers_leg(binary, work, jobs):
    """The check at one worker and at eight over WORKERS_CORPUS, each program with its own flags, held to workers.tsv
    (`judge_workers`); a program that fails at a count fails as the same run without the dump. Its red rows and its
    count line."""
    files = workers_corpus()
    missing = inputs_missing()
    listed, reds = read_workers(WORKERS.read_text(encoding="utf-8") if WORKERS.is_file() else "")
    reds = missing + reds
    runs = check_workers(binary, work, jobs, files)
    observed, failing, equal = {}, [], 0
    for name, (a, (b,)) in sorted(runs.items()):
        for r, t in ((a, 1), (b, 8)):
            if r.verdict in ("panic", "void"):
                reds.append(f"{name}: check at {t}: {r.verdict.upper()} {r.text}")
        if a.verdict == b.verdict == "dumped" and a.code == b.code == 0:
            observed[name] = (a.text, b.text)
            equal += a.text == b.text
        elif {a.verdict, b.verdict} <= {"dumped", "not built"} and a.verdict == b.verdict:
            flags = case_flags(CORPUS / f"{name}.scala")
            if all(fails_alike(binary, "check", [f"{name}.scala"], CORPUS, work, r, t, flags) for r, t in ((a, 1), (b, 8))):
                failing.append(name)
            else:
                reds.append(f"{name}: check: fails with the dump asked for otherwise than without it")
        elif {a.verdict, b.verdict} <= {"dumped", "not built"}:
            reds.append(f"{name}: check: {a.verdict} (exit {a.code}) at one worker, {b.verdict} (exit {b.code}) at eight")
    reds += judge_workers(listed, observed, set(runs))
    held = sum(1 for name, (one, eight) in observed.items() if name in listed and one != eight
               and digest(one) == listed[name][0] and digest(eight) in (eight_forms(listed[name][1]) or []))
    schedule = sum(1 for name in observed if listed.get(name, ("", ""))[1].startswith(SCHEDULE))
    return reds, (f"typed-tree determinism: {len(files)} programs by a check at one worker and at eight, each with its "
                  f"own flags: {len(observed)} dumped at both, {equal} equal, {held} differing as workers.tsv lists them "
                  f"({schedule} of its lines naming the forms that follow the schedule); {len(failing)} failing at both, "
                  f"as without the dump")


# The kinds of the self-test's plants, each of which the suite requires at least one of (`main`).
PLANT_KINDS = ("records", "tools", "pairs", "labels", "workers", "workers.tsv", "writer", "cells", "signal", "corpus", "outputs", "roots", "census")
# A planted compiler of the self-test: writes a whole dump where one is asked (its body naming the worker count where
# `{threads}` is in it), a JavaScript file where `-o` names one and `{js}` asks it, then `{end}`.
PLANTED_COMPILER = """#!/usr/bin/env bash
out=; js=; threads=1; prev=
for a in "$@"; do
  case "$a" in --typed-tree=*) out=${{a#--typed-tree=}};; esac
  [ "$prev" = -o ] && js=$a
  [ "$prev" = --threads ] && threads=$a
  prev=$a
done
[ -n "$out" ] && printf 'def P.m()\\n  body{threads}\\n    Unit\\n// nodes 1; with no type 0; holding an inference variable, instantiated/open 0/0\\n' "$threads" > "$out"
{js}
{end}
"""


def planted_compiler(directory, name, threads=False, js=False, end="exit 0"):
    path = directory / name
    path.write_text(PLANTED_COMPILER.format(threads=" %s" if threads else "%.0s", js='[ -n "$js" ] && echo "main" > "$js"' if js else "",
                                    end=end))
    path.chmod(0o755)
    return path


def self_test(binary, work):
    """The plants, each a red the suite must show: the plants not red, and how many there are of each kind
    (PLANT_KINDS). A plant's own control, where it has one, is green, or the plant is missed."""
    global HERE, CORPUS, WORKERS, CORPUS_SIZE
    missed = []
    kinds = {k: 0 for k in PLANT_KINDS}
    text = "def U.m(x)  @U.scala:2:16\n  body\n    Local x(U.scala:2:18) : Int  @2:34-2:35\n// nodes 1; with no type 0; Local 1/0\n"
    sample = {"U products tree": ("record", text)}
    good = "=== U products tree\n" + text

    def red(what, expected_text, observed, cells, needle):
        kinds["records"] += 1
        reds = judge(expected_text, observed, cells, work)
        if not any(needle in r for r in reds):
            missed.append(f"{what}: {reds or 'no red row'}")

    if judge(good, sample, ["U"], work):
        missed.append(f"the control, a record equal to its expectation: {judge(good, sample, ['U'], work)}")
    red("a record changed", good.replace("Local 1/0", "Local 1/1"), sample, ["U"], "U products tree: differs")
    red("a program removed from the list", "", sample, ["U"], "U: not listed")
    red("a program of the suite with no record", good, {**sample, "V products tree": ("record", text)}, ["U", "V"], "V: not listed")
    red("a record of a listed program not made", good + "=== U check tree\n", sample, ["U"], "U check tree: a record of no cell")
    red("a listed program's record missing", good, {**sample, "U check tree": ("record", text)}, ["U"], "U check tree: no record")
    red("a record twice", good + good, sample, ["U"], "recorded twice")
    red("a malformed header", "=== \n" + good, sample, ["U"], "malformed header")
    red("a record of no cell", good + "=== W products tree\nx\n", sample, ["U"], "W products tree: a record of no cell")
    red("an id in a record", good, {"U products tree": ("record", text.replace("Int ", "TypeId(3) "))}, ["U"], "an id or a path")
    red("a path of the run", good, {"U products tree": ("record", text.replace("@U.scala", f"@{work}/U.scala"))}, ["U"], "an id or a path")
    red("an absolute path", good, {"U products tree": ("record", text.replace("@U.scala", "@/x/U.scala"))}, ["U"], "an id or a path")
    red("an absolute path in a local's place", good, {"U products tree": ("record", text.replace("x(U.scala", "x(/x/U.scala"))}, ["U"], "an id or a path")
    red("an absolute path in a unit's line", good, {"U products tree": ("record", "unit /x/U.scala, package <empty>\n" + text)}, ["U"], "an id or a path")
    red("a VOID record", good, {"U products tree": ("void", "exit 2 and no dump")}, ["U"], "VOID")
    # The pairs: two records that differ are apart (the control); the same dump, or one of them not made, is red.
    pair = [("UOne", "UTwo")]
    one_text, two_text = text.replace("U.scala", "UOne.scala"), text.replace("U.scala", "UTwo.scala")
    if pairs_apart({"UOne check tree": ("record", one_text), "UTwo check tree": ("record", two_text.replace("Int", "Long"))}, pair):
        missed.append("the pairs' control, two records that differ")
    for what, observed in (("a pair's two records the same", {"UOne check tree": ("record", one_text), "UTwo check tree": ("record", two_text)}),
                           ("a pair's other record not made", {"UOne check tree": ("record", one_text)})):
        kinds["pairs"] += 1
        if not pairs_apart(observed, pair):
            missed.append(f"{what}: no red row")
    # The root labels: a label a record's line starts is seen (the control); one no record shows is red.
    labels = {"def <member>(<params>)": re.compile(r"def .*?\(.*?\)"), "quote <n>": re.compile(r"quote .*?")}
    if labels_unseen({"U products tree": ("record", text + "quote 0\n")}, labels):
        missed.append(f"the labels' control: {labels_unseen({'U products tree': ('record', text + 'quote 0' + chr(10))}, labels)}")
    kinds["labels"] += 1
    if not any("`quote <n>`" in r for r in labels_unseen(sample, labels)):
        missed.append("a root label no record shows: no red row")
    stubs = Path(tempfile.mkdtemp(dir=work))
    option = SPELLING["to"].split("{")[0]
    partial = f'for a; do case $a in {option}*) echo "def U.m(x)" > "${{a#{option}}}";; esac; done'
    for name, body in {"exit101": "exit 101", "exit134": "exit 134", "abort": "kill -ABRT $$", "silent": "exit 0", "partial": partial,
                       "slow": "sleep 30"}.items():
        stub = stubs / name
        stub.write_text(f"#!/bin/sh\n{body}\n")
        stub.chmod(0o755)
    for what, stub, want, limit in (("a binary that cannot start", stubs / "missing", "void", LIMIT),
                                    ("a dump that panics (exit 101)", stubs / "exit101", "panic", LIMIT),
                                    ("a dump that panics (abort, SIGABRT)", stubs / "abort", "panic", LIMIT),
                                    ("an abort relayed as exit 134", stubs / "exit134", "panic", LIMIT),
                                    ("a run that writes no dump", stubs / "silent", "void", LIMIT),
                                    ("a run that writes an incomplete dump", stubs / "partial", "void", LIMIT),
                                    ("a run that times out", stubs / "slow", "void", 2)):
        kinds["tools"] += 1
        run = dump(stub, "products", ["U.scala"], HERE / "programs", work, limit=limit)
        verdict, row = as_record(run)
        reds = judge(good, {"U products tree": (verdict, row)}, ["U"], work)
        named = any(want.upper() in r for r in reds) and (want != "panic" or any(shown_exit(run.code) in r for r in reds))
        if limit == 2:
            named = named and any("the bound of 2 s fell" in r for r in reds)
        if run.verdict != want or not named:
            missed.append(f"{what}: {run.verdict} {run.text}: {reds or 'no red row'}")
    kinds["tools"] += 1
    option_only = stubs / "option-only"
    option_only.write_text(f'#!/bin/sh\ncase "$*" in *{SPELLING["to"].split("{")[0]}*) echo refused >&2; exit 1;; esac\nexit 0\n')
    option_only.chmod(0o755)
    run = dump(option_only, "products", ["U.scala"], HERE / "programs", work)
    if run.verdict != "not built" or fails_alike(option_only, "products", ["U.scala"], HERE / "programs", work, run):
        missed.append(f"a run that fails with the dump asked for alone: {run.verdict}, taken for the compiler's own failure")

    # workers.tsv's rules: a control held, then a plant for each red. A listed difference is satisfied by that
    # difference alone: equal dumps, and a dump at eight that is none of the line's forms (wrong, empty, another
    # program's), are red under a line of one form, a schedule's line and a bare SCHEDULE alike.
    one, eight, other = "a\n", "b\n", "c\n"
    empty = "// nodes 0; with no type 0; holding an inference variable, instantiated/open 0/0\n"
    stale = "def B.other()\n  body\n    Str \"x\"\n// nodes 1; with no type 0\n"
    forms = f"{SCHEDULE}:{','.join(f'{d}=1' for d in sorted([digest(eight), digest(other)]))}"
    held = {"P": (digest(one), digest(eight), "m", "p"), "Q": (digest(one), forms, "m", "p")}
    seen = {"P": (one, eight), "Q": (one, other), "R": (one, one)}
    if judge_workers(held, seen, set(seen)) or judge_workers(held, {**seen, "Q": (one, eight)}, set(seen)):
        missed.append(f"the control, two listed programs as listed: {judge_workers(held, seen, set(seen))}")
    bare = {"S": (digest(one), SCHEDULE, "m", "p")}
    plants = [("a program that differs, not listed", held, {**seen, "R": (one, eight)}, "R: the check's dumps"),
              ("a listed program that passes", held, {**seen, "P": (one, one)}, "P: listed in workers.tsv, its dumps"),
              ("a schedule's line over equal dumps", held, {**seen, "Q": (one, one)}, "Q: listed in workers.tsv, its dumps"),
              ("a bare schedule's line over equal dumps", bare, {"S": (one, one)}, "S: listed in workers.tsv, its dumps"),
              ("a listed digest at one worker changed", held, {**seen, "P": (other, eight)}, "P: listed in workers.tsv, a dump's digest"),
              ("a listed digest at eight changed", held, {**seen, "P": (one, other)}, "P: listed in workers.tsv, a dump's digest"),
              ("a schedule's line, its one worker's digest changed", held, {**seen, "Q": (other, eight)}, "Q: listed in workers.tsv, a dump's digest"),
              ("a listed program not dumped", held, {k: v for k, v in seen.items() if k != "P"}, "P: listed in workers.tsv, not dumped"),
              ("a line of no program the run covers", {**held, "Z": held["P"]}, seen, "Z: listed in workers.tsv, a program the run")]
    for label, at_eight in (("wrong", one.replace("a", "x")), ("empty", empty), ("stale", stale)):
        plants.append((f"a {label} dump at eight under a schedule's line", held, {**seen, "Q": (one, at_eight)}, "Q: listed in workers.tsv, a dump's digest"))
        plants.append((f"a {label} dump at eight under a bare schedule", bare, {"S": (one, at_eight)}, "S: listed in workers.tsv with no form"))
    for what, listed, observed, needle in plants:
        kinds["workers"] += 1
        reds = judge_workers(listed, observed, set(observed) | set(seen))
        if not any(needle in r for r in reds):
            missed.append(f"{what}: {reds or 'no red row'}")
    for what, line in (("a malformed line", "P\tx\ty\tm\tp\n"), ("a line twice", f"P\t{digest(one)}\t{forms}\tm\tp\n" * 2),
                       ("a bare schedule", f"P\t{digest(one)}\t{SCHEDULE}\tm\tp\n"),
                       ("a schedule of one form", f"P\t{digest(one)}\t{SCHEDULE}:{digest(eight)}=3\tm\tp\n"),
                       ("a schedule's forms without counts", f"P\t{digest(one)}\t{SCHEDULE}:{digest(eight)},{digest(other)}\tm\tp\n")):
        kinds["workers.tsv"] += 1
        if not read_workers(line)[1]:
            missed.append(f"{what}: read without a problem")

    # The legs over a corpus and the writer, each with planted compilers over a corpus of the self-test's own.
    saved = (HERE, CORPUS, WORKERS, CORPUS_SIZE)
    try:
        corpus = stubs / "cases"
        corpus.mkdir()
        (corpus / "P.scala").write_text("object P\n")
        CORPUS, CORPUS_SIZE, WORKERS = corpus, 1, stubs / "workers.tsv"
        same = planted_compiler(stubs, "same")
        apart = planted_compiler(stubs, "apart", threads=True)
        # The writer: a listed program whose dumps at one worker and at eight are equal is refused (its control, the
        # same line over dumps that differ, is written); so is a schedule's line whose runs at eight show one form.
        WORKERS.write_text(f"P\t{'0' * 64}\t{'1' * 64}\tm\tp\n")
        for what, compiler, refused, needle in (("the writer over equal dumps", same, True, "P: listed, its dumps at one worker and at eight equal"),
                                                ("the writer's control, dumps that differ", apart, False, "")):
            kinds["writer"] += 1
            problems, written, _ = workers_written(compiler, work, 1)
            if refused and not any(needle in p for p in problems) or not refused and (problems or written is None):
                missed.append(f"{what}: {problems or 'written'}")
        kinds["writer"] += 1
        WORKERS.write_text(f"P\t{'0' * 64}\t{SCHEDULE}:{'1' * 64}=2,{'2' * 64}=1\tm\tp\n")
        problems, _, _ = workers_written(apart, work, 1)
        if not any("P: a line of more than one form the compiler no longer makes" in p for p in problems):
            missed.append(f"the writer over a census's line the compiler no longer makes: {problems or 'written'}")
        # The interpreter's leg: a whole dump written and then a SIGSEGV is red, by its signal; its control exits 0.
        segv = planted_compiler(stubs, "segv", end="kill -SEGV $$")
        for what, compiler, want in (("a whole dump, then SIGSEGV", segv, True), ("its control, exit 0", same, False)):
            kinds["signal"] += 1
            reds, _ = whole(compiler, work, 1, ["interp"], (0, 1))
            if want != any("P: interp: PANIC SIGSEGV" in r for r in reds) or (not want and reds):
                missed.append(f"{what}: {reds or 'no red row'}")
        # The JavaScript leg: no output with the dump nor without it is red; its control writes them both.
        for what, compiler, want in (("no JavaScript output on either side", same, True),
                                     ("its control, the outputs written", planted_compiler(stubs, "js", js=True), False)):
            kinds["outputs"] += 1
            reds, _ = whole(compiler, work, 1, ["js"], (0, 1))
            if want != any("outputs not made" in r for r in reds) or (not want and reds):
                missed.append(f"{what}: {reds or 'no red row'}")
        # The inputs: a corpus absent, and an empty corpus and ledger, are red in the legs and in the check-workers leg.
        for what, place, ledger in (("the corpus and workers.tsv absent", stubs / "no-cases", None),
                                    ("an empty corpus and an empty workers.tsv", stubs / "empty-cases", "")):
            kinds["corpus"] += 1
            if ledger is not None:
                place.mkdir()
            CORPUS, WORKERS, CORPUS_SIZE = place, stubs / f"workers-{kinds['corpus']}.tsv", saved[3]
            if ledger is not None:
                WORKERS.write_text(ledger)
            reds, _ = whole(same, work, 1, ["check"], (0, CORPUS_SIZE))
            reds_w, _ = check_workers_leg(same, work, 1)
            if not any("the corpus" in r for r in reds) or not any("the corpus" in r for r in reds_w) \
                    or (ledger is None and not any("workers" in r and "absent" in r for r in reds_w)):
                missed.append(f"{what}: {reds + reds_w or 'no red row'}")
        # A cell added to cells/ beside the map is a target, and its records are held to expected.txt.
        kinds["cells"] += 1
        HERE = stubs / "suite"
        shutil.copytree(saved[0] / "cells", HERE / "cells")
        (HERE / "cells" / "Planted.scala").write_text("object Planted { def f: Int = 1 }\n")
        found = [p for p, _, _ in targets()]
        reds = judge("", {}, found, work)
        if "Planted" not in found or not any("Planted: not listed" in r for r in reds):
            missed.append(f"a cell added beside the map: targets {found}")
    finally:
        HERE, CORPUS, WORKERS, CORPUS_SIZE = saved
    # The table of roots: a field a consumer reads, its verdict taken out, is red.
    # The census: its verdict over batches, its record's seal, and the census's lines against their records.
    a, b, c = (d * 64 for d in "abc")
    for what, one_d, batches, want in (
            ("two batches: a census goes on", a, [{a: 200, b: 100}, {a: 150, b: 150}], (None, "continue")),
            ("the third batch adds a form: a census goes on", a, [{a: 200, b: 100}, {a: 150, b: 150}, {c: 1, a: 299}], (None, "continue")),
            ("300 of 300 at eight the one-worker dump, three batches: no line", a, [{a: 300}, {a: 300}, {a: 300}], (None, None)),
            ("ten batches still adding: no line", a, [{chr(ord('d') + i) * 64: 300} for i in range(CENSUS_MAX)], (None, None)),
            ("one form, not the one-worker dump: a line of one form", a, [{b: 300}] * 3, (b, None)),
            ("its control: two forms, a line with their totals", a, [{a: 200, b: 100}, {a: 150, b: 150}, {a: 290, b: 10}],
             (f"{SCHEDULE}:{a}=640,{b}=260", None))):
        kinds["census"] += 1
        field, why = census_verdict(one_d, batches)
        if field != want[0] or (want[1] == "continue") != (why == "continue"):
            missed.append(f"the census: {what}: {field and field[:40]} ({why})")
    good = census_text("P", a, [{a: 200, b: 100}, {a: 150, b: 150}, {a: 290, b: 10}])
    line = {"P": (a, f"{SCHEDULE}:{a}=640,{b}=260", SCHEDULE_MECHANISM, "p")}
    records_ok, problems_ok = read_census(good)
    if problems_ok or census_check(line, records_ok)[0]:
        missed.append(f"the census's control, a line and its record: {problems_ok} {census_check(line, records_ok)[0]}")
    edited = good.replace(f"{a}=290", f"{a}=291")
    for what, reds in (
            ("a count of the record edited by hand", read_census(edited)[1]),
            ("a count of the line edited by hand", census_check({"P": (a, f"{SCHEDULE}:{a}=641,{b}=260", SCHEDULE_MECHANISM, "p")}, records_ok)[0]),
            ("a line of more than one form with no record", census_check(line, {})[0]),
            ("a line of more than one form naming no list line", census_check({"P": (a, line["P"][1], "m", "p")}, records_ok)[0]),
            ("a record of no line", census_check({}, records_ok)[0])):
        kinds["census"] += 1
        if not reds:
            missed.append(f"the census: {what}: no red")
    # A dump at eight that is none of a census's line's forms is red; the one-worker dump among its forms is not.
    one_t, other_t, outside_t = "a\n", "b\n", "c\n"
    census_line = {"Q": (digest(one_t), f"{SCHEDULE}:" + ",".join(f"{d}=5" for d in sorted([digest(one_t), digest(other_t)])), SCHEDULE_MECHANISM, "p")}
    kinds["census"] += 1
    if judge_workers(census_line, {"Q": (one_t, one_t)}, {"Q"}) or judge_workers(census_line, {"Q": (one_t, other_t)}, {"Q"}):
        missed.append("the census's line, its forms (the one-worker dump among them) taken: red")
    if not judge_workers(census_line, {"Q": (one_t, outside_t)}, {"Q"}):
        missed.append("the census's line, a form outside it: no red")

    kinds["roots"] += 1
    verdicts = stubs / "roots.tsv"
    verdicts.write_text("".join(l for l in (HERE / "roots.tsv").read_text(encoding="utf-8").splitlines(keepends=True)
                                if not l.startswith("TFun::body\t")))
    _, _, failures = roots_table(ROOT, verdicts)
    if not any(f.startswith("TFun::body") and "no verdict" in f for f in failures):
        missed.append(f"a root's verdict taken out of roots.tsv: {failures or 'no failure'}")
    shutil.rmtree(stubs, ignore_errors=True)
    return missed, kinds


def test_of(name):
    """The test of the board's list (tests/board/suites/typed-tree.tsv, held by tests/support/pending.py) a record
    of the suite is: `<program>@<mode>-<form>`, the program by its name, or by its path from the suite's top where it
    is a cell under cells/; a record of no program file by the program it builds or the directory it runs in."""
    program, mode, form = name.split(" ")
    if program == "TwoModules":
        return f"Client@two-modules-{form}"
    if program == "Stdout":
        return f"U@stdout-{mode}-{form}"
    if program.startswith("refused-"):
        return f"programs@{program}"
    return f"{'cells/' + program if '/' in program else program}@{mode}-{form}"


def tests_of(observed, reds, alike):
    """The suite's tests, each with the first red row that fails it or None: a record's (`test_of`; a red row of the
    record, or of its program not listed), the library's build of `two_modules`, and each products comparison."""
    tests = {}
    for name in observed:
        program = name.split(" ")[0]
        rows = [r for r in reds if r.startswith(name + ":") or r.startswith(program + ": not listed")]
        tests[test_of(name)] = rows[0] if rows else None
    built = bool(LIBRARY_BUILT)
    tests["L@library-products"] = None if built else "the library's build is VOID"
    for test, row in alike.items():
        program, leg = test.rsplit("@", 1)
        tests[f"{'cells/' + program if '/' in program else program}@{leg}"] = row
    return tests


def report(tests, work, update):
    """The suite's tests through tests/support/pending.py, which holds the run to the suite's board list: its exit."""
    results = work / "results.txt"
    results.write_text("".join(f"pass {t}\n" if row is None else f"fail {t}\t{row}\n" for t, row in sorted(tests.items())),
                       encoding="utf-8")
    command = [sys.executable, str(ROOT / "tests" / "support" / "pending.py"), "typed-tree", str(results)] + (["--update"] if update else [])
    sys.stdout.flush()
    return subprocess.run(command, cwd=ROOT).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    choice = parser.add_mutually_exclusive_group(required=True)
    for option in ("--sample", "--whole", "--write-expected", "--self-test"):
        choice.add_argument(option, action="store_true")
    choice.add_argument("--census", metavar="PROGRAMS", help="the census of the named programs (`,` between them): writes their lines")
    parser.add_argument("--legs", default=",".join(LEGS))
    parser.add_argument("--range", default=f"0:{CORPUS_SIZE}")
    parser.add_argument("--update", action="store_true", help="the board's list written from the run (pending.py --update)")
    args = parser.parse_args()
    binary = Path(os.environ.get("TEQ", ROOT / "target" / "release" / "teq"))
    binary = binary if binary.is_absolute() else ROOT / binary
    jobs = int(os.environ.get("JOBS", "4"))
    legs = [leg for leg in args.legs.split(",") if leg]
    start, end = (int(x) for x in args.range.split(":"))
    if set(legs) - set(LEGS):
        sys.exit(f"FAIL typed-tree: no leg {', '.join(sorted(set(legs) - set(LEGS)))} (the legs: {', '.join(LEGS)})")
    # The compiler and the programs the interpreter runs read no input: each process the launcher starts inherits
    # this runner's, the null device.
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)
    (ROOT / "out").mkdir(exist_ok=True)
    reds, lines, partial = [], [], None
    with tempfile.TemporaryDirectory(dir=ROOT / "out", prefix="typed-tree-") as work:
        work = Path(work)
        missed, kinds = self_test(binary, work)
        for m in missed:
            print(f"FAIL plant not red: {m}")
        none = [k for k in PLANT_KINDS if not kinds.get(k)]
        for k in none:
            print(f"FAIL the self-test planted no {k}")
        print(f"typed-tree self-test: {sum(kinds.values())} plants, {len(missed)} not red; "
              + ", ".join(f"{k} {kinds.get(k, 0)}" for k in PLANT_KINDS))
        if missed or none:
            sys.exit(1)
        if args.self_test:
            return
        if not binary.is_file():
            sys.exit(f"FAIL typed-tree: VOID: no compiler at {binary}")
        if args.census:
            problems = census(binary, work, jobs, [n for n in args.census.split(",") if n])
            for p in problems:
                print(f"FAIL {p}")
            sys.exit(1 if problems else 0)
        observed = records(binary, work, jobs)
        if args.write_expected:
            write_expected(observed)
            write_workers(binary, work, jobs)
            return
        cells = [p for p, _, _ in targets()] + ["Stdout", "TwoModules", "TypeError"] + [f"refused-{n}" for n in list(NOT_TAKEN) + ["malformed", "format-alone"]]
        reds = judge(EXPECTED.read_text(encoding="utf-8") if EXPECTED.exists() else "", observed, cells, work)
        reds += pairs_apart(observed)
        reds += labels_unseen(observed)
        alike_reds, compared, alike = outputs_alike(binary, work, jobs)
        reds += alike_reds
        listed_now, workers_problems = read_workers(WORKERS.read_text(encoding="utf-8") if WORKERS.exists() else "")
        census_records, census_problems = read_census(CENSUS.read_text(encoding="utf-8") if CENSUS.exists() else "")
        census_reds, census_line = census_check(listed_now, census_records)
        reds += [f"workers.tsv: {r}" for r in workers_problems + census_problems + census_reds]
        lines.append(census_line)
        _, roots_line, roots_failures = roots_table(ROOT)
        reds += [f"roots: {f}" for f in roots_failures]
        lines.append(roots_line)
        jvm = {record_name(p, "products", "tree") for p, _, modes in targets() if ("products", "tree") in modes}
        typed = [text for name, (verdict, text) in observed.items() if name in jvm | {record_name("TwoModules", "products", "tree")} and verdict == "record"]
        lines.append(f"typed-tree records: {len(observed)} made, {sum(1 for v in observed.values() if v[0] == 'record')} "
                     f"whole, of {len(cells)} programs and cells; products with and without the dump: {compared} programs, "
                     f"{len(alike_reds)} differing or VOID; the nodes of the {len(typed)} JVM builds' dumps whose type "
                     f"holds an inference variable, {shown_counts(var_counts(typed))}")
        if args.whole:
            leg_reds, leg_lines = whole(binary, work, jobs, legs, (start, end))
            reds += leg_reds
            lines += leg_lines
            if legs != LEGS or (start, end) != (0, CORPUS_SIZE):
                partial = f"PARTIAL: legs {','.join(legs)}, programs {start}:{end} of the first {CORPUS_SIZE}: no pass of the whole"
        listed = report(tests_of(observed, reds, alike), work, args.update)
        if listed != 0:
            reds.append(f"tests/support/pending.py: exit {listed} (the run is not its board list's)")
    for r in reds:
        print(f"FAIL {r}")
    for line in lines:
        print(line)
    if partial:
        print(partial)
    print(f"typed-tree: {len(reds)} failed")
    sys.exit(1 if reds else 0)


if __name__ == "__main__":
    main()
