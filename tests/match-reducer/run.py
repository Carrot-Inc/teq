"""The match reducer suite's runner: every case through teq, each cell held to scalac 3.8.4's recorded observation.

Usage (from the repository root, through tests/match-reducer.sh):
  run.py <teq> [--update [--reason CASE/CELL=TEXT ...] [--retire CASE/CELL ...]] [--self-test] [--only CASE ...]
         [--jobs N] [--mutation legacy|disjoint|trace]
A cell is one observation of a case (README.md): `exit`, `diagnostics`, `codes`, `type:<owner>.<member>`,
`client:<client>:teq`, `client:<client>:scalac`, `run:<target>`. A cell that differs from scalac's must be in
pending.tsv with teq's observation's digest; the run is red on any other difference, on a pending cell that now agrees
or whose observation moved, on a pending entry no cell produced, and on a cell inventory.tsv lists that no run observed
(or the reverse). --update rewrites pending.tsv and inventory.tsv from the run, a new entry's reason from --reason or
reasons.tsv, and refuses an entry without one. --self-test runs the plants after the cases (README.md, rules 4-6).
--mutation runs one of the three mutation checks (README.md) instead of the plain run.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import fnmatch
import json
import os
from pathlib import Path
import re
import subprocess
import shutil
import sys
import tempfile

import reducer
from reducer import cs, cr

PENDING = reducer.HERE / "pending.tsv"
INVENTORY = reducer.HERE / "inventory.tsv"
REASONS = reducer.HERE / "reasons.tsv"
MUTATIONS = reducer.HERE / "mutations.tsv"
GREEN = "g-plant"
PLANT_TEQ = reducer.HERE / "plant-teq.sh"
# The probe's report of its disjointness switch (tests/match-reducer/probe/counters.patch), a line of stderr that is no
# diagnostic: taken out of the observation and summed.
SWITCH_LINE = re.compile(r"^teq match-reducer: provably_disjoint forced false (\d+) times?$", re.M)


class Cell:
    def __init__(self, case, cell, kind, ok, scalac, teq):
        self.case, self.cell, self.kind, self.ok = case, cell, kind, ok
        self.scalac, self.teq = scalac, teq

    @property
    def key(self):
        return f"{self.case}/{self.cell}"


def process(args, command, seconds=120):
    """A teq or JVM or node run; under the disjointness mutation teq runs with the probe's switch set, its report taken
    out of stderr and counted."""
    env = None
    if args.mutation == "disjoint" and args.switch:
        env = dict(os.environ, TEQ_MATCH_DISJOINT_FALSE="1")
    code, out, err = cs.process(command, seconds=seconds, env=env)
    if env is not None:
        for m in SWITCH_LINE.finditer(err):
            args.switch_count[0] += int(m.group(1))
        err = SWITCH_LINE.sub("", err)
    return code, out, err


SUMMARY_LINE = re.compile(r"^\d+ (?:warning|error)s? found$")
# A message is compared up to scalac's RecursionOverflow heading (reducer.RECURRING): the window after it is no oracle
# (record.py: scalac's own two runs differ there), so the cell binds the failure's kind and its place, on both sides.
def window_cut(lines):
    """A message's lines up to scalac's RecursionOverflow heading of the recurring operations (all of them where it
    has none)."""
    return lines[:lines.index(reducer.RECURRING)] if reducer.RECURRING in lines else lines


def scalac_diags(rec):
    """scalac's diagnostics whole (a path in a message read as its last name, as teq's are: a live scalac run's message
    names the run's own paths), but its closing count, reported without a place (`1 error found`, or two lines,
    `4 warnings found` and `1 error found`, where it found both), which teq prints as its own summary line and the
    comparison leaves out on both sides."""
    return [[d[0], d[1], d[2], d[3], window_cut([l.strip() for l in cs.unpath(d[5]).rstrip("\n").split("\n")])]
            for d in rec["diagnostics"] if not summary(d)]


def summary(d):
    return d[1] == "" and all(SUMMARY_LINE.match(l.strip()) for l in d[5].strip().split("\n"))


def drop(cmd, option):
    """The command without the option (and its value), for the option-dropping plants."""
    if not option:
        return cmd
    takes = {"--target": 1, "--products": 1, "--classpath": 1, "--source": 1, "--werror": 0}
    out, i = [], 0
    while i < len(cmd):
        if cmd[i] == option:
            i += 1 + takes[option]
            continue
        out.append(cmd[i])
        i += 1
    return out




def teq_observation(args, c, err, out):
    return {"diagnostics": [d[:4] + [window_cut(d[4])] for d in cs.teq_diags(err + "\n" + out)],
            "other": cs.teq_other(err + "\n" + out)}


def observe(args, c, work, lib):
    cells = []
    exp = reducer.EXPECTED / c.name
    rec = json.loads((exp / "scalac.json").read_text())
    if rec.get("unobserved"):
        # no verdict of scalac's to hold teq to: teq's exit and diagnostics observed and bound, each cell red by name,
        # never a pass
        why = f"<unobserved: {rec['unobserved']}>"
        cmd = [args.teq, "compiler", "build", *c.sources, "--target", "jvm", "--products", work / "teq", *c.teq_flags]
        code, out, err = process(args, [str(x) for x in cmd], seconds=180)
        return [Cell(c.name, "exit", "unobserved", False, why, code),
                Cell(c.name, "diagnostics", "unobserved", False, why, teq_observation(args, c, err, out))]
    kind = cr.kind_of(rec)
    jd = reducer.javac(c, work / "javac")
    teq_dir = work / "teq"
    cmd = [args.teq, "compiler", "build", *c.sources, "--target", "jvm", "--products", teq_dir,
           *(["--classpath", jd] if jd else []), *c.teq_flags]
    code, out, err = process(args, drop([str(x) for x in cmd], args.drop), seconds=180)
    diags = teq_observation(args, c, err, out)
    cells.append(Cell(c.name, "exit", kind, code == rec["exit"], rec["exit"], code))
    sd = {"diagnostics": scalac_diags(rec), "other": []}
    cells.append(Cell(c.name, "diagnostics", kind, diags == sd, sd, diags))
    # the message codes in order, a cell of their own: scalac's, and teq's (it prints none)
    scodes = [d[4] for d in rec["diagnostics"] if not summary(d)]
    tcodes = ["" for _ in diags["diagnostics"]]
    cells.append(Cell(c.name, "codes", "codes", scodes == tcodes, scodes, tcodes))
    produced = code == 0 and teq_dir.is_dir()
    if rec["exit"] == 0:
        members = []
        for t in cs.tasty_files(exp / "product"):
            members += cs.inferred_members(args.teq, t)
        want = cr.types_of(args.teq, exp / "product", members)
        got = cr.types_of(args.teq, teq_dir, members) if produced else {k: "<no product>" for k in want}
        for k in want:
            cells.append(Cell(c.name, f"type:{k}", "type", cr.agrees(want[k], got[k]), want[k], got[k]))
        for cd in sorted((exp / "clients").glob("*")) if (exp / "clients").is_dir() else []:
            cl = next(x for x in c.clients if x.name == cd.name)
            crec = json.loads((cd / "scalac.json").read_text())
            cmembers = []
            for t in cs.tasty_files(cd / "product"):
                cmembers += cs.inferred_members(args.teq, t)
            cwant = {"exit": crec["exit"], "crash": cs.unpath(crec.get("crash")), "diagnostics": scalac_diags(crec),
                     "other": [], "types": cr.types_of(args.teq, cd / "product", cmembers)}
            # a held client (held.tsv): this compiler's client is held to scalac's front end reading this compiler's
            # product (held.json) against both libraries; scalac's own record stays, read by no cell
            held = (c.name, cd.name) in reducer.held()
            if held:
                hpath = cd / "held.json"
                hrec = json.loads(hpath.read_text()) if hpath.exists() else None
                cwant = ({"exit": hrec["exit"], "crash": cs.unpath(hrec.get("crash")), "diagnostics": scalac_diags(hrec),
                          "other": [], "types": {}} if hrec else "<no held record: record.py writes held.json>")
            # teq reads scalac's product
            tc = work / "clients" / cd.name / "teq"
            ccmd = [args.teq, "compiler", "build", cl.path, "--target", "jvm", "--products", tc,
                    "--classpath", ":".join([str(exp / "product")] + ([str(jd)] if jd else [])), *cl.teq_flags]
            if args.plant == "client":
                ccmd[ccmd.index("--classpath") + 1] = str(work / "nothing")
            ccode, cout, cerr = process(args, [str(x) for x in ccmd], seconds=180)
            cgot = {"exit": ccode, "crash": None, "diagnostics": cs.teq_diags(cerr + "\n" + cout),
                    "other": cs.teq_other(cerr + "\n" + cout),
                    "types": cr.types_of(args.teq, tc, cmembers) if ccode == 0 else {}}
            cells.append(Cell(c.name, f"client:{cd.name}:teq", "client", cr.agrees(cwant, cgot), cwant, cgot))
            if held:
                # this compiler's client against this compiler's library, held alike
                oc = work / "clients" / cd.name / "teq-own"
                if produced:
                    ocode, oout, oerr = process(args, [str(x) for x in [args.teq, "compiler", "build", cl.path, "--target",
                                                "jvm", "--products", oc, "--classpath", ":".join([str(teq_dir)]
                                                + ([str(jd)] if jd else [])), *cl.teq_flags]], seconds=180)
                    ogot = {"exit": ocode, "crash": None, "diagnostics": cs.teq_diags(oerr + "\n" + oout),
                            "other": cs.teq_other(oerr + "\n" + oout),
                            "types": cr.types_of(args.teq, oc, cmembers) if ocode == 0 else {}}
                else:
                    ogot = "<no teq product>"
                cells.append(Cell(c.name, f"client:{cd.name}:teq-own", "client", cr.agrees(cwant, ogot), cwant, ogot))
            # scalac reads teq's product: queued for the one scalac run after the cases
            if produced:
                args.client_jobs.append((c, cl, cwant, cmembers, teq_dir, jd))
            else:
                cells.append(Cell(c.name, f"client:{cd.name}:scalac", "client", False, cwant, "<no teq product>"))
    if rec.get("output") is not None:
        for t in c.targets or ["interp"]:
            if t == "interp":
                r = process(args, [args.teq, "interp", *c.sources, *c.teq_flags])
            elif t == "jvm":
                jar = work / "app.jar"
                b = process(args, [args.teq, "compiler", "build", *c.sources, "--target", "jvm", "-o", jar, *c.teq_flags])
                r = b if b[0] else process(args, ["java", *cs.JVM_FLAGS, "-Xss512m", "-cp", f"{jar}:{lib}", rec["main"]])
            else:
                js = work / "main.js"
                b = process(args, [args.teq, "compiler", "build", *c.sources, "-o", js, *c.teq_flags])
                r = b if b[0] else process(args, ["node", js])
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
    for i, (c, cl, cwant, cmembers, teq_dir, jd) in enumerate(args.client_jobs):
        cp = ":".join([str(teq_dir), lib] + ([str(jd)] if jd else []))
        jobs.append([f"{c.name}/{cl.name}", str(work / "scalac-clients" / str(i)), "compile", cp, " ".join(cl.options),
                     str(cl.path)])
    (work / "client-jobs.tsv").write_text("".join("\t".join(j) + "\n" for j in jobs))
    cs.recorder(work / "client-jobs.tsv", work)
    for i, (c, cl, cwant, cmembers, teq_dir, jd) in enumerate(args.client_jobs):
        d = work / "scalac-clients" / str(i)
        rec = json.loads((d / "scalac.json").read_text())
        got = {"exit": rec["exit"], "crash": cs.unpath(rec.get("crash")), "diagnostics": scalac_diags(rec),
               "other": [], "types": cr.types_of(args.teq, d / "classes", cmembers) if rec["exit"] == 0 else {}}
        cells.append(Cell(c.name, f"client:{cl.name}:scalac", "client", cr.agrees(cwant, got), cwant, got))
    return cells


def read_pending(path=PENDING):
    """pending.tsv by case/cell; a key listed twice is refused before any is read (one row would hide the other)."""
    if not path.exists():
        return {}
    out = {}
    for r in reducer.table(path):
        key = f"{r['case']}/{r['cell']}"
        if key in out:
            raise ValueError(f"{path.name}: {key} listed twice (one row would hide the other)")
        out[key] = r
    return out


def read_inventory():
    inv = {}
    if INVENTORY.exists():
        for r in reducer.table(INVENTORY):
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


def gone_cases(inventory, pending, every, retire):
    """The cases inventory.tsv or pending.tsv holds that cases.tsv (`every`) no longer has, and their cells --retire
    does not name -> (gone, unretired): such a case's cells go only where --retire names each of them."""
    gone = sorted({c for c in inventory if c not in every} | {k.split("/")[0] for k in pending if k.split("/")[0] not in every})
    unretired = [f"{c}/{cell}" for c in gone for cell in sorted(inventory.get(c, set())
                 | {k.split("/", 1)[1] for k in pending if k.split("/")[0] == c}) if f"{c}/{cell}" not in retire]
    return gone, unretired


