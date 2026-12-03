"""The class-file oracle's self-test: planted faults, each beside its control (the plant must turn the run red, its
unplanted twin must leave it green), run first in every run.

THE ORACLE's (O5): an access flag altered and a method handle's kind changed to static in the BYTES of a class file
this compiler wrote (read again by the one reader); an attribute dropped (`InnerClasses`, `EnclosingMethod`), a
missing `$deserializeLambda$`, a class absent on one side, a reference removed from a method's list, in a copy of
scalac's record; a refused program dropped from the run; a scalac rejection recorded as a build; a rule wider than
its family. THE TABLE's (fail-closed.md): a record missing, malformed, duplicated, of an unknown cell; this
compiler timing out, panicking, refusing with no located error (through a wrapper binary); a listed line bound to
another record; the whole form's summary recorded from a run that saw an abnormal build. THE LIST's (six-rules.md):
a listed observation that changes in a field the rows do not show; a line whose mechanism the run does not compute;
a line of a cell that became equal; the oracle's header changed; a tool that made the record changed. A plant that
must stay GREEN: every method's source line moved.
THE LDC AND CATCH ROWS' (class_bytes.py, in the bytes): an ldc's class, an ldc'd handle's kind, an ldc'd method type,
an ldc'd dynamic constant, a handler's catch type changed; two handlers swapped; a handler removed.
THE OPTIONS' (six-rules.md 4): for each option sides.py gives this compiler (`--diagnostics`, `--products`, `--target
jvm`, `--classpath`, `--no-cache`), a wrapper that drops it, red by the line naming its effect; a wrapper that drops
nothing, green. A refusal on stderr alone with its diagnostics file written empty: its own state, not a refusal.
THE JVM's: tests/support/jvm.py's planted launches, then every launch of the suite's files through it.
THE TWO BINARIES' (moved.py): a head that changes one row of an unclaimed rule; a head that turns a claimed row
(green under its claim, red under another); a head that breaks an equal row, in a copy and through a wrapper that
edits the bytes this compiler wrote; a claim naming a rule no row carries; the summary's record changed, and a tool
it was made with changed.
A BUILD's VALIDITY, ITS END, ITS CAPTURE, ITS OUTPUTS AND THE ORDER OF ITS REFERENCES, each through the suite's own
entry, red by its own effect beside its control: a class
whose constructor's `max_stack` a wrapper sets to 0 after the build (`verified`: the build abnormal, the class named
with its VerifyError; a class whose initialiser prints links without printing, green); two calls swapped by a
wrapper in a method that already differs from scalac's by its boxing (`order`: the two-binary record's row of the
references' order); a compiler that cannot start, exit 127 (`verdict`); a capture whose binding names other source
bytes, another scalac or other options (`capture`: stale, its classes not read); a wrapper that ends 0 without
running the compiler, in the directory of an earlier build of the same cell (`fresh`: nothing left to read).
A PLANT's SUBJECT (`subject`): a plant whose subject no build or record holds (a cell that built nothing, a predicate
no built cell satisfies) is a named red of the self-test, `the plant <name> has no subject: <why>`, counted as `no
subject`, and the other plants go on; a plant that could not run never counts as one that passed. Its plants: the
subject of the bytes' plants through a wrapper that ends 0 without running the compiler, in a fresh directory and
over an earlier build's, each named; the real compiler in that used directory, green.
THE POPULATION's (`population`): the whole form over a capture's population (run.population_scope), in captures made
here with no scalac: a pin or a listed line of a program in the population binds, one outside it is not judged and
is said, as is a pin of a program the tree's whole form does not hold; a population that names a program whose
directory is absent; `--record` over a partial population or a capture that names none, refused; a program of the
whole form built abnormally, red by name as `judge` judges it over any population and on master's side of two
binaries, and a run that counts it with its named red skipped red by the exit's invariant (`abnormal_plants`)."""
import contextlib
import copy
import gzip
import json
import os
import stat
import struct
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run as R  # noqa: E402
import rules  # noqa: E402
import sides  # noqa: E402
import class_file_rows  # noqa: E402
import class_bytes  # noqa: E402
import compare  # noqa: E402
import jvm  # noqa: E402
import moved as M  # noqa: E402
from classdiff import ClassFile, Reader  # noqa: E402
import capture as lifted_capture  # noqa: E402


class NoSubject(Exception):
    pass


def subject(found, why):
    """The first of `found`, or NoSubject saying why there is none."""
    for x in found:
        return x
    raise NoSubject(why)


def classes_of(obs, cid):
    """A build's classes, or NoSubject naming the cell that built nothing and how its build ended."""
    if obs.get("classes"):
        return obs["classes"]
    b = obs.get("build") or {}
    how = obs.get("error") or b.get("abnormal") or f"exit {b.get('exit')}"
    raise NoSubject(f"the cell {cid} built nothing ({how}{'; its classes do not link' if obs.get('unlinked') else ''})")


def judged(records, observations, known=None):
    reds, _, details = R.judge(records, observations, known or {})
    return reds, details


def listed(records, observations):
    """The list the pair makes: every (cell, mechanism) bound to both digests."""
    _, _, details = R.judge(records, observations, {})
    return {(c, m): (R.sha(records[c])[:16], R.sha(observations[c])[:16]) for c, ds in details.items() for m, _ in ds}


def pool_offsets(data):
    """{index: byte offset of the entry's tag} of a class file's constant pool, and the offset after it."""
    r = Reader(data)
    r.take(8)
    count = r.u2()
    out, i = {}, 1
    while i < count:
        out[i] = r.at
        tag = r.u1()
        if tag == 1:
            r.take(r.u2())
        elif tag in (3, 4):
            r.take(4)
        elif tag in (5, 6):
            r.take(8)
            i += 1
        elif tag in (7, 8, 16, 19, 20):
            r.take(2)
        elif tag in (9, 10, 11, 12, 17, 18):
            r.take(4)
        elif tag == 15:
            r.take(3)
        i += 1
    return out, r.at


def with_flags(data, flags):
    _, end = pool_offsets(data)
    return data[:end] + struct.pack(">H", flags) + data[end + 2:]


def with_static_handles(data):
    """Each method handle of the class file whose kind is not REF_invokeStatic made REF_invokeStatic; None where no
    handle is of another kind."""
    offsets, _ = pool_offsets(data)
    b = bytearray(data)
    changed = False
    for at in offsets.values():
        if b[at] == 15 and b[at + 1] in (5, 7, 9):
            b[at + 1] = 6
            changed = True
    return bytes(b) if changed else None


def with_handle_kind(data, kind):
    offsets, _ = pool_offsets(data)
    b = bytearray(data)
    for at in offsets.values():
        if b[at] == 15 and b[at + 1] == 6 and kind != 6:
            b[at + 1] = kind
            return bytes(b)
    return None


def method_code(data):
    """{(name, descriptor): offset of its Code attribute's body (its max_stack)} of a class file's methods."""
    offsets, at = pool_offsets(data)

    def u2(o):
        return struct.unpack_from(">H", data, o)[0]

    def utf8(i):
        o = offsets[i]
        return data[o + 3:o + 3 + u2(o + 1)].decode("utf-8", "surrogateescape")
    at += 6
    at += 2 + 2 * u2(at)
    out = {}
    for group in ("fields", "methods"):
        count = u2(at)
        at += 2
        for _ in range(count):
            name, desc, attrs = utf8(u2(at + 2)), utf8(u2(at + 4)), u2(at + 6)
            at += 8
            for _ in range(attrs):
                attr, n = utf8(u2(at)), struct.unpack_from(">I", data, at + 2)[0]
                if group == "methods" and attr == "Code":
                    out[(name, desc)] = at + 6
                at += 6 + n
    return out


