"""The constraint suite's runner: every case through teq, each cell held to scalac 3.8.4's recorded observation.

Usage (from the repository root, through tests/constraint.sh):
  run.py <teq> [--update [--reason CASE/CELL=TEXT ...]] [--self-test] [--only CASE ...] [--jobs N]
--update takes each new entry's reason from --reason, else from reasons.tsv (the first row whose `cells` pattern, an
fnmatch over CASE/CELL, matches and whose `difference`, where given, is the cell's computed difference), else refuses
it.
A cell is one observation of a case (README.md): `exit`, `diagnostics`, `type:<owner>.<member>`, `client:<client>:teq`,
`client:<client>:scalac`, `run:<target>`. A cell that differs from scalac's must be in pending.tsv with teq's
observation's digest; the run is red on any other difference, on a pending cell that now agrees or whose observation
moved, and on a pending entry no cell produced. --update rewrites pending.tsv from the run and refuses a new entry
without a reason. --self-test runs the plants after the cases (README.md, rules 4-6).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import json
import os
from pathlib import Path
import re
import sys
import tempfile

import suite

PENDING = suite.HERE / "pending.tsv"
# Every cell of every case, written by --update: a run is held to it, so a cell whose record or product is gone is
# red by name, never a smaller pass.
INVENTORY = suite.HERE / "inventory.tsv"
GREEN = "f01_upper_expected"


class Cell:
    def __init__(self, case, cell, kind, ok, scalac, teq, detail=""):
        self.case, self.cell, self.kind, self.ok = case, cell, kind, ok
        self.scalac, self.teq, self.detail = scalac, teq, detail

    @property
    def key(self):
        return f"{self.case}/{self.cell}"


SCALAC_SUMMARY = re.compile(r"^\d+ (?:warning|error)s? found$")


def scalac_diags(rec):
    """scalac's diagnostics whole, but its closing count (`1 error found`, reported without a place), which teq prints
    as its own summary line and the comparison leaves out on both sides."""
    return [[d[0], d[1], d[2], d[3], [l.strip() for l in d[5].rstrip("\n").split("\n")]] for d in rec["diagnostics"]
            if not (d[1] == "" and SCALAC_SUMMARY.match(d[5].strip()))]


def kind_of(rec):
    """The case's kind computed from scalac's record: refused, warned or accepted."""
    if rec["exit"] == 3:
        return "crashed"
    if rec["exit"]:
        return "refused"
    return "warned" if any(d[0] == "warning" for d in scalac_diags(rec)) else "accepted"


def drop(cmd, option):
    """The command without the option (and its value), for the option-dropping plants."""
    if not option:
        return cmd
    out, i = [], 0
    takes = {"--target": 1, "--products": 1, "--classpath": 1, "--source": 1}
    while i < len(cmd):
        if cmd[i] == option:
            i += 1 + takes.get(option, 0)
            continue
        out.append(cmd[i])
        i += 1
    return out


def types_of(teq, product_dir, members):
    """The normalised result type of each member, read from the TASTy files of a product directory."""
    sigs = {}
    for t in suite.tasty_files(product_dir):
        for k, v in suite.signatures(teq, t).items():
            sigs.setdefault(k, []).extend(v)
    generated = suite.generated_names(teq, product_dir)
    out = {}
    seen = {}
    for owner, kind, name, _ in members:
        k = (owner, kind, name)
        n = seen.get(k, 0)
        seen[k] = n + 1
        got = sigs.get(k, [])
        cell = f"{owner}.{name}" + (f"#{n}" if n else "")
        out[cell] = suite.normalise_type(got[n][0], generated) if n < len(got) else \
            f"{suite.UNREAD} no signature of {owner}.{name} in {product_dir.name}"
    return out


def agrees(want, got):
    """The judge's equality: equal, and neither side holds what could not be read."""
    return want == got and not suite.unread(want) and not suite.unread(got)