def write_inventory(cells, inventory, selected, retire):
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
        fh.write("# Every cell of every case (README.md), written by `tests/match-reducer.sh --update`; a run is held to it.\n")
        fh.write("case\tcell\n")
        for c in sorted(new):
            for cell in sorted(new[c]):
                fh.write(f"{c}\t{cell}\n")
    return 0


def judge(cells, pending, inventory=None, selected=(), verbose=True):
    bad = list(inventory_breaks(cells, inventory, selected)) if inventory is not None else []
    produced = set()
    agree = red = 0
    for x in cells:
        produced.add(x.key)
        p = pending.get(x.key)
        dig = cs.digest(x.teq)
        if x.ok and p:
            bad.append(f"NOW AGREES {x.key}: drop its pending entry (--update)")
        elif x.ok:
            agree += 1
        elif p and p["teq_digest"] == dig and p["scalac_digest"] == cs.digest(x.scalac):
            if (p.get("reason") or "").strip():
                red += 1
            else:
                bad.append(f"NO REASON {x.key}: a pending entry is accepted with its reason alone")
        elif p:
            bad.append(f"MOVED {x.key}: teq {cr.short(x.teq)} (digest {dig}, pending {p['teq_digest']})")
        else:
            bad.append(f"FAIL {x.key}: scalac {cr.short(x.scalac)} teq {cr.short(x.teq)}")
    for k in pending:
        if k not in produced:
            bad.append(f"STALE {k}: no cell of this run (--update)")
    if verbose:
        for b in bad:
            print(b)
    return agree, red, bad