def manifest_classes(args):
    out = Path(args[args.index("--products") + 1])
    man = json.loads((out / "teq-products.json").read_text())
    return out, sorted(c for p in man["products"] for c in p["classes"] if c.endswith(".class"))


def zero_max_stack(args, every=False, field=0):
    """The wrapper's edit (a class that does not verify): `max_stack` (`field` 0; `max_locals`, 2) 0 in the first
    constructor whose code uses it, of the first class the products manifest lists that has one (of every such class
    where `every`)."""
    out, names = manifest_classes(args)
    edited = 0
    for rel in names:
        data = (out / rel).read_bytes()
        at = next((o + field for (n, _), o in sorted(method_code(data).items())
                   if n == "<init>" and data[o + field:o + field + 2] != b"\0\0"), None)
        if at is not None:
            (out / rel).write_bytes(data[:at] + b"\0\0" + data[at + 2:])
            print(rel[:-len(".class")])
            edited += 1
            if not every:
                return
    if not edited:
        raise SystemExit("no constructor that uses the stack")


def swap_calls(args):
    """The wrapper's edit (two calls in another order): `Main$.f`'s calls of `a` and `b` swapped."""
    out, _ = manifest_classes(args)
    dest = out / "Main$.class"
    data = dest.read_bytes()
    cf = ClassFile(data)
    f = [m for m in cf.methods if m[1] == "f"]
    if not f:
        raise SystemExit("Main$ has no method f")
    code = dict(f[0][3])["Code"]
    calls = [i for i in code[2] if i[1] in (0xB6, 0xB7, 0xB8) and i[2][2][1] in ("a", "b")]
    if len(calls) != 2:
        raise SystemExit(f"f calls a and b {len(calls)} times")
    start = [o for (n, _), o in method_code(data).items() if n == "f"][0] + 8
    x, y = start + calls[0][0] + 1, start + calls[1][0] + 1
    b = bytearray(data)
    b[x:x + 2], b[y:y + 2] = data[y:y + 2], data[x:x + 2]
    dest.write_bytes(bytes(b))


ORDER = """object Main:
  var s = 0
  def a(): Unit = { s = s * 10 + 1 }
  def b(): Unit = { s = s * 10 + 2 }
  def f(): Any = { a(); b(); 3 }
  def main(args: Array[String]): Unit = { f(); println(s) }
"""
INIT = """object Init:
  println("initialised")
  def main(args: Array[String]): Unit = ()
"""
CAPTURED = ('object Main { def f: String = "old"; def main(args: Array[String]): Unit = println(f) }\n',
            'object Main { def f: Int = 2; def main(args: Array[String]): Unit = println(f) }\n')


def wrapper(work, name, body):
    p = Path(work) / name
    p.write_text("#!/bin/sh\n" + body + "\n")
    p.chmod(p.stat().st_mode | stat.S_IEXEC)
    return str(p)


def bytes_subject(work, teq, cell):
    """The subject of the plants in the bytes: this compiler's build of `cell` in `work`, its first class with
    BootstrapMethods and that class's bytes."""
    obs = sides.side(work, cell[0], cell[1], None, teq)
    classes = classes_of(obs, cell[0])
    name = subject((n for n in classes if classes[n]["attributes"].get("BootstrapMethods")),
                   f"no class of the cell {cell[0]}'s build holds BootstrapMethods")
    return obs, name, (Path(work) / cell[0] / "tq" / (name + ".class")).read_bytes()


BUILT = {"exit": 0, "timed_out": False, "abnormal": None, "diagnostics": [], "stderr": ""}