def observe(args, c, work, lib):
    cells = []
    exp = suite.EXPECTED / c.name
    rec = json.loads((exp / "scalac.json").read_text())
    kind = kind_of(rec)
    jd = suite.javac(c, work / "javac")
    teq_dir = work / "teq"
    cmd = [args.teq, "compiler", "build", *c.sources, "--target", "jvm", "--products", teq_dir,
           *(["--classpath", jd] if jd else []), *c.teq_flags]
    code, out, err = suite.process(drop([str(x) for x in cmd], args.drop), seconds=120)
    diags = {"diagnostics": suite.teq_diags(err + "\n" + out), "other": suite.teq_other(err + "\n" + out)}
    cells.append(Cell(c.name, "exit", kind, code == rec["exit"], rec["exit"], code))
    sd = {"diagnostics": scalac_diags(rec), "other": []}
    cells.append(Cell(c.name, "diagnostics", kind, diags == sd, sd, diags))
    produced = code == 0 and teq_dir.is_dir()
    if rec["exit"] == 0:
        members = []
        for t in suite.tasty_files(exp / "product"):
            members += suite.inferred_members(args.teq, t)
        want = types_of(args.teq, exp / "product", members)
        got = types_of(args.teq, teq_dir, members) if produced else {k: "<no product>" for k in want}
        for k in want:
            cells.append(Cell(c.name, f"type:{k}", "type", agrees(want[k], got[k]), want[k], got[k]))
        for cd in sorted((exp / "clients").glob("*")) if (exp / "clients").is_dir() else []:
            crec = json.loads((cd / "scalac.json").read_text())
            cmembers = []
            for t in suite.tasty_files(cd / "product"):
                cmembers += suite.inferred_members(args.teq, t)
            cwant = {"exit": crec["exit"], "crash": suite.unpath(crec.get("crash")), "diagnostics": scalac_diags(crec),
                     "other": [],
                     "types": types_of(args.teq, cd / "product", cmembers)}
            # teq reads scalac's product
            tc = work / "clients" / cd.name / "teq"
            ccmd = [args.teq, "compiler", "build", cd / f"{cd.name}.scala", "--target", "jvm", "--products", tc,
                    "--classpath", ":".join([str(exp / "product")] + ([str(jd)] if jd else [])), *c.teq_flags]
            if args.plant == "client":
                ccmd[ccmd.index("--classpath") + 1] = str(work / "nothing")
            ccode, cout, cerr = suite.process([str(x) for x in ccmd], seconds=120)
            cgot = {"exit": ccode, "crash": None, "diagnostics": suite.teq_diags(cerr + "\n" + cout),
                    "other": suite.teq_other(cerr + "\n" + cout),
                    "types": types_of(args.teq, tc, cmembers) if ccode == 0 else {}}
            cells.append(Cell(c.name, f"client:{cd.name}:teq", "client", agrees(cwant, cgot), cwant, cgot))
            # scalac reads teq's product: queued for the one scalac run after the cases
            if produced:
                args.client_jobs.append((c, cd, cwant, cmembers, teq_dir, jd))
            else:
                cells.append(Cell(c.name, f"client:{cd.name}:scalac", "client", False, cwant, "<no teq product>"))
    if rec.get("output") is not None:
        targets = c.targets or ["interp"]
        for t in targets:
            if t == "interp":
                r = suite.process([args.teq, "interp", *c.sources, *c.teq_flags], seconds=120)
            elif t == "jvm":
                jar = work / "app.jar"
                b = suite.process([args.teq, "compiler", "build", *c.sources, "--target", "jvm", "-o", jar, *c.teq_flags])
                r = b if b[0] else suite.process(["java", *suite.JVM_FLAGS, "-Xss512m", "-cp", f"{jar}:{lib}",
                                                  rec["main"]], seconds=120)
            elif t == "js":
                js = work / "main.js"
                b = suite.process([args.teq, "compiler", "build", *c.sources, "-o", js, *c.teq_flags])
                r = b if b[0] else suite.process(["node", js], seconds=120)
            else:
                raise ValueError(f"{c.name}: unknown target {t}")
            got = {"exit": r[0], "output": r[1]}
            if args.plant == "run":
                got["output"] += "planted\n"
            want = {"exit": 0, "output": rec["output"]}
            cells.append(Cell(c.name, f"run:{t}", "run", got == want, want, got))
    return cells