# The printer's forms folded for a red diagnostics cell's difference class alone (never for its equality): a term
# shown with its type, `(x : String)`, read as the type; a name's qualifying prefix, `Probe.M`, read as the name.
TERM_SHOWN = re.compile(r"\([\w$]+ : ([^()]*)\)")
QUALIFIER = re.compile(r"\b(?:[A-Za-z_][\w$]*\.)+(?:this\.)?(?=[A-Za-z_])")


def printer_folded(diags):
    return [[d[0], d[2], d[3], [QUALIFIER.sub("", TERM_SHOWN.sub(r"\1", l)) for l in d[4]]] for d in diags]


def difference(x):
    """The difference class of a red cell, computed from the two observations (pending.tsv's `difference`, which
    reasons.tsv's rows select by). A diagnostics cell: `a message without a place` (teq printed a line no diagnostic
    holds); `missing in teq`, `extra in teq` or `places` where the diagnostics' severities and places differ;
    `printer only` where their texts agree once the printer's forms are folded; `trace` where the texts differ only
    after the match type trace's note; else `text`. A codes cell: `codes`. A client cell whose exits and types agree and
    whose diagnostics agree once folded: `client: printer only`. A cell holding what could not be read: `unread`. A case
    scalac gave no verdict: `unobserved`. Otherwise the constraint suite's classes."""
    if x.kind == "unobserved":
        return "unobserved"
    if cs.unread(x.scalac) or cs.unread(x.teq):
        return "unread"
    if x.cell == "codes":
        return "codes"
    if x.cell.startswith("client:") and isinstance(x.scalac, dict) and isinstance(x.teq, dict):
        d = cr.difference(x)
        same = lambda k: x.scalac.get(k) == x.teq.get(k)
        if d == "client" and same("exit") and same("types") and not x.teq.get("other") and \
                printer_folded(x.scalac["diagnostics"]) == printer_folded(x.teq["diagnostics"]):
            return "client: printer only"
        return d
    if x.cell != "diagnostics" or not isinstance(x.teq, dict):
        return cr.difference(x)
    if x.teq["other"]:
        return "a message without a place"
    sp = [(d[0], d[2], d[3]) for d in x.scalac["diagnostics"]]
    tp = [(d[0], d[2], d[3]) for d in x.teq["diagnostics"]]
    if sp != tp:
        if set(tp) < set(sp) or not tp:
            return "missing in teq"
        if set(sp) < set(tp) or not sp:
            return "extra in teq"
        return "places"
    s, t = printer_folded(x.scalac["diagnostics"]), printer_folded(x.teq["diagnostics"])
    if s == t:
        return "printer only"
    heads = lambda ds: [d[3][:len(d[3]) - len(reducer.trace_of(d[3]) or [])] for d in ds]
    if heads(s) == heads(t):
        return "trace"
    return "text"