def run_all(teq, work, records):
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    results = []

    def plant(kind, name, red, control_green):
        results.append((kind, name, bool(red), bool(control_green)))

    @contextlib.contextmanager
    def section(name):
        try:
            yield
        except NoSubject as e:
            print(f"self-test: the plant {name} has no subject: {e}")
            results.append(("no subject", name, False, True))

    built = {c: r for c, r in records.items() if r["build"]["exit"] == 0}
    pick = lambda pred, what: subject((c for c in sorted(built) if pred(built[c])),  # noqa: E731
                                      f"no cell scalac built holds {what}")
    same = {c: copy.deepcopy(r) for c, r in records.items()}
    base_reds, _ = judged(records, same)
    control = not base_reds
    cell = rejected = x = None

    # O5, in the bytes: this compiler's own build of a closure cell, read again by the one reader.
    with section("an access flag altered in the bytes, a method handle's kind changed in the bytes"):
        cell = subject((c for c in R.population.cells() if c[0] == "companion_nested_closures"),
                       "the cell companion_nested_closures is not among the cells")
        obs, name, data = bytes_subject(work / "bytes", teq, cell)
        unplanted = class_file_rows.read_class(data)
        twin = class_file_rows.read_class(bytes(data))
        flagged = class_file_rows.read_class(with_flags(data, int(unplanted["access"], 16) ^ 0x0010))
        plant("oracle", "an access flag altered in the bytes", flagged["access"] != unplanted["access"], twin == unplanted)
        mutated = subject((m for m in (with_static_handles(data), with_handle_kind(data, 5)) if m is not None),
                          f"no method handle of {name} is of a kind that can be changed")
        m_rows = class_file_rows.read_class(mutated)
        rec_one = {"build": obs["build"], "classes": {name: unplanted}}
        st, diff = R.cell_differences(rec_one, {"build": obs["build"], "classes": {name: m_rows}})
        plant("oracle", "a method handle's kind changed in the bytes",
              any(m == rules.HANDLE[0] for m, _ in diff), not R.cell_differences(rec_one, {"build": obs["build"], "classes": {name: twin}})[1])

    # O5, in a copy of scalac's record.
    def mutate(pred, what, change, label, mech=None):
        with section(label):
            cid = pick(pred, what)
            o = copy.deepcopy(same)
            change(o[cid])
            reds, details = judged(records, o)
            ok = bool(reds) and (mech is None or any(m == mech for m, _ in details[cid]))
            plant("oracle", label, ok, control)

    def has_attr(a):
        return lambda r: any(a in c["attributes"] for c in r["classes"].values())

    def drop_attr(a):
        def f(r):
            c = subject((c for c in r["classes"].values() if a in c["attributes"]), f"no class holds {a}")
            del c["attributes"][a]
        return f
    def flag(r):
        c = subject(iter(r["classes"].values()), "the cell holds no class")
        c["access"] = f"{int(c['access'], 16) ^ 0x0010:#06x}"
    mutate(lambda r: True, "a class", flag, "an access flag altered in a copy of scalac's record")

    def to_static(r):
        for c in r["classes"].values():
            for b in c["attributes"].get("BootstrapMethods", []):
                for arg in b["arguments"]:
                    if arg[0] == "handle" and arg[1] != "REF_invokeStatic":
                        arg[1] = "REF_invokeStatic"
                        return
    mutate(lambda r: any(arg[0] == "handle" and arg[1] != "REF_invokeStatic" for c in r["classes"].values()
                         for b in c["attributes"].get("BootstrapMethods", []) for arg in b["arguments"]),
           "a bootstrap's handle that is not static",
           to_static, "an implementation handle made static in a copy of scalac's record", rules.HANDLE[0])
    mutate(has_attr("InnerClasses"), "InnerClasses", drop_attr("InnerClasses"), "InnerClasses dropped")
    mutate(has_attr("EnclosingMethod"), "EnclosingMethod", drop_attr("EnclosingMethod"), "EnclosingMethod dropped")

    def no_deserializer(r):
        c = subject((c for c in r["classes"].values() if any(k.startswith("$deserializeLambda$") for k in c["methods"])),
                    "no class holds $deserializeLambda$")
        del c["methods"][subject((k for k in c["methods"] if k.startswith("$deserializeLambda$")),
                                 "no method $deserializeLambda$")]
    mutate(lambda r: any(k.startswith("$deserializeLambda$") for c in r["classes"].values() for k in c["methods"]),
           "$deserializeLambda$", no_deserializer, "$deserializeLambda$ missing", rules.DESERIALIZE[0])
    mutate(lambda r: len(r["classes"]) > 1, "two classes", lambda r: r["classes"].pop(sorted(r["classes"])[0]),
           "a class absent here")

    def drop_ref(r):
        m = subject((m for c in r["classes"].values() for m in c["methods"].values() if m["refs"]),
                    "no method holds a reference")
        m["refs"].pop()
    mutate(lambda r: any(m["refs"] for c in r["classes"].values() for m in c["methods"].values()),
           "a method with a reference", drop_ref, "a reference removed from a method's list")

    with section("a program dropped from the run"):
        refused = "public_in_binary_private_constructor" if "public_in_binary_private_constructor" in records else \
            subject(sorted(records), "the record holds no cell")
        o = {c: r for c, r in same.items() if c != refused}
        plant("oracle", "a program dropped from the run", judged(records, o)[0], control)
    with section("a scalac rejection recorded as a build"):
        rejected = subject((c for c, r in records.items() if r["build"]["exit"] != 0), "the record holds no cell scalac rejects")
        bad = copy.deepcopy(records[rejected])
        bad["build"]["exit"], bad["build"]["diagnostics"] = 0, []
        plant("oracle", "a scalac rejection recorded as a build", R.validate(rejected, bad), not R.validate(rejected, records[rejected]))
    wide = rules.TABLE + [("present", "*", ("a wide rule", rules.D + "x"))]
    plant("oracle", "a rule wider than its family", rules.check_table(wide), not rules.check_table(rules.TABLE))
    with section("an attribute the one reader cannot read, alike on both sides"):
        cannot = pick(lambda r: True, "a class")
        ua, ub = copy.deepcopy(records[cannot]), copy.deepcopy(records[cannot])
        for o in (ua, ub):
            c0 = o["classes"][subject(sorted(o["classes"]), f"the cell {cannot} holds no class")]
            c0["attributes"]["RuntimeVisibleTypeAnnotations"] = ["cannot read", 4]
            c0["unread"] = ["RuntimeVisibleTypeAnnotations"]
        plant("oracle", "an attribute the one reader cannot read, alike on both sides",
              [r[2] for r in compare.rows(ua, ub)[1]] == ["unread"], not compare.rows(records[cannot], records[cannot])[1])

    # fail-closed: the table's faults.
    text = R.record_text()
    lines = text.splitlines()

    def loads(t):
        try:
            R.load_record(t)
            return False
        except R.Red:
            return True
    with section("a record malformed, a record duplicated"):
        first = subject((i for i, l in enumerate(lines) if l and not l.startswith("#")), "the record holds no line")
        plant("table", "a record malformed", loads("\n".join(lines[:first] + [lines[first][:40]] + lines[first + 1:])), not loads(text))
        plant("table", "a record duplicated", loads("\n".join(lines + [lines[first]])), not loads(text))
    o = dict(same)
    with section("a record missing, a record of an unknown cell"):
        missing = subject(sorted(records), "the record holds no cell")
        r2 = {c: r for c, r in records.items() if c != missing}
        plant("table", "a record missing", judged(r2, o)[0], control)
        plant("table", "a record of an unknown cell", judged({**records, "no_such_cell": records[missing]}, same)[0], control)
    known = listed(records, R_obs(records))
    with section("a listed line bound to another record"):
        other = copy.deepcopy(records)
        c0 = subject((c for c, _ in sorted(known)), "the list a copy of the record makes holds no line")
        other[c0]["build"]["diagnostics"].append({"severity": "warning", "file": "x", "line": 1, "column": 1, "message": ["planted"]})
        plant("table", "a listed line bound to another record", judged(other, R_obs(records), known)[0],
              not judged(records, R_obs(records), known)[0])

    small = ("planted", {"planted.scala": "object Planted:\n  def main(args: Array[String]): Unit = println(1)\n"}, None, "plant")
    limit = sides.LIMIT["teq"]
    try:
        sides.LIMIT["teq"] = 3
        ctl = not sides.side(work / "unwrapped", small[0], small[1], None, teq)["build"]["abnormal"]
        for label, body in (("this compiler timing out", "sleep 30"),
                            ("this compiler panicking", "echo \"thread 'main' panicked at src/x.rs:1:1\" >&2; exit 101"),
                            ("a refusal with no located error", "echo refused >&2; exit 1"),
                            ("a missing binary", None)):
            w = wrapper(work, label.replace(" ", "_"), body) if body else str(work / "no-such-binary")
            try:
                ob = sides.side(work / "wrapped", small[0], small[1], None, w)
                red = ob["build"]["abnormal"]
            except OSError:
                red = True
            plant("table", label, red, ctl)
    finally:
        sides.LIMIT["teq"] = limit
    no_rejection = "the record holds no cell scalac rejects"
    with section("this compiler panicking on a listed cell, the list naming the cell alone or holding that very line"):
        subject([rejected] if rejected else [], no_rejection)
        plant("table", "this compiler panicking on a listed cell, the list naming the cell alone",
              judged({"p": records[rejected]}, {"p": {"build": {**records[rejected]["build"], "abnormal": "panicked", "exit": 101}}},
                     {("p", "-"): ("", "")})[0], True)
        panicked = {"p": {"build": {**records[rejected]["build"], "abnormal": "panicked", "exit": 101}}}
        plant("table", "this compiler panicking on a cell, the list holding that very line",
              judged({"p": records[rejected]}, panicked, listed({"p": records[rejected]}, panicked))[0],
              bool(listed({"p": records[rejected]}, panicked)))

    abnormal_wf = {"wf_planted": "abnormal", "planted": "both build"}
    refused_record = R.record_refusals(abnormal_wf, [])
    plant("table", "a whole run that saw an abnormal build records its summary",
          any("wf_planted" in r for r in refused_record), not R.record_refusals({**abnormal_wf, "wf_planted": "both build"}, []))

    # six rules: the list.
    obs2 = R_obs(records)
    with section("a listed observation changed in a field the rows do not show or its diagnostic moved"):
        some = subject((c for c, _ in sorted(known) if "run" in obs2[c] or obs2[c].get("classes")),
                       "no listed cell of a copy of the record built")
        moved = copy.deepcopy(obs2)
        moved[some]["build"]["stderr"] = "planted"
        plant("list", "a listed observation changed in a field the rows do not show", judged(records, moved, known)[0],
              not judged(records, obs2, known)[0])
        warned = copy.deepcopy(obs2)
        warned[some]["build"]["diagnostics"].append({"severity": "warning", "file": "x", "line": 1, "column": 1, "message": ["planted"]})
        known_warned = listed(records, warned)
        elsewhere = copy.deepcopy(warned)
        elsewhere[some]["build"]["diagnostics"][-1]["line"] = 2
        plant("list", "a listed observation's diagnostic moved to another line", judged(records, elsewhere, known_warned)[0],
              not judged(records, warned, known_warned)[0])
    with section("a line whose mechanism the run does not compute, a listed cell that became equal"):
        least = subject(sorted(known), "the list a copy of the record makes holds no line")
        renamed = {(c, ("a planted mechanism" if (c, m) == least else m)): v for (c, m), v in known.items()}
        plant("list", "a line whose mechanism the run does not compute", judged(records, obs2, renamed)[0], not judged(records, obs2, known)[0])
        equal = dict(obs2)
        eq_cell = least[0]
        equal[eq_cell] = copy.deepcopy(records[eq_cell])
        plant("list", "a listed cell that became equal", judged(records, equal, known)[0], not judged(records, obs2, known)[0])
    hdr = R.INPUTS.read_text()
    changed = hdr.replace('"3.8.4"', '"3.8.3"', 1)
    plant("list", "the oracle's header changed", R.inputs.bound_oracle(changed) != R.inputs.oracle_text(R.oracle_inputs()),
          R.inputs.bound_oracle(hdr) == R.inputs.oracle_text(R.oracle_inputs()))
    table = work / "binding"
    R.generate(table, R.population.cells(whole=False, scalac_legs=True))
    real = R.oracle_inputs()
    moved_tool = {**real, "tools": {**real["tools"], "tests/support/class_file_rows.py": "0" * 16}}
    plant("list", "a tool that made the record changed", R.inputs.faults(hdr, text, str(table), moved_tool),
          not R.inputs.faults(hdr, text, str(table), real))
    shifted = copy.deepcopy(obs2)
    for o_ in shifted.values():
        for c in o_.get("classes", {}).values():
            for m in c["methods"].values():
                if m.get("line") is not None:
                    m["line"] += 1
    results.append(("green", "every method's source line moved", not judged(records, shifted, known)[0], True))

    # The ldc and catch rows, in the bytes (class_bytes.py).
    base_rows = class_file_rows.read_class(class_bytes.assembled())
    base_rec = {"build": BUILT, "classes": {class_bytes.NAME: base_rows}}
    twin_rows = class_file_rows.read_class(class_bytes.assembled())
    quiet = not R.cell_differences(base_rec, {"build": BUILT, "classes": {class_bytes.NAME: twin_rows}})[1]
    wanted = {"ldc_class": "references: class literal", "handle_kind": "references: constant handle",
              "method_type": "references: other reference", "dynamic": "references: other reference",
              "handlers": "catches"}
    for label, change in class_bytes.PLANTS.items():
        with section(label):
            rows_ = class_file_rows.read_class(class_bytes.assembled(**change))
            _, diff = R.cell_differences(base_rec, {"build": BUILT, "classes": {class_bytes.NAME: rows_}})
            what = wanted[subject(iter(change), "the plant changes nothing")]
            plant("ldc and catches", label, [r[2] for _, r in diff] == [what], quiet)

    # The options, each dropped by a wrapper (six-rules.md 4).
    def dropping(option, count):
        return wrapper(work, "drop" + option.replace("-", "_"), f"""T='{teq}'; D='{option}'; N={count}
n=$#; skip=0
for a do
  if [ $skip -gt 0 ]; then skip=$((skip-1)); elif [ "$a" = "$D" ]; then skip=$((N-1)); else set -- "$@" "$a"; fi
done
shift $n
exec "$T" "$@"
""")
    passthrough = dropping("--no-such-option", 1)
    ctl = sides.side(work / "drop-none", small[0], small[1], None, passthrough)
    ctl_ok = not ctl["build"]["abnormal"] and ctl["build"]["exit"] == 0 and bool(ctl.get("classes"))
    for option, count, effect in (("--diagnostics", 2, "no diagnostics file written"),
                                  ("--products", 2, "no products manifest"),
                                  ("--target", 2, "the command line refused: --products belongs to `teq compiler build --target jvm`"),
                                  ("--no-cache", 1, "wrote the jar cache")):
        ob = sides.side(work / ("drop" + option), small[0], small[1], None, dropping(option, count))
        said = ob["build"]["abnormal"] or ""
        print(f"class-oracle self-test: {option} dropped: {said or 'NOTHING ABNORMAL'}")
        plant("options", f"{option} dropped", effect in said, ctl_ok)
    with section("--classpath dropped"):
        sep = subject((c for c in R.population.cells() if c[0] == "scala_client_of_java_definitions"),
                      "the cell scala_client_of_java_definitions is not among the cells")
        spec = R.population.SEPARATE[sep[0]]
        sep_ctl = sides.separate(work / "drop-none", sep[0], sep[1], spec, passthrough)
        sep_drop = sides.separate(work / "drop--classpath", sep[0], sep[1], spec, dropping("--classpath", 2))
        refused = sep_drop["build"]["exit"] not in (0, None) and not sep_drop["build"]["abnormal"]
        print(f"class-oracle self-test: --classpath dropped: {compare.first_error(sep_drop['build']) if refused else 'NOT REFUSED'}")
        plant("options", "--classpath dropped", refused, sep_ctl["build"]["exit"] == 0 and not sep_ctl["build"]["abnormal"])
    unrec = wrapper(work, "refusal_on_stderr", f"""for a do [ "$prev" = --diagnostics ] && : > "$a"; prev=$a; done
echo "jvm backend: a planted construct" >&2; exit 3""")
    ob = sides.side(work / "unrecorded", small[0], small[1], None, unrec)
    with section("a refusal on stderr alone, its diagnostics file empty"):
        subject([rejected] if rejected else [], no_rejection)
        plant("options", "a refusal on stderr alone, its diagnostics file empty",
              compare.state(ob, ob) == compare.UNRECORDED and compare.state(records[rejected], ob) == compare.UNRECORDED,
              compare.state(ctl, ctl) == "both build")

    # The two binaries (moved.py): master's side a copy that differs in every built cell (R_obs).
    mobs = R_obs(records)
    _, mst, mdet = R.judge(records, mobs, {}, lambda c: False)
    by_rule = [(c, m, r) for c, ds in sorted(mdet.items()) for m, r in ds if m != rules.NOT_EXPLAINED and r[2] == "access"]
    same_moves, same_faults = M.moved(mst, mdet, mst, copy.deepcopy(mdet), mobs, copy.deepcopy(mobs), records)
    plant("green", "master against a copy of itself moves nothing", not same_moves and not same_faults, True)
    with section("the two binaries' rows in a copy (a head that turns, changes or breaks a row; a claim no row carries)"):
        c1, x, r1 = subject(by_rule, "no row of a copy of the record differs by its access flags under a rule")
        c2, y, r2 = subject((e for e in by_rule if e[1] != x), "the rows of a copy that differ by their access flags carry one rule")
        two_binary_plants(records, mobs, mst, mdet, c1, x, r1, c2, y, r2, plant)

    # The two binaries through a wrapper that edits the bytes this compiler wrote (six-rules.md 6).
    flip = wrapper(work, "flip_final", f"""'{teq}' "$@"; s=$?
python3 -I -B '{Path(__file__).resolve()}' --flip-final "$@" || exit 70
exit $s""")
    with section("a head whose bytes break an equal row, through a wrapper"):
        cid = subject([cell] if cell else [], "the cell companion_nested_closures is not among the cells")[0]
        rec_c = {cid: records[cid]}
        m1 = {cid: sides.side(work / "two-master", cid, cell[1], None, teq)}
        h1 = {cid: sides.side(work / "two-head", cid, cell[1], None, flip)}
        h0 = {cid: sides.side(work / "two-control", cid, cell[1], None, teq)}
        _, s1, d1 = R.judge(rec_c, m1, {}, lambda c: False)
        _, s2, d2 = R.judge(rec_c, h1, {}, lambda c: False)
        _, s0, d0 = R.judge(rec_c, h0, {}, lambda c: False)
        wm, wf = M.moved(s1, d1, s2, d2, m1, h1, rec_c)
        cm, cf = M.moved(s1, d1, s0, d0, m1, h0, rec_c)
        print(f"class-oracle self-test: a head through the byte-editing wrapper moved {dict(Counter(m[0] for m in wm))} "
              f"({h1[cid]['build']['exit']}, {h1[cid]['build']['abnormal']}); master against itself built twice moved {len(cm)}")
        plant("two binaries", "a head whose bytes break an equal row, through a wrapper",
              any(m[0] == "broken" for m in wm) and M.judge_moves(wm, [], d1, d2), not cm and not cf)

    # The summary's record (moved.py).
    with section("the summary's record changed, a tool the summary was made with changed"):
        subject([x] if x else [], "no rule of the two binaries' rows in a copy")
        sm = M.summary(mst, mdet)
        bound = {"population": "p", "scalac": "s", "tools": {"tests/class-oracle/rules.py": "r"}}
        kept = M.render(bound, sm)
        ok_now = not M.compare_summary(kept, bound, sm)
        changed_line = kept.replace(f"\t{sm[('rule', x)][0]}\t", f"\t{sm[('rule', x)][0] + 1}\t", 1)
        plant("two binaries", "the summary's record changed", M.compare_summary(changed_line, bound, sm), ok_now)
        plant("two binaries", "a tool the summary was made with changed",
              M.compare_summary(kept, {**bound, "tools": {"tests/class-oracle/rules.py": "q"}}, sm), ok_now)

    build_plants(work, teq, small, plant, results, section)
    with section("a compiler that builds nothing, the plants in the bytes named"):
        subject_plants(work, teq, subject([cell] if cell else [], "the cell companion_nested_closures is not among the cells"), plant)
    population_plants(work, records, plant)
    abnormal_plants(work, teq, small, plant)

    # Every JVM the suite starts, through tests/support/jvm.py: the helper's planted launches, then the suite's files.
    try:
        n = jvm.suite_self_test(*JVM_SCOPE)
        results.extend(("jvm", f"the helper's planted launch or helper {i}", True, True) for i in range(1, n + 1))
    except AssertionError as e:
        results.append(("jvm", f"the suite's JVM launches: {e}", False, True))

    unrun = sum(1 for k, *_ in results if k == "no subject")
    failed = [f"{k}: {n} (planted {'red' if red else 'GREEN'}, control {'green' if ctl else 'RED'})"
              for k, n, red, ctl in results if not (red and ctl) and k != "no subject"]
    for f in failed:
        print(f"class-oracle self-test FAILED: {f}")
    counts = Counter(k for k, _, red, ctl in results if red and ctl)
    last = (f"class-oracle self-test: {len(results) - len(failed) - unrun} of {len(results)} plants passed (oracle "
            f"{counts['oracle']}, table {counts['table']}, list {counts['list']}, ldc and catches "
            f"{counts['ldc and catches']}, options {counts['options']}, two binaries {counts['two binaries']}, jvm "
            f"{counts['jvm']}, green {counts['green']}; verified {counts['verified']}, order {counts['order']}, verdict "
            f"{counts['verdict']}, capture {counts['capture']}, fresh {counts['fresh']}, subject {counts['subject']}, "
            f"population {counts['population']}; no subject {unrun})")
    return not failed and not unrun and all(counts[k] for k in KINDS), last


