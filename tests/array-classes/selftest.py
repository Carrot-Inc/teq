"""Exercise the same file readers, comparisons, verdict and exit status as --check."""
from argparse import Namespace
from collections import Counter
from contextlib import redirect_stdout
import hashlib
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from check import VERSION, delta, record_digest
from hybrid_plant import KINDS as HYBRID_KINDS, plants as hybrid_plants
from observation_plants import (KINDS as OBSERVATION_KINDS, WHOLE_ONLY as OBSERVATION_WHOLE_ONLY,
                                plants as observation_plants)
from plant_counts import check_summary, empty_kind_plant, summary
from refusals import same_build
from generate import Cell
from observe import LIMITS, diagnose, observation, refusal
import binding_plants
import core_plant
import jvm_plants
import session_plants
import plant_counts
import witness_plants

# One byte of each kind of input, changed in a copy of the tree with the record kept (tests/support/binding_plants.py).
BINDING = {
    "stale record: generated shape": ("tests/array-classes/generate.py",
                                      b'Shape("IArray[Int]", "IArray[Int]", "Int", "1", "i")',
                                      b'Shape("IArray[Int]", "IArray[Int]", "Int", "2", "i")'),
    "stale record: launcher source": ("tests/array-classes/observe.py", b'Class.forName("arrmap."',
                                      b'Class.forName("arrmaq."'),
    "stale record: module of the table": ("tests/array-classes/transcript.py", b"its program's stages and the fields",
                                          b"its program's stages and the fieldz"),
    "stale record: shared recording module": ("tests/support/recorded_stderr.py", b"# A frame of a module of the JDK",
                                              b"# A frame of a module of the JDJ"),
    "stale record: the table's declaration": ("tests/array-classes/record-inputs.json", b' "trace"', b'\t"trace"'),
    binding_plants.LIBRARY_KIND: (None, None, None),
}
BINDING_LINE = "stale record: generated shape"
BINDING_FORMS = {"line": ["--tenth"], "whole": ["--whole", "--claim", "tests/array-classes/claim.json"]}


# The generator's own check (generate.closed) and the whole form's batch check (run.depends_on_batch).
GENERATOR = ("entry naming another maker", "top-level def", "file outside arrmap")
BATCH = ("batch check: a neighbour declaring in arrmap", "batch check control")

KINDS = (
    *BINDING, binding_plants.CONTROL, binding_plants.COPY, *binding_plants.DECLARATION_KINDS, *witness_plants.KINDS,
    *core_plant.KINDS, *jvm_plants.KINDS, *session_plants.KINDS, *GENERATOR, *BATCH,
    "empty set", "dispatch", "rank", "matching", "listed timeout", "recovery", "option drops", "JVM tier",
    "empty plant kind", "refusal line", "new refusal", "lost refusal", "allocation class", "descriptor",
    "call reference", "operation", "output", "program exit", "stale listing", "listing kind", "listed allocation",
    "missing shard", "missing cell", "record version", "claim", "refusal message", "refusal column",
    "record digest", "oracle refusal", "a missing record", "a malformed record", "a duplicated record",
    "a record of an unknown cell", "a timed-out process", "a failed process", "a panic on a listed cell",
    "a signal on a listed cell", "a late signal on a listed cell", "a timeout on a listed cell",
    "a missing binary on a listed cell",
    "a refusal without its diagnostic", "a diagnostic without its exit status", "an unlocated error on success",
    "scalac refusing without its diagnostic", "scalac's diagnostic without its exit status",
    "a changed scalac record under a listed cell", "a compiler failing only under --target jvm",
    *OBSERVATION_KINDS,
    *HYBRID_KINDS,
)


# The hybrid's plants need scalac's own product, the one launch of scalac in this self-test: they run in the whole
# form, as do the observation plants of its WHOLE_ONLY (the waiting plants but one, the plants of the recorded
# stream's forms), the binding plants but the line's one and the plants of a stage's session; the gate's line runs
# every other kind.
WHOLE_ONLY = (*HYBRID_KINDS, *OBSERVATION_WHOLE_ONLY, *(kind for kind in BINDING if kind != BINDING_LINE),
              binding_plants.COPY, *binding_plants.DECLARATION_KINDS,
              *(kind for kind in witness_plants.KINDS if kind not in witness_plants.LINE), *GENERATOR, *BATCH,
              *session_plants.KINDS)