def scalac_clients(args, work, lib):
    """scalac compiles each queued client against teq's product, in one scalac run."""
    cells = []
    if not args.client_jobs:
        return cells
    jobs = []
    for i, (c, cd, cwant, cmembers, teq_dir, jd) in enumerate(args.client_jobs):
        cp = ":".join([str(teq_dir), lib] + ([str(jd)] if jd else []))
        jobs.append([f"{c.name}/{cd.name}", str(work / "scalac-clients" / str(i)), "compile", cp, " ".join(c.options),
                     str(cd / f"{cd.name}.scala")])
    (work / "client-jobs.tsv").write_text("".join("\t".join(j) + "\n" for j in jobs))
    suite.recorder(work / "client-jobs.tsv", work)
    for i, (c, cd, cwant, cmembers, teq_dir, jd) in enumerate(args.client_jobs):
        d = work / "scalac-clients" / str(i)
        rec = json.loads((d / "scalac.json").read_text())
        got = {"exit": rec["exit"], "crash": suite.unpath(rec.get("crash")), "diagnostics": scalac_diags(rec), "other": [],
               "types": types_of(args.teq, d / "classes", cmembers) if rec["exit"] == 0 else {}}
        cells.append(Cell(c.name, f"client:{cd.name}:scalac", "client", agrees(cwant, got), cwant, got))
    return cells


def read_pending():
    if not PENDING.exists():
        return {}
    with open(PENDING) as fh:
        return {f"{r['case']}/{r['cell']}": r for r in csv.DictReader((l for l in fh if not l.startswith("#")),
                                                                         delimiter="\t")}


def read_inventory():
    inv = {}
    if INVENTORY.exists():
        with open(INVENTORY) as fh:
            for r in csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t"):
                inv.setdefault(r["case"], set()).add(r["cell"])
    return inv


def inventory_breaks(cells, inventory, selected):
    """Each selected case's cells against inventory.tsv: a missing cell or an unlisted one, by name."""
    seen = {}
    for x in cells:
        seen.setdefault(x.case, set()).add(x.cell)
    out = []
    for case in sorted(selected):
        if case not in inventory:
            out.append(f"UNLISTED CASE {case}: no row in inventory.tsv (--update)")
            continue
        for cell in sorted(inventory[case] - seen.get(case, set())):
            out.append(f"MISSING {case}/{cell}: in inventory.tsv, not observed (its record or product gone?)")
        for cell in sorted(seen.get(case, set()) - inventory[case]):
            out.append(f"UNLISTED {case}/{cell}: observed, not in inventory.tsv (--update)")
    return out


def write_inventory(cells, inventory, selected, retire):
    """inventory.tsv with the selected cases' rows replaced by this run's cells: a cell that would leave the inventory
    is refused unless --retire names it; the other cases' rows are kept."""
    seen = {}
    for x in cells:
        seen.setdefault(x.case, set()).add(x.cell)
    gone = [f"{c}/{cell}" for c in sorted(selected) for cell in sorted(inventory.get(c, set()) - seen.get(c, set()))
            if f"{c}/{cell}" not in retire]
    if gone:
        print("INVALID: --update refuses to drop inventory cells it did not observe (--retire CASE/CELL names one): "
              + ", ".join(gone), file=sys.stderr)
        return 2
    new = {c: v for c, v in inventory.items() if c not in selected}
    for c in selected:
        new[c] = seen.get(c, set())
    with open(INVENTORY, "w") as fh:
        fh.write("# Every cell of every case (README.md), written by `tests/constraint.sh --update`; a run is held to it.\n")
        fh.write("case\tcell\n")
        for c in sorted(new):
            for cell in sorted(new[c]):
                fh.write(f"{c}\t{cell}\n")
    return 0


def short(obj, n=160):
    s = json.dumps(obj, ensure_ascii=False)
    return s if len(s) <= n else s[:n - 3] + "..."