def two_binary_plants(records, mobs, mst, mdet, c1, x, r1, c2, y, r2, plant):
    """The two binaries' plants in a copy: master's side `mobs`, a head made from it by changing rows' access flags."""
    def head(*changes):
        h = copy.deepcopy(mobs)
        for cid, row, value in changes:
            cls, member = row[0], row[1].split(" ", 1)[1]
            group = "methods" if row[1].startswith("method ") else "fields"
            h[cid]["classes"][cls][group][member]["access"] = value
        _, hst, hdet = R.judge(records, h, {}, lambda c: False)
        return hst, hdet, h

    def verdict(hst, hdet, h, claims):
        moves, faults = M.moved(mst, mdet, hst, hdet, mobs, h, records)
        return moves, faults + M.judge_moves(moves, claims, mdet, hdet)
    turn = (c1, r1, r1[3])
    hst, hdet, hh = head(turn)
    moves, reds = verdict(hst, hdet, hh, [x])
    good = not reds and [m[0] for m in moves] == ["turned"]
    plant("green", "a head that turns a claimed row, under its claim", good, True)
    plant("two binaries", "a head that turns a row, under another rule's claim", verdict(hst, hdet, hh, [y])[1], good)
    other = f"{int(r2[3], 16) ^ 0x0001:#06x}"
    plant("two binaries", "a head that changes one row of an unclaimed rule",
          verdict(*head(turn, (c2, r2, other)), [x])[1], good)
    fc = subject(((c, cls, k, f) for c in sorted(records) for cls, cc in sorted(records[c].get("classes", {}).items())
                  for k, f in sorted(cc["fields"].items())), "no class of the record holds a field")
    broken_v = f"{int(fc[3]['access'], 16) ^ 0x0040:#06x}"
    bst, bdet, bh = head(turn, (fc[0], (fc[1], "field " + fc[2]), broken_v))
    bm, breds = verdict(bst, bdet, bh, [x])
    plant("two binaries", "a head that breaks an equal row", breds and any(m[0] == "broken" for m in bm), good)
    plant("two binaries", "a claim naming a rule no row carries", verdict(hst, hdet, hh, [x, "a rule no row carries"])[1], good)