def line_kinds(sample):
    return tuple(kind for kind in KINDS if not (sample and kind in WHOLE_ONLY))


def checked_selftest(run, sample=False):
    output = plant_counts.captured()
    try:
        with redirect_stdout(output):
            selftest(run, sample)
    finally:
        plant_counts.shown(output)
    check_summary("array-classes", output.getvalue(), line_kinds(sample))


# A planted compiler that never answers: its build alone is bounded at a second. Every other planted compiler ends
# by itself and keeps the suite's bound, so that a machine slow to end a process cannot turn its ending into a
# timeout: LATE ends past that second.
NEVER = "exec sleep 20"
LATE = "sleep 1.2; kill -SEGV $$"


def generator_plants():
    """Three shapes of a batch the generator never emits: each refused by the generator's own check, by its line."""
    from generate import closed, generate, shapes
    for kind, damage in (
            (GENERATOR[0], lambda sources, cells, entry: sources.update(
                {entry: sources[entry] + f"  def other = {next(m for m in sources if m.startswith('M') and m != cells[entry].maker_id)}.make()\n"})),
            (GENERATOR[1], lambda sources, cells, entry: sources.update({"M00": sources["M00"] + "def top = 1\n"})),
            (GENERATOR[2], lambda sources, cells, entry: sources.update(
                {"C000": sources["C000"].replace("package arrmap", "package arrmap2", 1)}))):
        sources, cells = generate(shapes[0])
        damage(sources, cells, next(iter(cells)))
        try:
            closed(sources, cells)
        except ValueError as error:
            print(f"plant {kind}: {error}")
            yield kind
            continue
        raise ValueError(f"{kind}: the generator's check accepted the batch")


def batch_plants(root):
    """A neighbour declaring `List` in arrmap, built beside an entry whose maker calls `List(...)` and another entry:
    the whole form's batch check names the first by its line; without the neighbour it names none."""
    from generate import generate, shapes
    from observe import measure
    from run import batch_issue, depends_on_batch
    binary = os.environ.get("TEQ", "teq")
    binary = str(Path(binary).resolve()) if os.sep in binary else binary
    library = Path(os.environ["SL"]).resolve()
    sources, part = generate(shapes[0])
    target = next(n for n, cell in part.items() if cell.maker == "IArray.from")
    other = next(n for n, cell in part.items() if cell.maker == "Array.apply ascribed")
    cells = {n: part[n] for n in (target, other)}
    sources = sources | {"Neighbour": "package arrmap\nclass List\n"}

    def observe(directory, sources, cells, neighbours=()):
        return measure(directory, sources, cells, False, binary, library, {}, complete=True, neighbours=neighbours)

    for kind, place, neighbours, expected in ((BATCH[0], "planted", ("Neighbour",), [batch_issue(f"s00/{target}")]),
                                              (BATCH[1], "control", (), [])):
        # A directory's name stays out of the class path's separators.
        directory = root / place / "batch"
        directory.mkdir(parents=True)
        rows = observe(directory, sources, cells, neighbours)
        found = [batch_issue(key) for key in depends_on_batch(root / place, "s00", sources, cells, rows, observe)]
        if found != expected:
            raise ValueError(f"{kind}: expected {expected}, found {found}")
        print(f"plant {kind}: " + ("; ".join("FAIL " + line for line in found) or "no cell depends on its batch"))
        yield kind


