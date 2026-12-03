"""What lifting leaves in a class file (lifted_rows.py's recogniser, rows a to d), this compiler's against scalac 3.8.4's.

`run.sh` (the gate's line) judges the cells; `run.sh --whole` the cells and the whole form (the one-file programs
of tests/cases, `capture.py`'s filter); `--self-test` runs the plants alone (they run first in every run);
`--list FILE` writes the list of a run; `--count --master BIN`: the list's lines, the cells unequal on master's
binary, the cells right on master and unequal on the head. `--oracle [--capture DIR]` records scalac's side again
into `expected.tsv` (the whole form's programs from a capture made by `capture.py`), bound to the generated sources
by `inputs.tsv` (tests/support/inputs.py: a record whose cell's sources changed, or another oracle, fails the run
before a cell is judged).

THE LIST (`known.tsv`): a line a cell and a family it differs in (`cell`, `family`, the first 16 hex digits of the
SHA-256 of scalac's record of the cell and of this compiler's whole observation, the first difference for the
reader). A difference with no line, a line whose digests are not the run's, a line whose family the run does not
observe, a line of a cell the record lacks: each red. The family `lifting` is the part's (LambdaLift, ElimStaticThis,
ExpandPrivate, CountOuterAccesses with DropOuterAccessors: the design's slice 1): every commit of it removes the
lines it turns. A program whose value differs is of the family `value`; a build whose end is another on each side
(built, refused, refused with no record), `build`; a build of this compiler whose class does not link, `does not
link` (its one row holds every such class with the verifier's first line, bound by the line's digest; no other row
of the program is compared).

A BUILD's END is judged by the class-file oracle's one judge (observe.py, tests/class-oracle/sides.py `verdict`): a
build of this compiler that ended abnormally (a timeout, a crash, a status it does not document, 127 a compiler that
could not start among them, no diagnostics file or products manifest, a class that does not link) is red whatever
the list holds. Two refusals are equal when both are refusals by that judge (a documented status with a located
error; scalac's record is held to it when it is read); their diagnostics are not compared here (the class-file
oracle's `neither` state compares them by tests/board/dotty.py's judge). A listed line binds the observation without
its verdict, which is computed from the exit and the streams it binds and from the diagnostics file."""
import argparse
import hashlib
import re
import json
import os
import sys
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tests" / "support"))
import inputs  # noqa: E402
import cells as cells_mod  # noqa: E402
import capture  # noqa: E402
import observe  # noqa: E402
import lifted_rows as rows  # noqa: E402
import scalac_side as sc  # noqa: E402

EXPECTED = HERE / "expected.tsv"
INPUTS = HERE / "inputs.tsv"
KNOWN = HERE / "known.tsv"
GOVERNED = "lifting"
RERECORD = "tests/lifted-members/run.sh --oracle --capture <capture.py's directory>"


class Red(Exception):
    pass


UNBOUND = ("verdict", "pickle_said")