def subject_plants(work, teq, cell, plant):
    """The plants in the bytes through a compiler that ends 0 and builds nothing: their subject named missing, by the
    cell, in a fresh directory and over an earlier build's; the real compiler in that used directory, green."""
    noop = wrapper(work, "noop_subject", "exit 0")

    def named(where, binary):
        try:
            bytes_subject(work / where, binary, cell)
            return None
        except NoSubject as e:
            return str(e)
    fresh = named("subject-fresh", noop)
    first = named("subject-used", teq)
    reused = named("subject-used", noop)
    again = named("subject-used", teq)
    print(f"class-oracle self-test: the subject of the plants in the bytes, through a compiler that builds nothing: "
          f"{fresh}; over an earlier build's directory: {reused}; the real compiler there again: {again or 'a subject'}")
    want = f"the cell {cell[0]} built nothing (exit 0 with no diagnostics file written)"
    plant("subject", "a compiler that ends 0 and builds nothing", fresh == want, first is None and again is None)
    plant("subject", "a compiler that ends 0 and builds nothing, over an earlier build's directory", reused == want,
          first is None and again is None)


def population_plants(work, records, plant):
    """The whole form over a capture's population through the run's own scoping (run.population_scope,
    binding_pins, binding_lines, record_population_refusal), in a capture made here with no scalac: Alpha holds no
    pin and no listed line, Beta a pin, Gamma a listed `does not link` line."""
    cap = work / "population"
    stems = ("Alpha", "Beta", "Gamma")
    wf = [(f"wf_{s}", {f"{s}.scala": ""}, None, "whole") for s in stems]
    for s in stems:
        sides.sc.emptied(cap / s)
    beta = [["Beta$", "Beta$", "java.lang.VerifyError: planted"]]
    pins = {"wf_Beta": sides.pin_line(beta)}
    rec = {"build": BUILT, "classes": {}}
    gamma = {"build": BUILT, "unlinked": [["Gamma$", "Gamma$", "java.lang.VerifyError: planted"]]}
    other = {"build": BUILT, "unlinked": [["Gamma$", "Gamma$", "java.lang.VerifyError: another"]]}
    line = {("wf_Gamma", compare.UNLINKED): (R.sha(rec)[:16], R.sha(gamma)[:16])}

    def scope(named, all_pins=pins):
        (cap / lifted_capture.POPULATION).unlink(missing_ok=True)
        if named is not None:
            lifted_capture.write_population(cap, [Path(f"{s}.scala") for s in named])
        return R.population_scope(cap, wf, all_pins, set(line))

    def run(named, beta_pins=pins, gamma_obs=gamma):
        """(reds, the population's words) of a whole run over the population `named`, each program in it observed:
        Beta's class of scalac's does not link, Gamma's of this compiler's does not link."""
        inside, said, faults, _ = scope(named, beta_pins)
        reds = faults + sides.pin_faults({c: beta for c in inside if c == "wf_Beta"}, R.binding_pins(beta_pins, inside))
        ids = inside - {"wf_Beta"}
        obs = {c: gamma_obs if c == "wf_Gamma" else rec for c in ids}
        reds += R.judge({c: rec for c in ids}, obs, R.binding_lines(line, ids, set()), lambda c: not c.startswith("wf_"))[0]
        return reds, said[-1]
    whole = run(stems)
    print(f"class-oracle self-test: the population: whole {whole}; one program {run(['Alpha'])}")
    green = not whole[0] and whole[1] == "population: whole, 3 programs"
    alone = run(["Alpha"])
    plant("population", "a one-program population: a pin and a listed line outside it not judged, and said",
          not alone[0] and alone[1] == "population: partial, 1 of 3 whole-form programs; outside it and not judged: "
                                      "1 pins (wf_Beta), 1 listed lines of 1 programs", green)
    plant("population", "a one-program population of a pinned program, its pin removed",
          any("no line pins it" in r for r in run(["Beta"], beta_pins={})[0]), not run(["Beta"])[0])
    plant("population", "a one-program population of a program with a listed line, the observation changed",
          any("`does not link` line is stale" in r for r in run(["Gamma"], gamma_obs=other)[0]), not run(["Gamma"])[0])
    inside, _, _, named = scope(["Alpha"])
    partial = R.record_population_refusal(named, inside, wf) or ""
    inside, _, _, named = scope(None)
    unnamed = R.record_population_refusal(named, inside, wf) or ""
    inside, _, _, named = scope(stems)
    plant("population", "--record over a partial population, and over a capture that names none",
          partial.startswith("--record writes the summary of the whole population, and this capture's is partial: 1 of 3")
          and unnamed.startswith("--record needs a capture that names its population"),
          R.record_population_refusal(named, inside, wf) is None)
    plant("population", "a population that names a program whose directory is absent",
          any("names Delta, whose directory is absent" in r for r in run([*stems, "Delta"])[0]), green)
    gone = run(stems, beta_pins={**pins, "wf_Zeta": sides.pin_line(beta)})
    plant("population", "a pin of a program the tree's whole form does not hold: not judged, and said",
          not gone[0] and gone[1] == "population: whole, 3 programs; outside it and not judged: 1 pins (wf_Zeta), "
                                     "0 listed lines of 0 programs", green)