def selftest(run, sample=False):
    ran = 0
    completed = Counter()
    parameter = Cell("M00", "C000", "Array.apply", "method parameter", "Array[Int]", "array")
    length = Cell("M00", "C002", "Array.apply", "xs.length", "Array[Int]", "array")
    matrix = {"s00": ({}, {"P00_00": parameter, "P00_02": length})}
    listing = "  public void focus(int[]);\n    descriptor: ([I)V\n    Code:\n       0: return\n"
    caller = ("  public void program();\n    descriptor: ()V\n    Code:\n"
              "       0: invokevirtual #7                  // Method arrmap/C000$.focus:([I)V\n       3: return\n")
    passed = observation(0, "class=[I\npassed\n", parameter, listing, caller)
    parameter_listing = listing
    different_class = observation(0, "class=[Ljava.lang.Object;\npassed\n", parameter, listing, caller)
    listing = listing.replace("return", "arraylength")
    length_caller = caller.replace("C000$", "C002$")
    size = observation(0, "class=[I\n1\n", length, listing, length_caller)
    different_desc = observation(0, "class=[I\n1\n", length, listing.replace("([I)V", "(Ljava/lang/Object;)V"),
                                 length_caller)
    if size["operation"] != different_desc["operation"] or size["operation"] != "arraylength":
        raise ValueError("self-test: missing arraylength in the descriptor plant")

    def case(kind, root, expected, first=passed, second=size, known=False, missing_shard=False,
             missing_cell=False, version=VERSION, claim=None, reference=passed, oracle=False, corrupt_code=False,
             extra=None, shard=None, twice=False, compiler=None, listed_timeout=False, classification=None,
             single=False):
        nonlocal ran
        ran += 1
        root.mkdir()
        records = [{"id": "s00/P00_00", **reference}, {"id": "s00/P00_02", **size}]
        selected = matrix
        if listed_timeout or single:
            records = records[:1]
            selected = {"s00": ({}, {"P00_00": parameter})}
        if twice:
            records.append(records[0])
        body = "".join(json.dumps(r) + "\n" for r in records)
        head = version | {"sha256": hashlib.sha256(body.encode()).hexdigest()}
        if corrupt_code:
            body = body.replace('"E007"', '"E008"')
        (root / "scalac.jsonl").write_text(json.dumps(head) + "\n" + body)
        listed = f's00/P00_00\tproducer\t\t-\t{record_digest(passed)}\t{{"class":"[Ljava.lang.Object;"}}\n'
        if listed_timeout:
            patch = json.dumps(delta(reference, refusal("timed out")))
            listed = f"s00/P00_00\ttimed out\t\t{reference['build']['id']}\t{record_digest(reference)}\t{patch}\n"
        if classification is not None:
            label, title = classification
            listed = f"s00/P00_00\t{label}\t{title}\t-\t{record_digest(reference)}\t{json.dumps(delta(reference, first))}\n"
        (root / "known.tsv").write_text(listed if known or listed_timeout or classification is not None else "")
        header = {"record": VERSION, "sample": "whole", "oracle": oracle, "binary": "test"}
        if compiler is None:
            (root / "run.json").write_text(json.dumps(header))
        if not missing_shard and compiler is None:
            rows = {"P00_00": first}
            if not missing_cell:
                rows["P00_02"] = second
            if extra:
                rows[extra] = first
            text = json.dumps(rows) if shard is None else shard
            (root / "s00.json").write_text(json.dumps(header) + "\n" + text)
        if claim is not None:
            (root / "claim.json").write_text(json.dumps(claim))
        args = Namespace(tenth=False, oracle=oracle, check=compiler is None, measure=None, claim=root / "claim.json" if claim else None)
        output = StringIO()
        results = root
        if compiler is not None:
            # A measuring run with a compiler that answers --version and then does as the plant says.
            library = root / "library.jar"
            library.write_text("")
            (root / "bin").mkdir()
            fake = root / "bin" / ("scala-cli" if oracle else "teq")
            if compiler != "missing":
                fake.write_text('#!/bin/sh\n[ "$1" = --version ] && { echo planted; exit 0; }\n'
                                'for opt do if [ "$prev" = --diagnostics ]; then : > "$opt"; fi; prev=$opt; done\n'
                                + compiler + "\n")
                fake.chmod(0o755)
            results = root / "results"
        kept = {k: os.environ.get(k) for k in ("TEQ", "SL", "PATH")}
        bound = LIMITS["build"]
        try:
            if compiler is not None:
                os.environ.update(TEQ=str(fake), SL=str(library), PATH=f"{root / 'bin'}{os.pathsep}{kept['PATH']}")
            if compiler == NEVER:
                LIMITS["build"] = 1
            with redirect_stdout(output):
                status = run(args, results, root, selected)
        finally:
            LIMITS["build"] = bound
            for k, v in kept.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        if expected is None:
            if status != 0:
                raise ValueError(f"self-test: {kind}: control failed: {output.getvalue()}")
        elif status != 1 or expected not in output.getvalue():
            raise ValueError(f"self-test: {kind}: expected exit 1 and '{expected}'; got {status}: {output.getvalue()}")
        completed[kind] += 1

    src = Path("src")
    scalac = ("-- [E007] Type Mismatch Error: src/M00.scala:5:4 ---\n"
              "5 |    bad\n  |    ^^^\n  |    Found:    Array[Int]\n1 error found")
    refused = refusal(diagnose(scalac, src, ["M00"])["M00"])
    teq = dict(file="src/M00.scala", line=5, col=5, severity="error", message="Found:    Array[Int]")
    with TemporaryDirectory() as tmp:
        diag = Path(tmp) / "records.jsonl"
        diag.write_text(json.dumps(teq) + "\n")
        same = refusal(diagnose("1 error found", src, ["M00"], diag)["M00"])
    if refused["build"]["id"] != "E007" or not same_build(refused["build"], same["build"]):
        raise ValueError("self-test: refusal readers disagree")

    def altered(**fields):
        return refusal(same["build"] | fields)

    plants = [
        ("refusal line", "P00_00 build: expected", dict(reference=refused, first=altered(line=6))),
        ("new refusal", "P00_00 build: expected", dict(first=same)),
        ("lost refusal", "P00_00 build: expected", dict(reference=refused)),
        ("allocation class", "P00_00 class: expected", dict(first=different_class)),
        ("descriptor", "P00_02 descriptor: expected", dict(second=different_desc)),
        ("call reference", "P00_02 call: expected",
         dict(second=size | {"call": "invokevirtual arrmap/C002$.focus:(Ljava/lang/Object;)V"})),
        ("operation", "P00_02 operation: expected", dict(second=size | {"operation": "aaload"})),
        ("output", "P00_02 output: expected", dict(second=size | {"output": "2\n"})),
        ("program exit", "P00_00: jointly successful cell now fails", dict(first=passed | {"status": 1})),
        ("stale listing", "P00_00: became equal, take it out", dict(known=True)),
        ("listing kind", "P00_00: unexpected classification consumer, listed producer",
         dict(known=True, first=passed | {"descriptor": "(Ljava/lang/Object;)V"})),
        ("listed allocation", "P00_00 class: expected", dict(known=True, first=passed | {"class": "[J"})),
        ("missing shard", "missing shard s00.json", dict(missing_shard=True)),
        ("missing cell", "missing ['P00_02']", dict(missing_cell=True)),
        ("record version", "record version differs from generator", dict(version=VERSION | {"generator": "old"})),
        ("claim", "claim jointly successful: expected 1, observed 2", dict(claim={
            "wrong allocation classes": 0, "consumer-only at marked use": 0, "class-value controls": 0,
            "equal at marked use": 2, "jointly successful": 1, "newly unequal at marked use": 0, "newly failing": 0,
        })),
        ("refusal message", "P00_00 build: expected", dict(reference=refused, first=altered(message=["different"]))),
        ("refusal column", "P00_00 build: expected", dict(reference=refused, first=altered(column=6))),
        ("record digest", "corrupt record", dict(reference=refused, first=same, corrupt_code=True)),
        ("oracle refusal", "oracle build: expected", dict(reference=refused, first=passed, oracle=True)),
    ]
    # A table fails closed: each of these, on either side, fails the run whatever the cells hold.
    row = json.dumps(passed)
    panic = "echo \"thread 'main' panicked at src/main.rs:1:1:\"; "
    located = "echo 'M00.scala:5:5: error: planted'; echo '1 error found'; "
    unlocated = "build failed without a located compiler refusal"
    closed = [
        ("a missing record", "missing ['P00_02']", dict(missing_cell=True)),
        ("a malformed record", "record fields: missing ['output']",
         dict(first={k: v for k, v in passed.items() if k != "output"})),
        ("a malformed record", "Expecting value", dict(shard="no record")),
        ("a duplicated record", "duplicate key P00_00",
         dict(shard='{"P00_00": %s, "P00_00": %s, "P00_02": %s}' % (row, row, json.dumps(size)))),
        ("a duplicated record", "duplicate s00/P00_00", dict(twice=True)),
        ("a record of an unknown cell", "unexpected ['P00_99']", dict(extra="P00_99")),
        # A planted compiler that waits is given one cell, so that it waits once; the ones that end at once keep both
        # cells, and with them the division of a failed batch down to its cell.
        ("a timed-out process", "expected 'built', observed 'timed out'", dict(compiler=NEVER, single=True)),
        ("a failed process", "compiler exit 3", dict(compiler="exit 3")),
        # The compiler ending abnormally where the cell is listed: the list admits fields, never an ending.
        ("a panic on a listed cell", "unexpected classification panic, listed producer", dict(known=True, compiler=panic + "exit 101")),
        ("a panic on a listed cell", "unexpected classification panic, listed producer", dict(known=True, compiler=located + panic + "exit 1")),
        ("a signal on a listed cell", "unexpected classification signal 11, listed producer", dict(known=True, compiler="kill -SEGV $$")),
        ("a late signal on a listed cell", "unexpected classification signal 11, listed producer", dict(known=True, compiler=LATE, single=True)),
        ("a timeout on a listed cell", "unexpected classification timed out, listed producer", dict(known=True, compiler=NEVER, single=True)),
        ("a missing binary on a listed cell", "No such file or directory", dict(known=True, compiler="missing")),
        # A refusal is the exit status and the located diagnostic both, from either compiler.
        ("a refusal without its diagnostic", unlocated, dict(compiler="echo '1 error found'; exit 1")),
        ("a diagnostic without its exit status", "compiler exit 0 with an error diagnostic", dict(compiler=located + "exit 0")),
        ("an unlocated error on success", "compiler exit 0 with an error diagnostic",
         dict(compiler="echo 'error: planted' >&2; exit 0")),
        ("scalac refusing without its diagnostic", unlocated, dict(oracle=True, compiler="echo '1 error found'; exit 1")),
        ("scalac's diagnostic without its exit status", "compiler exit 0 with an error diagnostic",
         dict(oracle=True, compiler="echo '-- [E007] Type Mismatch Error: M00.scala:5:9'; exit 0")),
        ("a changed scalac record under a listed cell", "scalac's record of s00/P00_00 changed since the cell was listed",
         dict(known=True, first=different_class, reference=passed | {"class": "[J"})),
        ("a compiler failing only under --target jvm", "compiler exit 7",
         dict(compiler='case " $* " in *" --target jvm "*) exit 7;; esac; exit 0')),
    ]
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for kind in observation_plants(root / "observations", run, sample):
            completed[kind] += 1
            ran += 1
        for kind in () if sample else hybrid_plants(root / "hybrid", run):
            completed[kind] += 1
            ran += 1
        from check import AGAIN
        for kind in binding_plants.plants(root, "array-classes", BINDING, BINDING_FORMS, BINDING_LINE, sample, AGAIN):
            completed[kind] += 1
            ran += 1
        from observe import scalac_command
        for kind in (*witness_plants.plants("array-classes", VERSION, sample), *core_plant.plants(),
                     *jvm_plants.plants(root / "jvm", lambda work, dest, source: [
                         *scalac_command(work, os.environ["SL"], dest), source]),
                     *(() if sample else (*generator_plants(), *batch_plants(root / "batch"),
                                          *session_plants.plants(root / "session")))):
            completed[kind] += 1
            ran += 1
        from option_plants import plants as option_plants
        for reason in option_plants(root / "options", parameter, parameter_listing, caller):
            print("option drop: " + reason)
            ran += 1
            completed["option drops"] += 1
        from option_plants import tier_plant
        tier_plant(root / "tier", parameter, parameter_listing, caller)
        completed["JVM tier"] += 1
        ran += 1
        from matrix_records import write_table
        write_table(root / "scalac.jsonl", VERSION, {})
        (root / "known.tsv").write_text("")
        for tenth in (False, True):
            args = Namespace(check=True, oracle=False, tenth=tenth, claim=None, measure=None)
            header = {"record": VERSION, "sample": "tenth" if tenth else "whole", "oracle": False, "binary": "test"}
            (root / "run.json").write_text(json.dumps(header))
            output = StringIO()
            with redirect_stdout(output):
                status = run(args, root, root, {})
            if status != 1 or "empty generated set" not in output.getvalue():
                raise ValueError(f"self-test: empty {header['sample']}, expected refusal, got {status}: {output.getvalue()}")
            ran += 1
            completed["empty set"] += 1
            print(f"plant empty {header['sample']}: refused")
        java = passed | {"operation": "invokestatic java/util/Arrays.toString:([I)Ljava/lang/String;"}
        helper = passed | {"operation": "invokevirtual scala/runtime/jvm$package$.arraysToString:(Ljava/lang/Object;)Ljava/lang/String;"}
        factory = "invokevirtual scala/IArray$package$IArray$.apply:(Lscala/collection/immutable/Seq;Lscala/reflect/ClassTag;)Ljava/lang/Object;"
        indexed = passed | {"operation": "invokevirtual scala/IArray$package$IArray$.apply:(Ljava/lang/Object;I)Ljava/lang/Object;"}
        allocated = indexed | {"operation": factory + " + " + indexed["operation"]}
        case("dispatch", root / "factory-dispatch", None, reference=indexed, first=allocated, classification=("other", "dispatch"))
        case("dispatch", root / "dispatch", None, reference=java, first=helper, classification=("other", "dispatch"))
        case("dispatch", root / "false-consumer", "inconsistent known fields or classification", reference=java,
             first=helper, classification=("consumer", ""))
        rank = listing.replace("arraylength", "ldc #10 // int 1\n       2: invokevirtual #31 "
                               "// Method scala/runtime/ScalaRunTime$.isArray:(Ljava/lang/Object;I)Z")
        test = Cell("M00", "C000", "Array.apply", "type test", "Array[Int]", "array")
        def ranked(block):
            return observation(0, "class=[I\ntrue\n", test, block, caller)
        reference = ranked(rank)
        case("rank", root / "moved-rank", None, reference=reference, first=ranked(rank.replace("#10", "#20")))
        case("rank", root / "wrong-rank", "operation: expected", reference=reference, first=ranked(rank.replace("int 1", "int 2")))
        case("matching", root / "equal", None)
        case("matching", root / "known", None, first=different_class, known=True)
        case("matching", root / "refusal", None, reference=refused, first=same)
        reference = refusal(refused["build"] | {"file": "C000.scala"})
        reply = json.dumps(teq | {"file": "C000.scala"})
        answer = ("""for opt do
    if [ "$prev" = --diagnostics ]; then diag=$opt; fi
    case "$opt" in */C000.scala) refuse=yes;; esac
    prev=$opt
done
""" + f"""if [ "$refuse" = yes ]; then echo '{reply}' > "$diag"; echo '1 error found'; exit 1; fi
exit 0""")
        case("listed timeout", root / "listed-timeout", None, listed_timeout=True, reference=reference,
             compiler=NEVER)
        case("recovery", root / "answered", "became equal, take it out", listed_timeout=True, reference=reference,
             compiler=answer)
        for i, (kind, expected, options) in enumerate(plants):
            case(kind, root / str(i), expected, **options)
            reason = ("same place, different message", "same message, one column off",
                      "corrupt scalac code", "oracle refusal changed to built")[i - 16] if i >= 16 else expected
            print(f"plant {i + 1}: refused ({reason})")
        for i, (kind, expected, options) in enumerate(closed):
            case(kind, root / f"closed{i}", expected, **options)
    print(f"{len(plants)} of {len(plants)} planted bad records failed", flush=True)
    kinds = list(dict.fromkeys(name for name, _, _ in closed))
    print(f"fails closed: {len(closed)} of {len(closed)} plants failed the run: " + ", ".join(kinds), flush=True)
    print("listed timeout control passed; a listed timeout that answered failed the run", flush=True)
    print("matching refusal control passed", flush=True)
    # Each form's last line is refused with any one of its kinds at zero: the gate's line every kind but those of
    # WHOLE_ONLY, the whole those as well.
    for kinds in (line_kinds(True), KINDS):
        for kind in kinds:
            empty_kind_plant("array-classes", kinds, kind)
    ran += 1
    completed["empty plant kind"] += 1
    print(summary("array-classes", ran, completed, line_kinds(sample)))


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from run import run

    checked_selftest(run)