def judge(cells, pending, inventory=None, selected=(), verbose=True):
    bad = list(inventory_breaks(cells, inventory, selected)) if inventory is not None else []
    produced = set()
    agree = red = 0
    for x in cells:
        produced.add(x.key)
        p = pending.get(x.key)
        dig = suite.digest(x.teq)
        if x.ok and p:
            bad.append(f"NOW AGREES {x.key}: drop its pending entry (--update)")
        elif x.ok:
            agree += 1
        elif p and p["teq_digest"] == dig and p["scalac_digest"] == suite.digest(x.scalac):
            red += 1
        elif p:
            bad.append(f"MOVED {x.key}: teq {short(x.teq)} (digest {dig}, pending {p['teq_digest']})")
        else:
            bad.append(f"FAIL {x.key}: scalac {short(x.scalac)} teq {short(x.teq)}")
    for k in pending:
        if k not in produced:
            bad.append(f"STALE {k}: no cell of this run (--update)")
    if verbose:
        for b in bad:
            print(b)
    return agree, red, bad


STD_ALIASES = [("scala.Predef.String", "java.lang.String"), ("scala.package.List", "scala.collection.immutable.List"),
               ("scala.package.Seq", "scala.collection.immutable.Seq"), ("scala.package.Nil", "scala.collection.immutable.Nil"),
               ("scala.package.Vector", "scala.collection.immutable.Vector"), ("scala.Predef.Map", "scala.collection.immutable.Map"),
               ("scala.Predef.Set", "scala.collection.immutable.Set"), ("scala.package.Iterable", "scala.collection.Iterable")]


def difference(x):
    """The difference class of a red cell, computed: for a type, `alias identity only` where the two texts agree once
    the standard library's aliases are read as what they stand for, else `type`; otherwise what differs."""
    if x.kind == "type" or x.cell.startswith("type:"):
        a, b = x.scalac, x.teq
        for al, full in STD_ALIASES:
            a, b = a.replace(al, full), b.replace(al, full)
        return "alias identity only" if a == b else "type"
    if x.cell.startswith("client:") and isinstance(x.scalac, dict) and isinstance(x.teq, dict):
        a, b = json.dumps(x.scalac, sort_keys=True), json.dumps(x.teq, sort_keys=True)
        for al, full in STD_ALIASES:
            a, b = a.replace(al, full), b.replace(al, full)
        return "client: alias identity only" if a == b else "client"
    if x.cell == "exit":
        return f"exit {x.scalac}/{x.teq}"
    if x.cell == "diagnostics":
        sp = [(d[0], d[2], d[3]) for d in x.scalac["diagnostics"]]
        tp = [(d[0], d[2], d[3]) for d in x.teq["diagnostics"]]
        if x.teq["other"]:
            return "a message without a place"
        return "diagnostic text" if sp == tp else "diagnostic places"
    return x.cell.split(":")[0]


def write_pending(cells, pending, reasons, explicit=frozenset(), kept=(), dry=False):
    """pending.tsv from this run's red cells. A listed cell whose observation changed (its teq or scalac digest moved)
    is refused unless --reason names it (`explicit`): an old reason never passes onto a new observation. `kept` are the
    rows of the cases this run did not select, written back unchanged."""
    rows = []
    missing = []
    moved = []
    for x in cells:
        if x.ok:
            continue
        p = pending.get(x.key)
        changed = bool(p) and (p["teq_digest"] != suite.digest(x.teq) or p["scalac_digest"] != suite.digest(x.scalac))
        if x.key in explicit:
            reason = reasons[x.key]
        elif changed:
            moved.append(x.key)
            continue
        else:
            reason = reasons.get(x.key) or (p or {}).get("reason", "")
        if not reason:
            missing.append(x.key)
        rows.append([x.case, x.cell, x.kind, difference(x), suite.digest(x.scalac), suite.digest(x.teq),
                     short(x.scalac, 300), reason])
    if moved:
        print("INVALID: --update refuses a listed cell whose observation changed unless --reason names it: "
              + ", ".join(moved), file=sys.stderr)
        return 2
    if missing:
        print("INVALID: --update refuses an entry without a reason: " + ", ".join(missing), file=sys.stderr)
        return 2
    if dry:
        return 0
    rows += [list(r) for r in kept]
    # one order for every run: the scalac clients' cells arrive in the threads' order
    rows.sort(key=lambda r: (r[0], r[1]))
    with open(PENDING, "w") as fh:
        fh.write("# The cells master gets wrong, each with scalac 3.8.4's observation and the reason (README.md). Written by\n"
                 "# `tests/constraint.sh --update`; teq_digest binds teq's whole normalised observation of the cell.\n")
        fh.write("case\tcell\tkind\tdifference\tscalac_digest\tteq_digest\tscalac\treason\n")
        for r in rows:
            fh.write("\t".join(r) + "\n")
    print(f"pending.tsv: {len(rows)} entries")
    return 0