def abnormal_plants(work, teq, small, plant):
    """An abnormal build of this compiler's for a program of the whole form, judged as the run judges it (`judge`:
    the program not held, as over any population, a partial one included; master's side of two binaries with no
    list): built through a wrapper that ends 70 after the build, red by name on either side; built again by the real
    compiler, green."""
    ended = wrapper(work, "ends_70", f"""'{teq}' "$@" > /dev/null 2>&1; exit 70""")
    cid = "wf_" + small[0]
    recs = {cid: sides.side(work / "abnormal-real", cid, small[1], None, teq)}
    again = sides.side(work / "abnormal-again", cid, small[1], None, teq)
    broken = sides.side(work / "abnormal-ended", cid, small[1], None, ended)
    want = f"{cid}: abnormal: {broken['build']['abnormal']} (an abnormal build is never held by a listed line)"
    head = lambda o: R.judge(recs, {cid: o}, {}, lambda c: not c.startswith("wf_"))[0]  # noqa: E731
    master = lambda o: R.judge(recs, {cid: o}, {}, lambda c: False, lists=False)[0]  # noqa: E731
    print(f"class-oracle self-test: a whole-form program built abnormally: {head(broken)}")
    plant("population", "a whole-form program of a partial population built abnormally (exit 70)",
          bool(broken["build"]["abnormal"]) and want in head(broken), not head(again))
    plant("two binaries", "master's build of a whole-form program abnormal in the two-binary mode",
          bool(broken["build"]["abnormal"]) and want in master(broken), not master(again))
    named, states, _ = R.judge(recs, {cid: broken}, {}, lambda c: not c.startswith("wf_"))
    missed = [r for r in named if ": abnormal: " not in r]
    counted = Counter(states.values())["abnormal"]
    fired = R.counted_abnormal_reds(counted, missed)
    print(f"class-oracle self-test: a run that counts {counted} abnormal builds with their named reds skipped: {fired}")
    plant("verdict", "a run that counts an abnormal build, its named red skipped, exits red by the invariant",
          counted == 1 and not missed and any("never exits 0" in r for r in fired),
          not R.counted_abnormal_reds(0, []) and not R.counted_abnormal_reds(counted, named))


KINDS = ("oracle", "table", "list", "ldc and catches", "options", "two binaries", "jvm", "green", "verified", "order",
         "verdict", "capture", "fresh", "subject", "population")
JVM_SCOPE = tuple(map(str, (HERE, HERE.parent / "lifted-members", HERE.parent / "support" / "class_file_rows.py")))


def R_obs(records):
    """An observation that differs from scalac's in each built cell: every method's access flags with ACC_SYNTHETIC
    toggled (the list's plants need differences to list)."""
    out = copy.deepcopy(records)
    for o in out.values():
        for c in o.get("classes", {}).values():
            for m in c["methods"].values():
                m["access"] = f"{int(m['access'], 16) ^ 0x1000:#06x}"
    return out


def flip_final(args):
    """The wrapper's edit (a head that breaks an equal row): ACC_SYNTHETIC set on the first class file the products
    manifest lists."""
    out, names = manifest_classes(args)
    first = names[0]
    data = (out / first).read_bytes()
    access = class_file_rows.read_class(data)["access"]
    (out / first).write_bytes(with_flags(data, int(access, 16) | 0x1000))