def sha(value):
    bound = {k: v for k, v in value.items() if k not in UNBOUND} if isinstance(value, dict) else value
    return hashlib.sha256(json.dumps(bound, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def all_cells(whole):
    out = cells_mod.cells()
    if whole:
        for p in capture.whole_form(REPO / "tests" / "cases"):
            out.append((f"wf_{p.stem}", {p.name: p.read_text()}, None))
    return out


def generate(table, chosen):
    for cid, files, _ in chosen:
        d = Path(table) / "cells" / cid
        d.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            (d / name).write_text(text)


def load_record():
    """{cell: scalac's record}; a malformed or doubled line is Red."""
    out = {}
    for n, line in enumerate(EXPECTED.read_text().splitlines(), 1):
        if not line or line.startswith("#"):
            continue
        f = line.split("\t", 1)
        try:
            assert len(f) == 2
            rec = json.loads(f[1])
            assert isinstance(rec, dict) and "build" in rec
        except (AssertionError, ValueError):
            raise Red(f"expected.tsv line {n} is malformed")
        if f[0] in out:
            raise Red(f"expected.tsv holds {f[0]} twice")
        bad = refused_without_error(rec)
        if bad:
            raise Red(f"expected.tsv line {n}: {f[0]}: {bad}")
        out[f[0]] = rec
    return out


def refused_without_error(rec):
    """Where scalac's record claims a refusal that is none by the one judge: a status other than 1, or no located
    error in what it printed (fail-closed rule 8, on the oracle's side)."""
    b = rec["build"]
    if b["exit"] == 0:
        return None
    if b["timed_out"] or b["exit"] != 1:
        return f"scalac ended {'at its bound' if b['timed_out'] else b['exit']}, no refusal"
    if not any(d["severity"] == "error" for d in sc.po.located(b["stderr"], None, {})):
        return "a refusal of scalac's with no located error"
    return None


def load_known(path):
    out, reds = {}, []
    for n, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) < 4:
            reds.append(f"known.tsv line {n} is malformed")
            continue
        if (f[0], f[1]) in out:
            reds.append(f"known.tsv lists {f[0]} under {f[1]} twice")
        out[(f[0], f[1])] = (f[2], f[3])
    return out, reds


RECEIVER = "the lifted method's receiver: static with the instance a parameter, or an instance method (LambdaLift's logical owner, Dependencies 195-232; ElimStaticThis)"
FLAGS = "the lifted method's flags (liftLocals 104-114: Private, Lifted, Final in a class)"
NUMBERING = "the simulating walks' numbering"
COPIES = "the copies of local defs in lifted classes"
EXPANSION = "the expansion's rule (a name clash here, ExpandPrivate's access from another class)"


def params(desc):
    """The parameter types and the result of a method descriptor."""
    out, i = [], 1
    while desc[i] != ")":
        j = i
        while desc[j] == "[":
            j += 1
        j = desc.index(";", j) + 1 if desc[j] == "L" else j + 1
        out.append(desc[i:j])
        i = j
    return out, desc[i + 1:]


def by_parameters(a, b):
    """(family, what, mechanism) of two lifted methods of one name and class whose descriptors differ, from what
    differs in them: an instance taken as a parameter (the receiver), a cell's class (CapturedVars, slice 2), a
    parameter or the result erased to `Object` where scalac keeps its type (the closure's signature: the eraser's)."""
    (pa, ra), (pb, rb) = params(a["desc"]), params(b["desc"])
    if a["static"] != b["static"] and abs(len(pa) - len(pb)) == 1:
        return GOVERNED, "(a) receiver", RECEIVER
    if len(pa) == len(pb):
        diffs = [(x, y) for x, y in zip(pa + [ra], pb + [rb]) if x != y]
        if diffs and all(x.startswith("Lscala/runtime/") and x.endswith("Ref;") and y.startswith("Lscala/runtime/") and y.endswith("Ref;") for x, y in diffs):
            return "cells", "(a) a cell's class", "CapturedVars' cell class (the design's slice 2)"
        if diffs and all("Ljava/lang/Object;" in (x, y) for x, y in diffs):
            return "closure signature", "(a) a parameter or the result erased to Object", "the closure method's erased signature (the eraser's, not lifting's)"
    return GOVERNED, "(a) descriptor", "not explained"


def what_differs(sc_rows, tq_rows):
    """[(family, what, mechanism, detail)] between scalac's rows and this compiler's of one program. Family and
    mechanism are computed from what differs: the design's slice 1 mechanisms (family `lifting`), another part's
    (`cells`, `closure signature`, `local class attributes`, `private member absent`), or `not explained`."""
    out = []
    sk = {rows.key(r): r for r in sc_rows}
    tk = {rows.key(r): r for r in tq_rows}
    for k in sorted(set(sk) | set(tk), key=str):
        a, b = sk.get(k), tk.get(k)
        kind = k[0]
        if a and b:
            if a == b:
                continue
            fields = sorted(f for f in set(a) | set(b) if a.get(f) != b.get(f))
            fam, mech = GOVERNED, "not explained"
            if kind == "a" and "static" in fields:
                mech = RECEIVER
            elif kind == "a" and "access" in fields:
                mech = FLAGS
            elif kind == "c":
                if a["as"] and b["as"]:
                    mech = EXPANSION
                else:
                    fam, mech = "private member absent", "a private member one class file lacks (not lifting's)"
            out.append((fam, f"({kind}) {', '.join(fields)}", mech, f"{k}: scalac {json.dumps({f: a.get(f) for f in fields})}, this compiler {json.dumps({f: b.get(f) for f in fields})}"))
            continue
        here, other, side = (a, tq_rows, "scalac") if a else (b, sc_rows, "this compiler")
        fam, mech, what = GOVERNED, "not explained", f"({kind}) a member {side} alone has"
        if kind == "a":
            same_name = [r for r in other if r["kind"] == "a" and r["class"] == here["class"] and r["name"] == here["name"]]
            same_line = [r for r in other if r["kind"] == "a" and r["class"] == here["class"] and r["line"] == here["line"] and here["line"] is not None]
            elsewhere = [r for r in other if r["kind"] == "a" and r["name"] == here["name"] and r["class"] != here["class"]]
            if same_name:
                if a is None:
                    continue  # judged once, from scalac's row
                fam, what, mech = by_parameters(here, same_name[0])
            elif elsewhere:
                what, mech = "(a) owner", COPIES
            elif same_line:
                what, mech = "(a) name", NUMBERING
        elif kind == "b":
            fam, what, mech = "local class attributes", f"(b) a local or anonymous class {side} alone marks so (EnclosingMethod)", "the class file's EnclosingMethod and InnerClasses (the back end's, not lifting's)"
        elif kind == "d":
            what = f"(d) an outer member {side} alone has"
        out.append((fam, what, mech, f"{k} {side} alone: {json.dumps(here, sort_keys=True)[:300]}"))
    return out


def cell_differences(record, obs):
    """[(family, what, mechanism, detail)] of one cell."""
    out = []
    sk, tk = ("built" if record["build"]["exit"] == 0 else "refused"), obs["verdict"]["kind"]
    sb, tb = sk == "built", tk == "built"
    if tk == "does not link":
        return [("does not link", "does not link", "-", json.dumps(obs["unlinked"]))]
    if sk != tk:
        out.append(("build", "build", "-", f"scalac {sk}, this compiler {tk} ({obs['build']['stderr'][-200:]!r})"))
    if sb and tb:
        if "pickle_error" in obs:
            said = obs.get("pickle_said") or "-"
            out.append((f"pickle read alone: {obs['pickle_error']}", "the pickle reader cannot read this compiler's pickles, read alone",
                        said.splitlines()[0][:160].replace("\t", " "), said))
        else:
            out += what_differs(record["rows"], obs["rows"])
    want, got = record.get("run"), obs.get("run")
    if want is not None and got is not None and (want["exit"], want["timed_out"], want["stdout"]) != (got["exit"], got["timed_out"], got["stdout"]):
        out.append(("value", "value", "-", f"scalac {want['stdout']!r} exit {want['exit']}, this compiler {got['stdout']!r} exit {got['exit']}"))
    return out


def judge(records, observations, known):
    reds, families, details = [], {}, {}
    for cid in sorted(observations):
        if cid not in records:
            reds.append(f"{cid}: a cell with no record")
            continue
        obs = observations[cid]
        if "error" in obs:
            reds.append(f"{cid}: {obs['error']}")
            continue
        v = obs.get("verdict")
        if not isinstance(v, dict) or v.get("kind") not in ("built", "refused", "refused with no record", "does not link", "abnormal"):
            reds.append(f"{cid}: this compiler's build carries no verdict")
            continue
        if v["kind"] == "abnormal":
            reds.append(f"{cid}: this compiler {v['why']}")
            continue
        diffs = cell_differences(records[cid], obs)
        fams = sorted({d[0] for d in diffs})
        families[cid], details[cid] = fams, diffs
        line = (sha(records[cid])[:16], sha(obs)[:16])
        for fam in fams:
            listed = known.get((cid, fam))
            if listed is None:
                first = next(d for d in diffs if d[0] == fam)
                reds.append(f"{cid}: {fam} differs and is not listed ({first[1]}: {first[3][:160]})")
            elif listed != line:
                reds.append(f"{cid}: its {fam} line is stale (listed {listed}, observed {line})")
    for (cid, fam) in sorted(known):
        if cid not in records:
            reds.append(f"known.tsv lists {cid}, a cell the record lacks")
        elif cid in families and fam not in families[cid]:
            reds.append(f"{cid}: listed under {fam}, which the run does not observe")
    return reds, families, details


REPORTED = "the reading reported errors"


def pickle_failure(said):
    """(what is stable of a failed read of this compiler's pickles, what the reader said): one rule for every failure
    the reader prints (Members.scala's `error` line). Where the reading reported errors, that form; where an exception
    ended it, the exception's class, the text before its first `: `. The message after the class is not stable: dotty
    computes a TypeError's message when it is asked for (TypeErrors.scala 48-49, `toMessage`, and "TypeError" where
    that throws), in the reader's failing state, so two reads of one pickle can say two things."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", said).strip()
    return (text if text == REPORTED else text.split(": ", 1)[0]), text


def normalised(teq_side):
    """This compiler's side of a cell as a listed line binds it: a failed read of its pickles by its stable part, what
    the reader said beside it, bound by no digest (UNBOUND)."""
    o = dict(teq_side)
    if "pickle_error" in o:
        o["pickle_error"], o["pickle_said"] = pickle_failure(o["pickle_error"])
    return o


def teq_observations(teq, work, chosen, jobs):
    """{cell: this compiler's observation}: a tool that cannot start is the cell's named failure."""
    try:
        res = observe.observe(work, chosen, teq, scalac_too=False, jobs=jobs)
        return {cid: {**normalised(o["teq"]), "verdict": o["verdicts"]["teq"]} for cid, o in res.items()}
    except (observe.ToolFailure, sc.po.SessionLeft, observe.class_file_rows.LinkerFailure) as e:
        raise Red(f"the harness: {e}")
    except OSError as e:
        return {cid: {"error": f"a tool cannot start: {e.filename or ''} ({e.strerror})"} for cid, _, _ in chosen}


def summary(records, families, details):
    rows_by_kind = Counter()
    for cid, rec in records.items():
        if cid in families:
            for r in rec.get("rows", []):
                rows_by_kind[r["kind"]] += 1
    whats, mechs, unexplained = Counter(), Counter(), []
    for cid, ds in details.items():
        for fam, what, mech, detail in ds:
            if fam == GOVERNED:
                whats[what] += 1
                mechs[mech] += 1
                if mech == "not explained":
                    unexplained.append((cid, what, detail))
    return rows_by_kind, whats, mechs, unexplained


def capture_records(cap, wf, work, jobs, cases=REPO / "tests" / "cases", pins=None):
    """scalac's records of the whole form's programs `wf` from the capture `cap`: a program whose binding does not hold
    fails the record; one whose class of scalac's does not link is left out, `no oracle`, where the class oracle's list
    pins it so (sides.read_pins, judged by sides.pin_faults), and fails the record where no pin holds. A pin binds when
    its program is among `wf`; another is not judged, and said."""
    records, groups, where = {}, [], {}
    missing = 0
    stale = []
    for cid, files, _ in wf:
        st = cap / cid[3:] / "status.json"
        if not st.exists():
            missing += 1
            continue
        status = capture.read_status(st)
        faults = capture.binding_faults(status, (Path(cases) / next(iter(files))).read_bytes())
        if faults:
            stale.append(f"{cid} ({', '.join(faults)})")
            continue
        records[cid] = {"build": {k: status[k] for k in ("exit", "stderr", "timed_out")}}
        if status["exit"] == 0:
            where[cid] = len(groups)
            groups.append(observe.tastys(cap / cid[3:] / "classes"))
    if stale:
        raise Red(f"the capture's binding does not hold for {len(stale)} programs, which are captured again before "
                  f"a record is made of them: {' '.join(stale[:10])}")

    def unlinked(cid):
        d = cap / cid[3:] / "classes"
        names = [str(q.relative_to(d))[:-len(".class")] for q in sorted(d.rglob("*.class"))]
        return cid, observe.class_file_rows.unlinked(d, names, [sc.SL])
    with ThreadPoolExecutor(max(1, jobs)) as ex:
        found = {cid: faults for cid, faults in ex.map(unlinked, sorted(where)) if faults}
    every_pin = observe.sides.read_pins(*([pins] if pins else []))
    programs = {c[0] for c in wf}
    outside = sorted(c for c in every_pin if c not in programs)
    if outside:
        print(f"lifted-members oracle: outside the population and not judged: {len(outside)} pins ({' '.join(outside)})")
    bad = observe.sides.pin_faults(found, {c: v for c, v in every_pin.items() if c in programs})
    if bad:
        raise Red(f"the pins of the class oracle's list do not hold for this capture: {' | '.join(bad[:5])}")
    for cid in found:
        print(f"lifted-members oracle: no oracle {cid}, pinned: a class of scalac's does not link")
        del records[cid]
        where.pop(cid)
    kept = sorted(where, key=where.get)
    groups = [groups[where[c]] for c in kept]
    where = {c: i for i, c in enumerate(kept)}
    pickles = observe.read_pickles_parallel(work, groups, jobs) if groups else []
    print(f"lifted-members oracle: the capture holds no record of {missing} programs of the whole form (no oracle)")
    for cid in where:
        r, fams = rows.read_build(observe.blobs(cap / cid[3:] / "classes"), pickles[where[cid]])
        records[cid]["rows"], records[cid]["families"] = r, fams
    return records


def population_refusal(cap, wf):
    """Why the record is not made from this capture, or None: the record holds the whole form, so it is made from a
    capture that names its population (capture.py) and holds each of the whole form's programs `wf`, each program's
    directory present."""
    try:
        stems = capture.read_population(cap)
    except ValueError as e:
        return str(e)
    if stems is None:
        return (f"--oracle --capture needs a capture that names its population ({capture.POPULATION}, written by "
                f"capture.py when its run ends): capture again over tests/cases")
    absent = [s for s in stems if not (cap / s).is_dir()]
    if absent:
        return f"the capture's population names {len(absent)} programs whose directory is absent: {' '.join(absent[:10])}"
    inside = {f"wf_{s}" for s in stems} & {c[0] for c in wf}
    if len(inside) < len(wf):
        return (f"--oracle --capture records the whole form, and this capture's population is partial: {len(inside)} of "
                f"{len(wf)} whole-form programs (a partial population is judged by tests/class-oracle/run.sh --whole "
                f"--capture DIR, without --record)")
    return None


def oracle(capture_dir, whole, jobs):
    """scalac's records of the cells (built now) and, with a capture, of the whole form's programs."""
    work = REPO / "out" / "lifted-members" / "oracle"
    work.mkdir(parents=True, exist_ok=True)
    chosen = all_cells(whole)
    wf = [c for c in chosen if c[0].startswith("wf_")]
    refusal = population_refusal(Path(capture_dir), wf) if whole else None
    if refusal:
        raise Red(refusal)
    table = work / "table"
    generate(table, chosen)
    wrong = inputs.compiler_faults(sc.ORACLE, ":".join(sc.SC), sc.SL, run=sc.scalac_version)
    if wrong:
        raise Red("the oracle: " + "; ".join(wrong))
    records = {}
    built = [c for c in chosen if not c[0].startswith("wf_")]
    res = observe.observe(work, built, os.environ.get("TEQ", "teq"), scalac_too=True, jobs=jobs)
    bad = [f"{cid}: {o['verdicts']['scalac']['why'] or o['verdicts']['scalac']['kind']}" for cid, o in sorted(res.items())
           if o["verdicts"]["scalac"]["kind"] not in ("built", "refused")]
    if bad:
        raise Red("scalac's side failed: " + "; ".join(bad[:5]))
    for cid, o in res.items():
        records[cid] = o["scalac"]
    if whole:
        records.update(capture_records(Path(capture_dir), wf, work, jobs))
    text = "# scalac 3.8.4's record of each cell (run.py --oracle): `<cell>\\t<record>`\n" + \
        "".join(f"{cid}\t{json.dumps(records[cid], sort_keys=True)}\n" for cid in sorted(records))
    inputs.write_staged(str(EXPECTED), text, str(INPUTS), str(table), sc.ORACLE)
    print(f"lifted-members oracle: {len(records)} cells recorded")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--whole", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--no-self-test", action="store_true")
    ap.add_argument("--list")
    ap.add_argument("--count", action="store_true")
    ap.add_argument("--master")
    ap.add_argument("--oracle", action="store_true")
    ap.add_argument("--capture")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--work", default=os.environ.get("LM_WORK", "out/lifted-members/run"))
    a = ap.parse_args()
    if a.oracle:
        oracle(a.capture, bool(a.capture), a.jobs)
        return
    teq = os.environ.get("TEQ", "target/release/teq")
    work = Path(a.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    records = load_record()
    if not a.no_self_test:
        import selftest
        ok, last = selftest.run_all(teq, work / "selftest", records)
        print(last)
        if not ok:
            print("lifted-members: RED the self-test")
            sys.exit(2)
        if a.self_test:
            return
    chosen = [c for c in all_cells(a.whole) if c[0] in records or not c[0].startswith("wf_")]
    no_oracle = sum(1 for c in all_cells(a.whole) if c[0].startswith("wf_") and c[0] not in records)
    if no_oracle:
        print(f"lifted-members: no oracle {no_oracle} (programs of the whole form scalac's record does not hold)")
    table = work / "table"
    generate(table, chosen)
    stale = inputs.faults(INPUTS.read_text() if INPUTS.exists() else "", EXPECTED.read_text(), str(table), sc.ORACLE,
                          () if a.whole else ("wf_",))
    if stale:
        for s in stale:
            print(f"STALE RECORD: {s}; record again: {RERECORD}")
        print(f"lifted-members: RED the record's binding ({len(stale)})")
        sys.exit(2)
    known, kreds = load_known(KNOWN)
    ids = {c[0] for c in chosen}
    known = {k: v for k, v in known.items() if k[0] in ids}
    observations = teq_observations(teq, work / "obs", chosen, a.jobs)
    reds, families, details = judge({c: records[c] for c in ids if c in records}, observations, known)
    reds = kreds + reds
    if a.list:
        with open(a.list, "w") as f:
            f.write("# cell\tfamily\tscalac record sha256 (16)\tthis compiler's observation sha256 (16)\tfirst difference (for the reader)\n")
            for cid in sorted(families):
                for fam in families[cid]:
                    first = next(d for d in details[cid] if d[0] == fam)
                    f.write(f"{cid}\t{fam}\t{sha(records[cid])[:16]}\t{sha(observations[cid])[:16]}\t{first[1]}: {first[2]}\n")
        print(f"lifted-members: the list written to {a.list}")
    rows_by_kind, whats, mechs, unexplained = summary(records, families, details)
    programs = sum(1 for c in families if c.startswith("wf_"))
    equal = sum(1 for c in families if not families[c])
    governed = sum(1 for c in families if GOVERNED in families[c])
    by_fam = Counter(f for fs in families.values() for f in fs if f != GOVERNED)
    print(f"rows of scalac's record by kind: {json.dumps(dict(sorted(rows_by_kind.items())))}")
    print(f"what differs: {json.dumps(dict(whats.most_common()))}")
    print(f"by mechanism: {json.dumps(dict(mechs.most_common()))}")
    for cid, what, detail in unexplained[:60]:
        print(f"NOT EXPLAINED {cid}: {what}: {detail[:240]}")
    if a.count:
        master = a.master or teq
        mobs = observations if Path(master).resolve() == Path(teq).resolve() else teq_observations(master, work / "master", chosen, a.jobs)
        _, mfam, _ = judge({c: records[c] for c in ids if c in records}, mobs, {})
        print(f"count: list lines {len(known)}, unequal on master {sum(1 for c in mfam if mfam[c])}, right on master and not on the head {sum(1 for c in mfam if not mfam[c] and families.get(c))}")
    for r in reds:
        print(f"RED {r}")
    print(f"lifted-members: cells {len(families)} (whole-form programs {programs}); equal {equal}, governed {governed}, "
          f"other families {json.dumps(dict(by_fam))}; {'RED ' + str(len(reds)) if reds else 'green'}")
    sys.exit(2 if reds else 0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Red as e:
        print(f"lifted-members: RED {e}")
        sys.exit(2)
    except BaseException:
        traceback.print_exc()
        print("lifted-members: RED the run ended by an exception")
        sys.exit(2)