def run_cases(args, corpus, lib):
    args.client_jobs = []
    with tempfile.TemporaryDirectory(dir=args.out) as scratch:
        work = Path(scratch)
        with ThreadPoolExecutor(args.jobs) as pool:
            parts = list(pool.map(lambda c: observe(args, c, work / c.name, lib), corpus))
        cells = [x for p in parts for x in p]
        cells += scalac_clients(args, work, lib)
    return cells


def self_test(args, corpus, lib):
    """Rules 4-6: the green plant passes; each red plant and each dropped option turns its leg red; the kinds counted."""
    green = [c for c in corpus if c.name == GREEN]
    source = [c for c in corpus if c.name == "x-source-given"]
    java = [c for c in corpus if c.name == "x-java-classfile"]
    counts = {}

    def red_at(label, subset, plant=None, drop_opt=None, want=None):
        a = argparse.Namespace(**vars(args))
        a.plant, a.drop = plant, drop_opt
        if plant in ("exit", "diagnostics", "type"):
            a.teq = str(suite.HERE / "plant-teq.sh")
            os.environ["PLANT_TEQ"], os.environ["PLANT"] = str(args.teq), plant
        cells = run_cases(a, subset, lib)
        os.environ.pop("PLANT", None)
        hit = [x for x in cells if not x.ok and (want is None or x.cell.startswith(want))]
        print(f"plant {label}: {'red at ' + ', '.join(x.cell for x in hit) if hit else 'NOT RED'}")
        counts[label] = len(hit) > 0
        return bool(hit)

    a = argparse.Namespace(**vars(args))
    a.plant = a.drop = None
    cells = run_cases(a, green, lib)
    ok = all(x.ok for x in cells) and {x.kind for x in cells} >= {"accepted", "type", "client", "run"}
    print(f"plant green ({GREEN}): {'all ' + str(len(cells)) + ' cells agree' if ok else 'NOT GREEN'}")
    counts["green"] = ok
    red_at("exit", green, plant="exit", want="exit")
    red_at("diagnostics", green, plant="diagnostics", want="diagnostics")
    red_at("type", green, plant="type", want="type:")
    red_at("client", green, plant="client", want="client:")
    red_at("run", green, plant="run", want="run:")
    red_at("drop --target", green, drop_opt="--target", want="client:")
    red_at("drop --products", green, drop_opt="--products", want="type:")
    red_at("drop --classpath", java, drop_opt="--classpath", want="exit")
    red_at("drop --source", source, drop_opt="--source")
    # The judge's own plants (the review of 2 Dec): a selection naming nothing, a record gone, a user's `A$1`, an
    # unread signature and a moved observation each fail, by name.
    for label, only in (("--only an unknown case", {"no_such_case"}), ("--only selecting nothing", set())):
        try:
            suite.cases(only)
            refused = False
        except ValueError:
            refused = True
        print(f"plant {label}: {'refused' if refused else 'NOT REFUSED'}")
        counts[label] = refused
    import shutil
    with tempfile.TemporaryDirectory(dir=args.out) as scratch:
        gone = Path(scratch) / "expected"
        shutil.copytree(suite.EXPECTED / GREEN, gone / GREEN)
        shutil.rmtree(gone / GREEN / "product")
        saved, suite.EXPECTED = suite.EXPECTED, gone
        try:
            a = argparse.Namespace(**vars(args))
            a.plant = a.drop = None
            plant_cells = run_cases(a, green, lib)
        finally:
            suite.EXPECTED = saved
        missing = [b for b in inventory_breaks(plant_cells, read_inventory(), {GREEN}) if b.startswith("MISSING")]
        print(f"plant a record gone ({GREEN}'s product): {str(len(missing)) + ' cells MISSING' if missing else 'NOT RED'}")
        counts["record gone"] = bool(missing)
    apart = suite.normalise_type("A$1") != suite.normalise_type("A$2") and \
        suite.normalise_type("x$proxy1", {"x$proxy1"}) == suite.normalise_type("x$proxy2", {"x$proxy2"})
    print(f"plant a user's A$1 against A$2: {'kept apart, a generated name folded' if apart else 'FOLDED'}")
    counts["user name kept"] = apart
    never = not agrees(f"{suite.UNREAD} a", f"{suite.UNREAD} a")
    print(f"plant an unread signature on both sides: {'red' if never else 'AGREES'}")
    counts["unread red"] = never
    pend = read_pending()
    key = next(iter(pend))
    p0 = pend[key]
    fake = Cell(p0["case"], p0["cell"], p0["kind"], False, "planted scalac", "planted teq")
    refused = write_pending([fake], {key: p0}, {}, dry=True) == 2
    print(f"plant a moved observation without --reason: {'refused' if refused else 'BLESSED'}")
    counts["moved refused"] = refused
    print("plants: " + ", ".join(f"{k} {1 if v else 0}" for k, v in counts.items()))
    return 0 if all(counts.values()) else 1


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("teq")
    p.add_argument("--update", action="store_true")
    p.add_argument("--reason", action="append", default=[], metavar="CASE/CELL=TEXT")
    p.add_argument("--retire", action="append", default=[], metavar="CASE/CELL")
    p.add_argument("--self-test", action="store_true")
    p.add_argument("--only", nargs="+")
    p.add_argument("--jobs", type=int, default=4)
    args = p.parse_args()
    args.teq = str(Path(args.teq).resolve())
    args.plant = args.drop = None
    args.out = suite.ROOT / "out" / "constraint"
    args.out.mkdir(parents=True, exist_ok=True)
    corpus = suite.cases(set(args.only) if args.only else None)
    lib = suite.scala_library()
    cells = run_cases(args, corpus, lib)
    (args.out / "cells.json").write_text(json.dumps([vars(x) for x in cells], ensure_ascii=False, indent=0))
    selected = {c.name for c in corpus}
    full = read_pending()
    pending = {k: v for k, v in full.items() if k.split("/")[0] in selected}
    kept = [[v["case"], v["cell"], v["kind"], v["difference"], v["scalac_digest"], v["teq_digest"], v["scalac"],
             v["reason"]] for k, v in full.items() if k.split("/")[0] not in selected]
    inventory = read_inventory()
    if args.update:
        reasons = dict(r.split("=", 1) for r in args.reason)
        explicit = set(reasons)
        rfile = suite.HERE / "reasons.tsv"
        if rfile.exists():
            import fnmatch
            with open(rfile) as fh:
                pats = [r for r in csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t")]
            for x in cells:
                if not x.ok and x.key not in reasons:
                    for r in pats:
                        if fnmatch.fnmatchcase(x.key, r["cells"]) and r["difference"] in ("", "*", difference(x)):
                            reasons[x.key] = r["reason"]
                            break
        status = write_pending(cells, pending, reasons, explicit, kept)
        return status or write_inventory(cells, inventory, selected, set(args.retire))
    agree, red, bad = judge(cells, pending, inventory, selected)
    kinds = {}
    for x in cells:
        kinds.setdefault(x.kind, [0, 0])[0 if x.ok else 1] += 1
    cases_red = len({x.case for x in cells if not x.ok})
    print(f"constraint: {len(corpus)} cases, {len(cells)} cells: {agree} agree, {red} pending red, {len(bad)} failures; "
          f"{cases_red} cases with a pending cell; by kind (agree/red): "
          + ", ".join(f"{k} {v[0]}/{v[1]}" for k, v in sorted(kinds.items())))
    status = 1 if bad else 0
    if args.self_test and status == 0:
        status = self_test(args, corpus, lib)
    return status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as e:
        print(f"INVALID: {e}", file=sys.stderr)
        sys.exit(2)