def read_reasons():
    return reducer.table(REASONS) if REASONS.exists() else []


def reason_for(x, pats):
    """The first reasons.tsv row whose `cells` (an fnmatch over CASE/CELL) matches and whose `difference`, where given,
    is the cell's: (reason, mutation)."""
    for r in pats:
        if fnmatch.fnmatchcase(x.key, r["cells"]) and r["difference"] in ("", "*", difference(x)):
            return r["reason"], r["mutation"]
    return None, ""


COLUMNS = ["case", "cell", "kind", "difference", "mutation", "scalac_digest", "teq_digest", "scalac", "reason"]


def write_pending(cells, pending, explicit, pats, kept=(), dry=False):
    """pending.tsv from this run's red cells. A listed cell whose observation changed is refused unless --reason names
    it (`explicit`): an old reason never passes onto a new observation. `kept` are the other cases' rows."""
    rows, missing, moved = [], [], []
    for x in cells:
        if x.ok:
            continue
        p = pending.get(x.key)
        changed = bool(p) and (p["teq_digest"] != cs.digest(x.teq) or p["scalac_digest"] != cs.digest(x.scalac))
        pat_reason, mutation = reason_for(x, pats)
        if x.key in explicit:
            reason = explicit[x.key]
        elif changed:
            moved.append(x.key)
            continue
        else:
            reason = pat_reason or (p or {}).get("reason", "")
        if not reason:
            missing.append(x.key)
        rows.append([x.case, x.cell, x.kind, difference(x), mutation, cs.digest(x.scalac), cs.digest(x.teq),
                     cr.short(x.scalac, 300), reason])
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
    rows.sort(key=lambda r: (r[0], r[1]))
    with open(PENDING, "w") as fh:
        fh.write("# The cells master gets wrong, each with scalac 3.8.4's observation and the reason (README.md). Written by\n"
                 "# `tests/match-reducer.sh --update`; teq_digest binds teq's whole normalised observation of the cell.\n")
        fh.write("\t".join(COLUMNS) + "\n")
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


def variant(args, **kw):
    a = argparse.Namespace(**vars(args))
    a.plant = a.drop = None
    a.mutation, a.switch = None, False
    for k, v in kw.items():
        setattr(a, k, v)
    return a


# ---- the three mutation checks (README.md) ----------------------------------------------------------------------

def mutation_rows(name):
    return [r for r in reducer.table(MUTATIONS) if r["mutation"] == name]


def named_cases(corpus, rows):
    """The cases a mutations.tsv row names: by `shapes` and `askers` of cases.tsv (each a comma list; `*` any), or by
    `cases` (fnmatch patterns)."""
    out = {}
    for r in rows:
        hit = []
        for c in corpus:
            if r["cases"]:
                if any(fnmatch.fnmatchcase(c.name, p) for p in r["cases"].split(",")):
                    hit.append(c.name)
            elif (r["shapes"] == "*" or c.row["shape"] in r["shapes"].split(",")) and \
                    (r["askers"] == "*" or c.row["asker"] in r["askers"].split(",")):
                hit.append(c.name)
        out[r["what"]] = hit
    return out