def build_plants(work, teq, small, plant, results, section):
    """The plants of a build's validity, its end, its capture, its outputs and the order of its references (the
    module's doc), each through the suite's own entry."""
    me = Path(__file__).resolve()

    def edited(name, mode):
        return wrapper(work, name, f"""'{teq}' "$@"; s=$?
[ $s = 0 ] && {{ python3 -I -B '{me}' {mode} "$@" > /dev/null || exit 70; }}
exit $s""")

    # verified: a class that does not verify, its classes not read and the class named with the verifier's line; red
    # where the list does not hold the program in that state.
    ctl = sides.side(work / "verified-control", small[0], small[1], None, teq)
    ctl_ok = not ctl["build"]["abnormal"] and bool(ctl.get("classes"))
    ob = sides.side(work / "verified", small[0], small[1], None, edited("zero_max_stack", "--zero-max-stack"))
    said = json.dumps(ob.get("unlinked"))
    print(f"class-oracle self-test: a constructor's max_stack set to 0: {said[:300]}")
    reds = R.judge({"wf_p": ctl}, {"wf_p": ob}, {}, lambda c: not c.startswith("wf_"))[0]
    plant("verified", "a class whose constructor's max_stack is 0, the program listed nowhere",
          "VerifyError" in said and "Planted$" in said and "classes" not in ob
          and any("differs by `does not link` and is not listed" in r for r in reds), ctl_ok)
    unlinked_plants(work, teq, edited, plant, section)
    init = sides.side(work / "init", "init", {"Init.scala": INIT}, None, teq)
    ran = sides.run_main(work / "init" / "init" / "tq", "Init") if init.get("classes") else {"stdout": ""}
    results.append(("green", "a class whose initialiser prints links without running it (and prints when run)",
                    not init["build"]["abnormal"] and "Init$" in init.get("classes", {}) and ran["stdout"] == "initialised\n",
                    True))

    # order: two calls swapped beside a boxing difference, through the two-binary record.
    order = ("order", {"Order.scala": ORDER}, None)
    om = sides.side(work / "order-master", *order, teq)
    oh = sides.side(work / "order-head", *order, edited("swap_calls", "--swap-calls"))
    oc = sides.side(work / "order-control", *order, teq)
    with section("two calls swapped in a method that differs from scalac's by its boxing, or where both are in a "
                 "family's delta"):
        order_plants(om, oh, oc, plant)
    end_plants(work, teq, small, plant, ctl_ok)


def order_plants(om, oh, oc, plant):
    """The order's plants over master's build `om`, the head's `oh` (its calls swapped) and the control `oc`."""
    rec = copy.deepcopy(om)
    boxed = ["invokestatic", "java/lang/Integer", "valueOf", "(I)Ljava/lang/Integer;", False]
    f = subject((m for k, m in classes_of(rec, "order").get("Main$", {}).get("methods", {}).items() if k.startswith("f(")),
                "the cell order's build holds no method Main$.f")
    g = f
    f["refs"] = [["invokestatic", "scala/runtime/BoxesRunTime", "boxToInteger", "(I)Ljava/lang/Integer;", False]
                 if r == boxed else r for r in f["refs"]]
    recs = {"order": rec}

    def two(head):
        _, ms, md = R.judge(recs, {"order": om}, {}, lambda c: False)
        _, hs, hd = R.judge(recs, {"order": head}, {}, lambda c: False)
        moves, faults = M.moved(ms, md, hs, hd, {"order": om}, {"order": head}, recs)
        return moves, faults + M.judge_moves(moves, [], md, hd), md
    moves, reds, md = two(oh)
    cmoves, creds, _ = two(oc)
    print(f"class-oracle self-test: two calls swapped beside boxing: moved {[(m[0], m[1][3]) for m in moves]}")
    plant("order", "two calls swapped in a method that differs from scalac's by its boxing",
          bool(reds) and [m[1][3] for m in moves] == ["references in order between the binaries"],
          not cmoves and not creds and any(r[2] == "references: boxing" for _, r in md.get("order", [])))
    calls = [["invokevirtual", "Main$", n, "()V", False] for n in ("a", "b")]
    g["refs"] = [["invokevirtual", "Main$", "x" + r[2], "()V", False] if r in calls else r for r in g["refs"]]
    moves, reds, md = two(oh)
    cmoves, creds, _ = two(oc)
    plant("order", "two calls swapped where both are in the delta of a family against scalac's",
          bool(reds) and "references in order between the binaries" in [m[1][3] for m in moves],
          not cmoves and not creds and any(r[2].startswith("references: ") and "\"a\"" in compare.canonical(r[4])
                                           for _, r in md.get("order", [])))


def end_plants(work, teq, small, plant, ctl_ok):
    """The plants of a build's end, its capture and its outputs (the module's doc)."""
    # Two refusals with no record between the binaries: their refusals' texts compared.
    said = 'for a do [ "$prev" = --diagnostics ] && : > "$a"; prev=$a; done\necho "{}" >&2; exit 3'
    refusing = {text: sides.side(work / f"two-unrecorded-{n}", small[0], small[1], None,
                                 wrapper(work, f"unrecorded_{n}", said.format(text)))
                for n, text in enumerate(("jvm backend: a planted construct", "jvm backend: another construct"))}
    first, second = refusing.values()
    srec = {"p": {"build": {"exit": 0, "timed_out": False, "abnormal": None, "diagnostics": [], "stderr": ""}, "classes": {}}}

    def between(m, h):
        _, ms, md_ = R.judge(srec, {"p": m}, {}, lambda c: False, lists=False)
        _, hs, hd_ = R.judge(srec, {"p": h}, {}, lambda c: False, lists=False)
        moves_, faults_ = M.moved(ms, md_, hs, hd_, {"p": m}, {"p": h}, srec)
        return moves_, faults_ + M.judge_moves(moves_, [], md_, hd_)
    held_ = compare.state(srec["p"], first) == compare.UNRECORDED == compare.state(srec["p"], second)
    plant("two binaries", "two refusals with no record whose texts differ between the binaries",
          bool(between(first, second)[1]), held_ and not any(between(first, json.loads(json.dumps(first)))))
    blank = sides.side(work / "unrecorded-blank", small[0], small[1], None, wrapper(
        work, "unrecorded_blank", 'for a do [ "$prev" = --diagnostics ] && : > "$a"; prev=$a; done\n'
                                  'printf "\\njvm backend: a planted construct\\n" >&2; exit 3'))
    plant("verdict", "a refusal with no record whose stderr's first line is blank, text after it",
          "no refusal on stderr's first line" in (blank["build"]["abnormal"] or ""), held_)

    # verdict: a compiler that cannot start.
    ob = sides.side(work / "verdict", small[0], small[1], None, wrapper(
        work, "cannot_start", 'for a do [ "$prev" = --diagnostics ] && : > "$a"; prev=$a; done\nexec /nonexistent-compiler "$@"'))
    plant("verdict", "a compiler that cannot start (exit 127) over a diagnostics file with no error",
          ob["build"]["abnormal"] == "exit 127", ctl_ok)
    unrecorded = sides.side(work / "verdict-unrecorded", small[0], small[1], None, wrapper(
        work, "unrecorded_control", 'for a do [ "$prev" = --diagnostics ] && : > "$a"; prev=$a; done\n'
                                    'echo "jvm backend: a planted construct" >&2; exit 3'))
    holds = compare.state(unrecorded, unrecorded) == compare.UNRECORDED
    teq_then = f"""'{teq}' "$@" > /dev/null 2>&1"""
    for n, (label, body, effect) in enumerate((
            ("exit 1 writing nothing", "exit 1", "no diagnostics file written"),
            ("exit 3 writing nothing", "exit 3", "no diagnostics file written"),
            ("exit 1 with an empty stderr over a diagnostics file with no error",
             'for a do [ "$prev" = --diagnostics ] && : > "$a"; prev=$a; done\nexit 1', "no refusal on stderr's first line"),
            ("exit 3 after a products manifest was written",
             teq_then + '\necho "jvm backend: a planted construct" >&2; exit 3', "a products manifest written"))):
        ob = sides.side(work / "verdict-refusal", small[0], small[1], None, wrapper(work, f"refusal_{n}", body))
        said = ob["build"]["abnormal"] or ""
        print(f"class-oracle self-test: a refusal with no record but {label}: {said[:200] or 'NOTHING ABNORMAL'}")
        plant("verdict", f"a refusal with no record but {label}", effect in said, holds)

    # capture: a capture whose binding does not hold is stale, its classes unread.
    cases = work / "capture-cases"
    cases.mkdir(parents=True, exist_ok=True)
    (cases / "Main.scala").write_text(CAPTURED[1])
    cell = [("wf_Main", {"Main.scala": CAPTURED[1]}, None, "whole")]
    now = lifted_capture.binding(CAPTURED[1].encode())
    for label, bound in (("its source bytes", lifted_capture.binding(CAPTURED[0].encode())),
                         ("scalac's identity", {**now, "compiler": {**now["compiler"], "scalac": "3.8.3"}}),
                         ("its options", {**now, "options": [*now["options"], "-explain"]}),
                         ("no binding", None)):
        cap = work / "capture" / label.replace(" ", "_").replace("'", "")
        sc_ = sc_rejected(cap / "Main")
        status = {"exit": 1, "timed_out": False, "stderr": sc_}
        if bound is not None:
            status["binding"] = bound
        (cap / "Main" / "status.json").write_text(json.dumps(status))
        got, stale, _ = R.capture_records(cap, cell, work / "capture-read", 1, cases)
        control = dict(status, binding=now)
        (cap / "Main" / "status.json").write_text(json.dumps(control))
        cgot, cstale, _ = R.capture_records(cap, cell, work / "capture-read", 1, cases)
        plant("capture", f"a capture made under another binding: {label}",
              not got and any("binding does not hold" in s for s in stale), "wf_Main" in cgot and not cstale)

    # fresh: a build that does not run, in the directory of an earlier build of the same cell.
    first = sides.side(work / "fresh", small[0], small[1], None, teq)
    noop = wrapper(work, "noop", "exit 0")
    ob = sides.side(work / "fresh", small[0], small[1], None, noop)
    again = sides.side(work / "fresh", small[0], small[1], None, teq)
    plant("fresh", "a build that does not run, over an earlier build's directory",
          "exit 0 with no" in (ob["build"]["abnormal"] or ""),
          not first["build"]["abnormal"] and not again["build"]["abnormal"] and bool(again.get("classes")))