NOT_MATCHING = {"codes", "printer only", "alias identity only", "client: alias identity only", "client: printer only",
                "unread"}


def mutation_legacy(args, corpus, lib):
    """Legacy matching kept for covariance and contravariance: master is this mutant. The cells pending.tsv tags
    `legacy` must be exactly the red cells of the cases mutations.tsv names (those whose difference class is the codes',
    the printer's or the alias identity's apart), each category red."""
    rows = mutation_rows("legacy")
    named = named_cases(corpus, rows)
    sel = sorted({n for v in named.values() for n in v})
    cells = run_cases(variant(args), [c for c in corpus if c.name in sel], lib)
    # the cells red for what the printer, the reporter or the type store differ in are no matching's
    red = {x.key for x in cells if not x.ok and difference(x) not in NOT_MATCHING}
    tagged = {k for k, v in read_pending().items() if v["mutation"] == "legacy"}
    ok = True
    for what, names in named.items():
        n = sorted(k for k in red if k.split("/")[0] in names)
        print(f"legacy: {what}: {len(names)} cases, {len(n)} cells red at this binary: {', '.join(n) or 'NONE'}")
        ok &= bool(n)
    if red != tagged:
        ok = False
        for k in sorted(red - tagged):
            print(f"legacy: {k} is red but pending.tsv does not tag it `legacy`")
        for k in sorted(tagged - red):
            print(f"legacy: {k} is tagged `legacy` but not red here")
    green = sorted(x.key for x in cells if x.ok)
    print(f"legacy: the named cases' agreeing cells (what can stay green): {len(green)}")
    print(f"mutation legacy: {'RED as named' if ok else 'NOT AS NAMED'}: {len(red)} cells red, {len(tagged)} tagged")
    return 0 if ok else 1


def mutation_disjoint(args, corpus, lib):
    """Disjointness always false: the probe's switch (TEQ_MATCH_DISJOINT_FALSE) turns the named controls, green at the
    same binary without it, red."""
    rows = mutation_rows("disjoint")
    named = named_cases(corpus, rows)
    sel = [c for c in corpus if c.name in {n for v in named.values() for n in v}]
    plain = run_cases(variant(args), sel, lib)
    args.switch_count = [0]
    switched = run_cases(variant(args, mutation="disjoint", switch=True, switch_count=args.switch_count), sel, lib)
    before = {x.key: x.ok for x in plain}
    ok = args.switch_count[0] > 0
    print(f"disjoint: the switch answered false {args.switch_count[0]} times")
    for what, names in named.items():
        turned = sorted(x.key for x in switched if x.case in names and before.get(x.key) and not x.ok)
        notgreen = sorted(x.key for x in plain if x.case in names and not x.ok and x.cell != "codes")
        print(f"disjoint: {what}: {len(turned)} green cells turned red: {', '.join(turned) or 'NONE'}"
              + (f"; red without the switch: {', '.join(notgreen)}" if notgreen else ""))
        ok &= bool(turned)
    print(f"mutation disjoint: {'RED as named' if ok else 'NOT AS NAMED'}")
    return 0 if ok else 1


REDUCE = "trying to reduce"


def trace_blocks(t):
    """A trace's parts by line index: the reductions tried (`trying to reduce`), the failed case (`does not match`), the
    case lines after `Therefore` (the remaining cases) or after `matches none of the cases`, and the bound lines after
    `The computed bounds`."""
    parts = {"reductions": [], "failed": [], "remaining": [], "none": [], "bounds": []}
    block = None
    for i, l in enumerate(t):
        l = l.strip()
        if l.startswith(REDUCE):
            parts["reductions"].append(i)
            block = None
        elif l.startswith("does not match"):
            parts["failed"].append(i)
        elif l.startswith("Therefore, reduction cannot advance"):
            block = "remaining"
        elif l.startswith("matches none of the cases"):
            block = "none"
        elif l.startswith("The computed bounds"):
            block = "bounds"
        elif l and block:
            parts[block].append(i)
    return parts


def element_mutants(name, traces):
    """The mutants of one case's trace, each borrowing one element from another case's trace: (element, mutated trace).
    An element is mutated where the case's trace has it and another case's differs there."""
    mine = traces[name]
    b = trace_blocks(mine)
    others = [(o, t, trace_blocks(t)) for o, t in sorted(traces.items()) if o != name]
    out = []

    def lines(t, idx):
        return [t[i] for i in idx]

    for element, key in (("the failed case", "failed"), ("the remaining cases", "remaining"),
                         ("the cases none of which matches", "none"), ("the capture bounds", "bounds")):
        if not b[key]:
            continue
        for o, t, ob in others:
            if ob[key] and lines(t, ob[key]) != lines(mine, b[key]):
                new = mine[:b[key][0]] + lines(t, ob[key]) + mine[b[key][-1] + 1:]
                out.append((element, o, new))
                break
    if b["reductions"]:
        for o, t, ob in others:
            if ob["reductions"] and t[ob["reductions"][0]] not in lines(mine, b["reductions"]):
                k = b["reductions"][-1] + 1
                out.append(("a successful reduction not rolled back", o, mine[:k] + [t[ob["reductions"][0]]] + mine[k:]))
                break
    if len(b["reductions"]) >= 2:
        i, j = b["reductions"][0], b["reductions"][1]
        new = list(mine)
        new[i], new[j] = mine[j], mine[i]
        out.append(("the order of the reductions", name, new))
    best, score = None, -1
    for o, t, _ in others:
        if t == mine:
            continue
        k = 0
        while k < min(len(t), len(mine)) and t[k] == mine[k]:
            k += 1
        if k > score:
            best, score = o, k
    if best is not None:
        out.append(("the whole trace", best, traces[best]))
    return out


def with_trace(diags, trace):
    new = []
    for d in diags["diagnostics"]:
        t = reducer.trace_of(d[4])
        if t:
            d = [d[0], d[1], d[2], d[3], list(d[4][:len(d[4]) - len(t)]) + trace]
        new.append(d)
    return {"diagnostics": new, "other": diags["other"]}


def mutation_trace(args, corpus, lib):
    """A trace borrowed from another case: in teq's recorded output, before the comparison, a diagnostic's match type
    trace takes one element of another case's trace (the failed case, the remaining cases, the cases none of which
    matches, the capture bounds, a reduction a successful branch rolled back, the reductions' order) or that case's
    whole trace. Every mutant must turn its cell red with the message's first line unchanged (a judge of the first
    line alone would pass it), and every element must be met."""
    base = run_cases(variant(args), corpus, lib)
    traces = {}
    for x in base:
        if x.cell == "diagnostics" and isinstance(x.teq, dict):
            for d in x.teq["diagnostics"]:
                t = reducer.trace_of(d[4])
                if t:
                    traces.setdefault(x.case, t)
    if not traces:
        print("mutation trace: teq printed no trace in any case: NOT RED")
        return 1
    pending = read_pending()
    ok = True
    counts = {}
    fail = moved = 0
    # a cell whose red is the printer's alone (its trace agreeing with scalac's but for the printer): each mutant must
    # move its difference class to `trace`, the judge seeing the borrowed trace past the printer's forms
    printer = [0, 0]
    for x in base:
        if x.cell != "diagnostics" or x.case not in traces:
            continue
        was_printer = not x.ok and difference(x) == "printer only"
        for element, donor, trace in element_mutants(x.case, traces):
            teq = with_trace(x.teq, trace)
            first_same = [d[4][:1] for d in teq["diagnostics"]] == [d[4][:1] for d in x.teq["diagnostics"]]
            p = pending.get(x.key)
            red = teq != x.scalac and not (p and p["teq_digest"] == cs.digest(teq))
            if red and x.ok:
                fail += 1
            elif red:
                moved += 1
            c = counts.setdefault(element, [0, 0])
            c[0] += 1
            c[1] += red
            moved_class = True
            if was_printer:
                moved_class = difference(Cell(x.case, x.cell, x.kind, False, x.scalac, teq)) == "trace"
                printer[0] += 1
                printer[1] += moved_class
            if not (red and first_same and moved_class):
                ok = False
                print(f"trace: {x.key}: {element} borrowed from {donor}: {'red' if red else 'NOT RED'}"
                      f"{'' if first_same else ', the first line changed'}"
                      f"{'' if moved_class else ', its class still the printer'}")
    elements = ["the failed case", "the remaining cases", "the cases none of which matches", "the capture bounds",
                "a successful reduction not rolled back", "the order of the reductions", "the whole trace"]
    for e in elements:
        n, r = counts.get(e, [0, 0])
        print(f"trace: {e}: {n} mutants, {r} red")
        ok &= n > 0 and n == r
    print(f"trace: the cells red by the printer alone: {printer[0]} mutants, {printer[1]} whose class moved to `trace`")
    ok &= printer[0] > 0
    print(f"mutation trace: {'RED as named' if ok else 'NOT AS NAMED'}: {len(traces)} cases whose teq output carries a "
          f"trace, {fail + moved} mutants red ({fail} of cells agreeing at this binary turned FAIL, {moved} of pending "
          f"cells turned MOVED)")
    return 0 if ok else 1


# ---- the plants (rules 4-6) ---------------------------------------------------------------------------------------