TWO = """class A(val x: Int) { def f = x + 1 }
class B(val y: Int) { def g = y * 2 }
object Main:
  def main(args: Array[String]): Unit = println(new A(1).f + new B(2).g)
"""


def unlinked_plants(work, teq, edited, plant, section):
    """A program whose classes do not link, held by its listed line in the whole form (bound to every such class and
    the verifier's first line): green as listed; red by name where it links now, where one class more does not link,
    where the verifier's reason changes; a capture of scalac's whose class does not link is pinned, red where the
    pinned line names another reason or none is written."""
    cid, files = "wf_unlinked", {"Two.scala": TWO}
    held = lambda c: not c.startswith("wf_")  # noqa: E731
    valid = sides.side(work / "unlinked-valid", cid, files, None, teq)
    one = sides.side(work / "unlinked-one", cid, files, None, edited("zero_max_stack", "--zero-max-stack"))
    every = sides.side(work / "unlinked-every", cid, files, None, edited("zero_max_stack_every", "--zero-max-stack-every"))
    locals_ = sides.side(work / "unlinked-locals", cid, files, None, edited("zero_max_locals", "--zero-max-locals"))
    recs = {cid: valid}
    known = {(cid, compare.UNLINKED): (R.sha(valid)[:16], R.sha(one)[:16])}

    def reds(obs, k=known):
        return R.judge(recs, {cid: obs}, k, held)[0]
    control = not reds(one) and bool(one.get("unlinked")) and bool(valid.get("classes"))
    print(f"class-oracle self-test: a listed program that does not link: one {one.get('unlinked')}, every "
          f"{len(every.get('unlinked') or [])} classes, max_locals {(locals_.get('unlinked') or [[0, 0, '']])[0][2]}")
    with section("a listed program that links now, with one class more that does not link, or whose verifier's "
                 "reason changed"):
        abnormal = one.get("build", {}).get("abnormal")
        one_unlinked = subject([one["unlinked"]] if one.get("unlinked") else [],
                               f"the program {cid} built nothing through the wrapper that zeroes a constructor's "
                               f"max_stack ({abnormal})" if abnormal else
                               f"the program {cid} links through the wrapper that zeroes a constructor's max_stack")
        plant("verified", "a listed program that links now", any("listed under `does not link`, which the run does not observe" in r
                                                              for r in reds(valid)), control)
        plant("verified", "a listed program with one class more that does not link",
              len(every.get("unlinked") or []) > len(one_unlinked) and any("`does not link` line is stale" in r for r in reds(every)),
              control)
        plant("verified", "a listed program whose verifier's reason changed",
              [f[2] for f in locals_.get("unlinked") or []] != [f[2] for f in one_unlinked]
              and any("`does not link` line is stale" in r for r in reds(locals_)), control)
    plant("green", "a listed program that does not link, observed again alike", not reds(json.loads(json.dumps(one))), True)

    # The pin of a scalac capture whose class does not link.
    cap = work / "unlinked-capture"
    (sides.sc.emptied(cap / "Main") / "classes").mkdir()
    for p in (work / "unlinked-one" / cid / "tq").rglob("*.class"):
        to = cap / "Main" / "classes" / p.relative_to(work / "unlinked-one" / cid / "tq")
        to.parent.mkdir(parents=True, exist_ok=True)
        to.write_bytes(p.read_bytes())
    cases = work / "capture-cases"
    cases.mkdir(parents=True, exist_ok=True)
    (cases / "Main.scala").write_text(CAPTURED[1])
    (cap / "Main" / "status.json").write_text(json.dumps({"exit": 0, "timed_out": False, "stderr": "",
                                                           "binding": lifted_capture.binding(CAPTURED[1].encode())}))
    got, stale, unlinked = R.capture_records(cap, [("wf_Main", {"Main.scala": CAPTURED[1]}, None, "whole")],
                                             work / "capture-read", 1, cases)
    faults = unlinked.get("wf_Main") or []
    pins = {"wf_Main": sides.pin_line(faults)}
    other = [[f[0], f[1], f[2] + " (another)"] for f in faults]
    ok = not got and not stale and bool(faults) and not sides.pin_faults(unlinked, pins)
    plant("verified", "a pinned capture of scalac's whose verifier's reason changed",
          any("pinned" in r and "stale" in r for r in sides.pin_faults(unlinked, {"wf_Main": sides.pin_line(other)})), ok)
    plant("verified", "a capture of scalac's whose class does not link, pinned by no line",
          any("no line pins it" in r for r in sides.pin_faults(unlinked, {})), ok)


def sc_rejected(d):
    """A scalac report of one located error, in a capture's program directory made empty."""
    (sides.sc.emptied(d) / "classes").mkdir()
    return ("-- [E007] Type Mismatch Error: Main.scala:1:30 ------------------------------------------------\n"
            "1 |object Main { def f: Int = \"x\" }\n  |                             ^^^\n  |  Found: String\n"
            "1 error found\n")


if __name__ == "__main__":
    for flag, edit in (("--flip-final", flip_final), ("--zero-max-stack", zero_max_stack), ("--swap-calls", swap_calls),
                       ("--zero-max-stack-every", lambda a: zero_max_stack(a, every=True)),
                       ("--zero-max-locals", lambda a: zero_max_stack(a, field=2))):
        if flag in sys.argv:
            edit(sys.argv[sys.argv.index(flag) + 1:])
            break