def self_test(args, corpus, lib):
    green = [c for c in corpus if c.name == GREEN]
    by_name = {c.name: c for c in corpus}
    counts = {}

    def red_at(label, subset, plant=None, drop_opt=None, want=None):
        a = variant(args, plant=plant, drop=drop_opt)
        if plant in ("exit", "diagnostics", "type"):
            a.teq = str(PLANT_TEQ)
            os.environ["PLANT_TEQ"], os.environ["PLANT"] = str(args.teq), plant
        cells = run_cases(a, subset, lib)
        os.environ.pop("PLANT", None)
        hit = [x for x in cells if not x.ok and (want is None or x.cell.startswith(want))]
        print(f"plant {label}: {'red at ' + ', '.join(x.cell for x in hit) if hit else 'NOT RED'}")
        counts[label] = bool(hit)

    cells = run_cases(variant(args), green, lib)
    ok = all(x.ok for x in cells) and {x.kind for x in cells} >= {"accepted", "codes", "type", "client", "run"}
    print(f"plant green ({GREEN}): {'all ' + str(len(cells)) + ' cells agree' if ok else 'NOT GREEN'}")
    counts["green"] = ok
    red_at("exit", green, plant="exit", want="exit")
    red_at("diagnostics", green, plant="diagnostics", want="diagnostics")
    red_at("codes", green, plant="diagnostics", want="codes")
    red_at("type", green, plant="type", want="type:")
    red_at("client", green, plant="client", want="client:")
    red_at("run", green, plant="run", want="run:")
    red_at("drop --target", green, drop_opt="--target", want="client:")
    red_at("drop --products", green, drop_opt="--products", want="type:")
    red_at("drop --classpath", [by_name["sep-java-generic"]], drop_opt="--classpath", want="exit")
    red_at("drop --source", [by_name["g-source"]], drop_opt="--source")
    red_at("drop --werror", [by_name["g-werror"]], drop_opt="--werror", want="exit")
    for label, only in (("--only an unknown case", {"no_such_case"}), ("--only selecting nothing", set())):
        try:
            reducer.cases(only)
            refused = False
        except ValueError:
            refused = True
        print(f"plant {label}: {'refused' if refused else 'NOT REFUSED'}")
        counts[label] = refused
    with tempfile.TemporaryDirectory(dir=args.out) as scratch:
        gone = Path(scratch) / "expected"
        shutil.copytree(reducer.EXPECTED / GREEN, gone / GREEN)
        shutil.rmtree(gone / GREEN / "product")
        shutil.rmtree(gone / GREEN / "clients")
        saved, reducer.EXPECTED = reducer.EXPECTED, gone
        try:
            plant_cells = run_cases(variant(args), green, lib)
        finally:
            reducer.EXPECTED = saved
        missing = [b for b in inventory_breaks(plant_cells, read_inventory(), {GREEN}) if b.startswith("MISSING")]
        print(f"plant a record gone ({GREEN}'s product and clients): "
              f"{str(len(missing)) + ' cells MISSING' if missing else 'NOT RED'}")
        counts["record gone"] = bool(missing)
    apart = cs.normalise_type("A$1") != cs.normalise_type("A$2") and \
        cs.normalise_type("x$proxy1", {"x$proxy1"}) == cs.normalise_type("x$proxy2", {"x$proxy2"})
    print(f"plant a user's A$1 against A$2: {'kept apart, a generated name folded' if apart else 'FOLDED'}")
    counts["user name kept"] = apart
    never = not cr.agrees(f"{cs.UNREAD} a", f"{cs.UNREAD} a")
    print(f"plant an unread signature on both sides: {'red' if never else 'AGREES'}")
    counts["unread red"] = never
    pend = read_pending()
    key = next(iter(pend))
    p0 = pend[key]
    fake = Cell(p0["case"], p0["cell"], p0["kind"], False, "planted scalac", "planted teq")
    refused = write_pending([fake], {key: p0}, {}, read_reasons(), dry=True) == 2
    print(f"plant a moved observation without --reason: {'refused' if refused else 'BLESSED'}")
    counts["moved refused"] = refused
    held_ok = True
    for (case, name) in reducer.held():
        held_ok &= (reducer.EXPECTED / case / "clients" / name / "held.json").exists()
    with tempfile.TemporaryDirectory(dir=args.out) as scratch:
        gone = Path(scratch) / "expected"
        hc = by_name.get("sep-library-33")
        if hc is not None:
            shutil.copytree(reducer.EXPECTED / hc.name, gone / hc.name)
            (gone / hc.name / "clients" / "ConsumerDefault" / "held.json").unlink()
            saved, reducer.EXPECTED = reducer.EXPECTED, gone
            try:
                hcells = run_cases(variant(args), [hc], lib)
            finally:
                reducer.EXPECTED = saved
            no_held = [x for x in hcells if x.cell.startswith("client:ConsumerDefault:") and not x.ok
                       and "no held record" in str(x.scalac)]
            held_ok &= len(no_held) == 3
    print(f"plant a held client's held.json gone: {'its three cells red, no held record' if held_ok else 'NOT RED'}")
    counts["held record gone"] = held_ok
    w = reducer.RECURRING
    cut = window_cut(["Recursion limit exceeded.", w, "reduce a", "reduce b"]) == window_cut(["Recursion limit exceeded.", w, "reduce c"]) \
        and window_cut(["Recursion limit exceeded.", w, "x"]) != window_cut(["Match type reduction failed.", w, "x"]) \
        and window_cut(["no heading", "kept"]) == ["no heading", "kept"]
    print(f"plant two RecursionOverflow windows, one kind: {'the window cut, the kind held' if cut else 'NOT HELD'}")
    counts["window cut, kind held"] = cut
    every = {c.name for c in reducer.cases(None)}
    g1, u1 = gone_cases({"zz_gone": {"exit", "codes"}}, {"zz_gone/codes": {}}, every, set())
    g2, u2 = gone_cases({"zz_gone": {"exit", "codes"}}, {"zz_gone/codes": {}}, every, {"zz_gone/exit", "zz_gone/codes"})
    held = g1 == ["zz_gone"] and u1 == ["zz_gone/codes", "zz_gone/exit"] and g2 == ["zz_gone"] and u2 == []
    print(f"plant a case gone from cases.tsv, its cells listed: {'refused unless each is retired' if held else 'NOT HELD'}")
    counts["gone case held"] = held
    with tempfile.TemporaryDirectory(dir=args.out) as scratch:
        dup = Path(scratch) / "pending.tsv"
        lines = PENDING.read_text().splitlines(True)
        first = next(i for i, l in enumerate(lines) if not l.startswith("#") and not l.startswith("case\t"))
        dup.write_text("".join(lines[:first + 1] + [lines[first]] + lines[first + 1:]))
        try:
            read_pending(dup)
            refused = False
        except ValueError as e:
            refused = "listed twice" in str(e)
    print(f"plant a pending key listed twice: {'refused' if refused else 'NOT REFUSED'}")
    counts["duplicate pending key"] = refused
    k0, p0 = next(iter(read_pending().items()))
    x0 = Cell(p0["case"], p0["cell"], p0["kind"], False, None, None)
    plain = dict(p0)
    _a, _r, b1 = judge([x0], {k0: dict(plain, teq_digest=cs.digest(None), scalac_digest=cs.digest(None))}, verbose=False)
    _a, _r, b2 = judge([x0], {k0: dict(plain, teq_digest=cs.digest(None), scalac_digest=cs.digest(None), reason="")},
                       verbose=False)
    empty = not b1 and any(b.startswith("NO REASON") for b in b2)
    print(f"plant a pending entry with an empty reason: {'red' if empty else 'NOT RED'}")
    counts["empty reason red"] = empty
    with tempfile.TemporaryDirectory(dir=args.out) as scratch:
        r = subprocess.run(["bash", str(reducer.HERE / "probe" / "stack.sh"), str(Path(scratch) / "no-probe"),
                            str(Path(scratch) / "out")], capture_output=True, text=True, timeout=60)
        cannot = r.returncode == 2 and "cannot start" in r.stderr
    print(f"plant the stack probe with a compiler that cannot start: {'exit 2, no measurement' if cannot else 'NOT REFUSED'}")
    counts["stack probe refused"] = cannot
    r = subprocess.run([sys.executable, "-B", str(reducer.HERE / "ledger" / "ledger.py"), "--self-test"],
                       capture_output=True, text=True, timeout=300)
    ledger_ok = r.returncode == 0 and "0 wrong" in r.stdout
    print(f"plant the ledger's callers (its own five plants red, two moved-lines passes green): {'as each must' if ledger_ok else 'WRONG: ' + r.stdout[-200:] + r.stderr[-200:]}")
    counts["ledger callers"] = ledger_ok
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
    p.add_argument("--mutation", choices=["legacy", "disjoint", "trace"])
    args = p.parse_args()
    args.teq = str(Path(args.teq).resolve())
    args.plant = args.drop = None
    args.switch, args.switch_count = False, [0]
    args.out = reducer.ROOT / "out" / "match-reducer"
    args.out.mkdir(parents=True, exist_ok=True)
    corpus = reducer.cases(set(args.only) if args.only else None)
    lib = cs.scala_library()
    if args.mutation:
        check = {"legacy": mutation_legacy, "disjoint": mutation_disjoint, "trace": mutation_trace}[args.mutation]
        mode, args.mutation = args.mutation, None
        return check(args, corpus, lib)
    cells = run_cases(args, corpus, lib)
    (args.out / "cells.json").write_text(json.dumps([vars(x) for x in cells], ensure_ascii=False, indent=0))
    selected = {c.name for c in corpus}
    full = read_pending()
    inventory = read_inventory()
    gone, unretired = gone_cases(inventory, full, {c.name for c in reducer.cases(None)}, set(args.retire))
    pending = {k: v for k, v in full.items() if k.split("/")[0] in selected}
    kept = [[v[k] for k in COLUMNS] for k2, v in full.items() if k2.split("/")[0] not in selected | set(gone)]
    if args.update:
        if unretired:
            print("INVALID: --update refuses to drop the cells of a case cases.tsv no longer has unless --retire names "
                  "each: " + ", ".join(unretired), file=sys.stderr)
            return 2
        explicit = dict(r.split("=", 1) for r in args.reason)
        status = write_pending(cells, pending, explicit, read_reasons(), kept)
        inventory = {c: v for c, v in inventory.items() if c not in gone}
        return status or write_inventory(cells, inventory, selected, set(args.retire))
    agree, red, bad = judge(cells, pending, inventory, selected)
    for c in gone:
        bad.append(f"GONE CASE {c}: in inventory.tsv or pending.tsv, not in cases.tsv (--update --retire CASE/CELL each)")
        print(bad[-1])
    kinds = {}
    for x in cells:
        kinds.setdefault(x.kind, [0, 0])[0 if x.ok else 1] += 1
    cases_red = {x.case for x in cells if not x.ok}
    cases_red_nocodes = {x.case for x in cells if not x.ok and x.cell != "codes"}
    print(f"match-reducer: {len(corpus)} cases, {len(cells)} cells: {agree} agree, {red} pending red, {len(bad)} failures; "
          f"{len(cases_red)} cases with a pending cell ({len(cases_red_nocodes)} besides codes), "
          f"{len(corpus) - len(cases_red_nocodes)} agreeing controls besides codes; by kind (agree/red): "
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
