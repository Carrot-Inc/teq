"""The class-file oracle: for each cell, scalac 3.8.4's classes (a kept record, `expected.tsv`) against this
compiler's ($TEQ), every class of the same sources read whole by tests/support/class_file_rows.py and compared with
no intersection (compare.py); each difference named by the mechanism that turns it (rules.py), and held by a listed
line (`known.tsv`) bound to scalac's record of the cell and to this compiler's whole observation.

  run.sh                          the cells (the gate's line): the self-test's plants first, then the cells
  run.sh --whole --capture DIR    the cells and the whole form, scalac's side read from a capture made by
                                  tests/lifted-members/capture.py (run by hand, not by the gate's line), over the
                                  capture's population (below)
  run.sh --self-test              the plants alone
  run.sh --list FILE              the list of a run's cells written to FILE (known.tsv's form; the whole form's
                                  programs are never listed)
  run.sh --count --master BIN     the list's lines, the cells unequal on master, the cells right on master and not
                                  on the head
  run.sh --oracle                 scalac's record of the cells made again (expected.tsv with inputs.tsv)

A LISTED LINE: `<cell>\\t<mechanism>\\t<scalac record sha256 (16)>\\t<this compiler's observation sha256 (16)>\\t
<rows>\\t<first row, for the reader>`. A difference with no line, a line whose digests are not the run's, a line
of a mechanism the run does not observe on that cell, a line of a cell the record lacks: each red. A build of this
compiler's that ended abnormally is red by name whatever the list holds, for every cell the run judges: the cells,
the whole form's programs over a whole or a partial population, and either binary of the two-binary mode (`judge`).

A program of the whole form is held by the summary, not by the list, but for two states, which the list holds in
every form: `does not link` (a class of this compiler's that does not link: the line binds the observation, which
holds every such class with the verifier's first line) and `no oracle: scalac's class does not link` (a PIN: the
program has no oracle because a class of scalac's capture does not link, and the line binds those classes with the
verifier's first line, in its third column, and `-` in its fourth). A pin that does not hold, a program in that
state with no pin, and a pin the run does not observe are each red.

THE CAPTURE's POPULATION: the programs the capture was asked to hold (its `population.json`, written by capture.py).
A pin or a listed line binds when its program is in the population. A program of the tree's whole form that the
population does not hold is outside it: not judged, counted and said, `population: partial, <k> of <n> whole-form
programs; outside it and not judged: <p> pins (<programs>), <l> listed lines of <m> programs`, and the summary is
not compared; where it holds every one, `population: whole, <n> programs` (with the same `outside it` words where a
pin or a listed line names a program the tree's whole form does not hold). The run's last line carries the same
words, in the two-binary mode too, which runs over a partial population (a reviewer's proof of a part may be run so).
A population that names a program whose directory is absent is red. A capture made before its population was written
names none: it is read as its directories that hold a status.json, and said so in a line. `--record` writes the
summary from the whole population of a capture that names it, and refuses any other in one line."""
import argparse
import gzip
import hashlib
import json
import os
import sys
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "tests" / "support"))
import inputs  # noqa: E402
import population  # noqa: E402
import compare  # noqa: E402
import sides  # noqa: E402
import rules  # noqa: E402
import moved  # noqa: E402
import scalac_side as sc  # noqa: E402
import observe as lifted_observe  # noqa: E402
import capture as lifted_capture  # noqa: E402
import class_file_rows  # noqa: E402

EXPECTED = HERE / "expected.tsv.gz"
INPUTS = HERE / "inputs.tsv"
KNOWN = HERE / "known.tsv"
RERECORD = "tests/class-oracle/run.sh --oracle"
STATES = ("both build", "refused here", "scalac rejects", "neither")


class Red(Exception):
    pass


def sha(value):
    return hashlib.sha256(json.dumps(pinned(value), sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def pinned(value):
    """An observation as a listed line binds it: whole, but for the source line a METHOD's code starts at (the
    `line` beside a method's `place` and `refs`), which the comparison does not read and another part may rightly
    move. A diagnostic's line is bound like the rest of it."""
    if isinstance(value, dict):
        method = "place" in value and "refs" in value
        return {k: pinned(v) for k, v in value.items() if not (method and k == "line")}
    if isinstance(value, list):
        return [pinned(v) for v in value]
    return value


def validate(cid, rec):
    """What a record claims about itself, read: a build is exit 0 with no error and its classes; a rejection a
    nonzero exit with a located error and no classes; a run only of a build."""
    b = rec.get("build")
    if not isinstance(b, dict) or not {"exit", "timed_out", "abnormal", "diagnostics"} <= set(b):
        return f"{cid}: the record's build is malformed"
    errors = [d for d in b["diagnostics"] if d.get("severity") == "error"]
    if b["abnormal"]:
        return f"{cid}: the record holds an abnormal build of scalac ({b['abnormal']})"
    if b["exit"] == 0 and (errors or not isinstance(rec.get("classes"), dict) or not rec["classes"]):
        return f"{cid}: the record claims a build with {'an error' if errors else 'no classes'}"
    if b["exit"] != 0 and (not errors or "classes" in rec or "run" in rec):
        return f"{cid}: the record claims a rejection {'with no located error' if not errors else 'with classes or a run'}"
    return None


def generate(table, chosen):
    for cid, files, _, _ in chosen:
        d = Path(table) / "cells" / cid
        for name, text in files.items():
            (d / name).parent.mkdir(parents=True, exist_ok=True)
            (d / name).write_text(text)


TOOLS = [REPO / "tests" / "support" / "class_file_rows.py", REPO / "tests" / "support" / "classdiff.py", HERE / "sides.py",
         REPO / "tests" / "lifted-members" / "Members.scala", REPO / "tests" / "lifted-members" / "scalac_side.py"]


def oracle_inputs():
    """The oracle the record is bound to: scalac's (tests/lifted-members/scalac_side.py ORACLE) and the digests of
    the tools that made the record from scalac's output (the reader, its parser, the sides, the pickle reader)."""
    tools = {str(p.relative_to(REPO)): hashlib.sha256(p.read_bytes()).hexdigest()[:16] for p in TOOLS}
    return {**sc.ORACLE, "tools": tools}


def record_text():
    return gzip.decompress(EXPECTED.read_bytes()).decode()


def load_record(text=None):
    """{cell: scalac's observation}; a malformed or doubled line is Red."""
    out = {}
    for n, line in enumerate((record_text() if text is None else text).splitlines(), 1):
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
        bad = validate(f[0], rec)
        if bad:
            raise Red(f"expected.tsv line {n}: {bad}")
        out[f[0]] = rec
    return out


def load_known(path):
    out, reds = {}, []
    for n, line in enumerate(Path(path).read_text().splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        f = line.split("\t")
        if len(f) < 5:
            reds.append(f"known.tsv line {n} is malformed")
            continue
        if (f[0], f[1]) in out:
            reds.append(f"known.tsv lists {f[0]} under {f[1]} twice")
        out[(f[0], f[1])] = (f[2], f[3])
    return out, reds


def observe_side(work, chosen, compiler, jobs):
    def one(cell):
        cid, files, main, origin = cell
        try:
            if origin == "separate":
                return cid, sides.separate(work, cid, files, population.SEPARATE[cid], compiler)
            return cid, sides.side(work, cid, files, main, compiler)
        except OSError as e:
            return cid, {"error": f"a tool cannot start: {e.filename or ''} ({e.strerror})"}
        except ValueError as e:
            return cid, {"error": f"the class-file reader cannot read a class: {e}"}
        except (sides.po.SessionLeft, class_file_rows.LinkerFailure) as e:
            return cid, {"error": str(e)}
    with ThreadPoolExecutor(max(1, jobs)) as ex:
        return dict(ex.map(one, chosen))


PIN = sides.PIN


def cell_differences(record, obs):
    """(state, [(mechanism, row)]): a cell that does not link has its state's own mechanism, from its observation."""
    st, rs = compare.rows(record, obs)
    if st == compare.UNLINKED:
        return st, [(compare.UNLINKED, r) for r in rs]
    return st, [(rules.mechanism(r, record, obs), r) for r in rs]





def judge(records, observations, known, held=lambda cid: True, lists=True):
    """The run's reds, each cell's state and its rows by rule. A cell `held` says the list holds is red where a
    difference has no line or a stale one; the others (the whole form's programs, held by the summary; master's
    side of two binaries) are red only by their faults, but for a program that does not link, which the list holds
    in every form where `lists` (master's side of two binaries is judged without a list). An abnormal build of the
    compiler observed is red by name for every cell, held or not, in every form and over any population (an abnormal
    build of scalac's reaches no judge: a record refuses it, a capture makes it `no oracle`)."""
    reds, states, details = [], {}, {}
    for cid in sorted(observations):
        if cid not in records:
            reds.append(f"{cid}: a cell with no record")
            continue
        obs = observations[cid]
        if "error" in obs:
            reds.append(f"{cid}: {obs['error']}")
            continue
        st, diffs = cell_differences(records[cid], obs)
        states[cid], details[cid] = st, diffs
        if st == "abnormal":
            side = "this compiler" if obs["build"]["abnormal"] else "scalac"
            why = obs["build"]["abnormal"] or records[cid]["build"]["abnormal"]
            diffs.append((f"abnormal: {why}", ("-", "-", "build", side, why)))
            if obs["build"]["abnormal"] or held(cid):
                reds.append(f"{cid}: abnormal: {why} (an abnormal build is never held by a listed line)")
        line = (sha(records[cid])[:16], sha(obs)[:16])
        for mech in sorted({m for m, _ in diffs}) if held(cid) or (lists and st == compare.UNLINKED) else ():
            listed = known.get((cid, mech))
            if mech.startswith("abnormal: "):
                continue
            elif listed is None:
                first = next(r for m, r in diffs if m == mech)
                reds.append(f"{cid}: differs by `{mech}` and is not listed ({show(first)[:200]})")
            elif listed != line:
                reds.append(f"{cid}: its `{mech}` line is stale (listed {listed}, observed {line})")
    for cid in sorted(set(records) - set(observations)):
        reds.append(f"{cid}: a cell of the record the run did not observe")
    for (cid, mech) in sorted(known):
        if not held(cid) and not (lists and mech == compare.UNLINKED):
            continue
        if cid not in records:
            reds.append(f"known.tsv lists {cid}, a cell the record lacks")
        elif cid in details and mech not in {m for m, _ in details[cid]}:
            reds.append(f"{cid}: listed under `{mech}`, which the run does not observe")
    return reds, states, details


def counted_abnormal_reds(counted, reds):
    """The run's exit is decided by its reds at `main`'s end, which every form reaches: a run that counts an abnormal
    build (`counted`, its last line's and master's) never exits 0. `judge` names each one, so this red fires only on a
    path it missed."""
    if counted and not reds:
        return [f"the run counts {counted} abnormal builds and no red: a run that counts an abnormal build never exits 0"]
    return []


def record_refusals(states, faults):
    """Why a whole run does not write the summary: its faults beside the cells' list, and each cell whose build ended
    abnormally (the summary keeps a state's count, which would hold such a build as a count)."""
    out = [f"the summary is not written: the run has {len(faults)} faults beside the cells' list"] if faults else []
    abnormal = sorted(c for c, s in states.items() if s == "abnormal")
    if abnormal:
        out.append(f"the summary is not written: {len(abnormal)} cells built abnormally: {' '.join(abnormal)}")
    return out


def show(row):
    cls, member, what, a, b = row
    return f"{cls} {member} {what}: scalac {compare.canonical(a)[:160]}, here {compare.canonical(b)[:160]}"


def write_list(path, records, observations, details, unlinked=None):
    with open(path, "w") as f:
        f.write("# cell\tmechanism\tscalac record sha256 (16)\tthis compiler's observation sha256 (16)\trows\t"
                "first row (for the reader)\n")
        for cid in sorted(details):
            by = Counter(m for m, _ in details[cid])
            for mech in sorted(by):
                first = next(r for m, r in details[cid] if m == mech)
                f.write(f"{cid}\t{mech}\t{sha(records[cid])[:16]}\t{sha(observations[cid])[:16]}\t{by[mech]}\t"
                        f"{show(first)[:300]}\n")
        for cid in sorted(unlinked or {}):
            a, b = sides.pin_line(unlinked[cid])
            f.write(f"{cid}\t{PIN}\t{a}\t{b}\t{len(unlinked[cid])}\t"
                    f"{'; '.join(class_file_rows.shown(x) for x in unlinked[cid])[:300]}\n")


def add_pickles(work, records, dirs, jobs, strict=True):
    """scalac's pickles of each built record read by the lifted members' reader (tests/lifted-members/Members.scala):
    the declarations its classes' pickles hold, which name a method's family (rules.py)."""
    built = [cid for cid in sorted(dirs) if records[cid]["build"]["exit"] == 0 and not records[cid]["build"]["abnormal"]]
    groups = [lifted_observe.tastys(dirs[cid]) for cid in built]
    pickles = lifted_observe.read_pickles_parallel(work, groups, jobs) if groups else []
    for cid, lines in zip(built, pickles):
        if isinstance(lines, lifted_observe.PickleError):
            if strict:
                raise Red(f"{cid}: the pickle reader cannot read scalac's pickles: {lines}")
            print(f"PICKLES UNREAD {cid}: the pickle reader cannot read scalac's pickles (its members' families are "
                  f"read without them): {str(lines)[:200]}")
            continue
        records[cid]["pickled"] = sorted(lines)


def population_scope(capture_dir, wf, pins, known):
    """What of the whole form's programs `wf` the capture's population holds (the module's doc): (inside, said,
    faults, named). `pins` sides.read_pins'; `known` the list's (cell, mechanism) keys but the pins'; `said` the
    lines that say the population, its last the population's words; `named` whether the capture names it."""
    cap = Path(capture_dir)
    try:
        stems = lifted_capture.read_population(cap)
    except ValueError as e:
        raise Red(str(e))
    said = []
    named = stems is not None
    if not named:
        stems = sorted(p.parent.name for p in cap.glob("*/status.json"))
        said.append(f"population: the capture names none (no {lifted_capture.POPULATION}: a capture made before it was "
                    f"written, or one that did not end); read as the {len(stems)} programs whose directory holds a status.json")
    faults = [f"the capture's population names {s}, whose directory is absent" for s in stems if not (cap / s).is_dir()]
    ids = {c[0] for c in wf}
    inside = {f"wf_{s}" for s in stems} & ids
    p = sorted(c for c in pins if c not in inside)
    lines = [k for k in known if k[0].startswith("wf_") and k[0] not in inside]
    unjudged = (f"outside it and not judged: {len(p)} pins ({' '.join(p) or 'none'}), {len(lines)} listed lines of "
                f"{len({k[0] for k in lines})} programs")
    if inside != ids:
        said.append(f"population: partial, {len(inside)} of {len(ids)} whole-form programs; {unjudged}")
    else:
        said.append(f"population: whole, {len(ids)} programs" + (f"; {unjudged}" if p or lines else ""))
    return inside, said, faults, named


def binding_pins(pins, inside):
    """The pins that bind: those of the programs in the capture's population."""
    return {c: v for c, v in pins.items() if c in inside}


def binding_lines(known, ids, elsewhere):
    """The list's lines (but the pins) that bind in a run of the cells `ids`: a cell's of the run; a line of a
    whole-form program or of a cell observed `elsewhere` (the whole form) only where the run observes it."""
    return {k: v for k, v in known.items() if k[1] != PIN and
            (k[0] in ids or not (k[0].startswith("wf_") or k[0] in elsewhere))}


def record_population_refusal(named, inside, wf):
    """Why `--record` does not write the summary from this capture's population, or None: the summary is the whole
    form's, made from a capture that names its population and holds every program."""
    if not named:
        return (f"--record needs a capture that names its population ({lifted_capture.POPULATION}, written by "
                f"tests/lifted-members/capture.py when its run ends): capture again over tests/cases")
    if len(inside) < len(wf):
        return (f"--record writes the summary of the whole population, and this capture's is partial: {len(inside)} of "
                f"{len(wf)} whole-form programs (a partial population is judged without --record)")
    return None


def capture_records(capture_dir, chosen, work, jobs, cases=REPO / "tests" / "cases"):
    """scalac's side of the whole form's programs from a capture: ({cell: observation}, stale). A program the
    capture lacks, or whose scalac run ended abnormally there, is `no oracle`; one whose capture's binding does not
    hold for the program as it stands (its source bytes, scalac's identity, its options: tests/lifted-members/
    capture.py) is STALE, a fault of the run, and its classes are not read. A program whose scalac class does not
    link is `no oracle` too, with its classes in `unlinked` {cell: faults} for its pin."""
    cap = Path(capture_dir)
    stale = []

    def one(cell):
        cid, files, main, _ = cell
        st = cap / cid[3:] / "status.json"
        if not st.exists():
            return cid, None
        status = lifted_capture.read_status(st)
        name = next(iter(files))
        faults = lifted_capture.binding_faults(status, (Path(cases) / name).read_bytes())
        if faults:
            return cid, f"{cid}: the capture's binding does not hold ({', '.join(faults)}): capture it again"
        text = status["stderr"].replace(str(Path(cases).resolve()) + "/", "$CELL/src/")
        build = {"exit": status["exit"], "timed_out": status["timed_out"], "stderr": ""}
        build["abnormal"] = "timed out" if status["timed_out"] else (None if status["exit"] in (0, 1) else f"exit {status['exit']}")
        build["diagnostics"] = [] if build["abnormal"] else sides.diagnostics(text, None, {})
        errors = [d for d in build["diagnostics"] if d["severity"] == "error"]
        if not build["abnormal"] and (status["exit"] == 0) == bool(errors):
            build["abnormal"] = "an error with exit 0" if errors else f"exit {status['exit']} with no located error"
        rec = {"build": build}
        if build["abnormal"]:
            return cid, None
        if status["exit"] == 0:
            try:
                rec["classes"] = sides.classes(cap / cid[3:] / "classes")
            except class_file_rows.Unlinked as e:
                print(f"NO ORACLE {cid}: a class of scalac's does not link: {str(e)[:300]}")
                return cid, ("unlinked", e.faults)
            except ValueError as e:
                print(f"NO ORACLE {cid}: the one reader cannot read scalac's class files: {e}")
                return cid, None
        return cid, rec
    out, unlinked = {}, {}
    with ThreadPoolExecutor(max(1, jobs)) as ex:
        for cid, got in ex.map(one, chosen):
            if isinstance(got, str):
                stale.append(got)
            elif isinstance(got, tuple):
                unlinked[cid] = got[1]
            elif got is not None:
                out[cid] = got
    add_pickles(work, out, {cid: cap / cid[3:] / "classes" for cid in out}, jobs, strict=False)
    return out, stale, unlinked


def oracle(jobs):
    work = REPO / "out" / "class-oracle" / "oracle"
    work.mkdir(parents=True, exist_ok=True)
    chosen = population.cells(whole=False, scalac_legs=True)
    table = work / "table"
    generate(table, chosen)
    wrong = inputs.compiler_faults(sc.ORACLE, ":".join(sc.SC), sc.SL, run=sc.scalac_version)
    if wrong:
        raise Red("the oracle: " + "; ".join(wrong))
    records = observe_side(work / "obs", chosen, "scalac", jobs)
    bad = [f"{c}: {r.get('error') or r['build']['abnormal'] or 'a class does not link: ' + str(r['unlinked'])[:200]}"
           for c, r in records.items() if "error" in r or r["build"]["abnormal"] or r.get("unlinked")]
    if bad:
        raise Red("scalac's side failed: " + "; ".join(bad[:5]))
    add_pickles(work, records, {cid: work / "obs" / cid / "sc" for cid in records}, jobs)
    text = "# scalac 3.8.4's observation of each cell (run.py --oracle): `<cell>\\t<observation>`\n" + \
        "".join(f"{cid}\t{json.dumps(records[cid], sort_keys=True)}\n" for cid in sorted(records))
    staged = str(EXPECTED) + ".text"
    inputs.write_staged(staged, text, str(INPUTS), str(table), oracle_inputs())
    EXPECTED.write_bytes(gzip.compress(Path(staged).read_bytes(), mtime=0))
    os.remove(staged)
    print(f"class-oracle oracle: {len(records)} cells recorded")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--whole", action="store_true")
    ap.add_argument("--capture")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--no-self-test", action="store_true")
    ap.add_argument("--list")
    ap.add_argument("--rows", help="every differing row of the run written to this file, a JSON line each")
    ap.add_argument("--count", action="store_true")
    ap.add_argument("--master", help="with --count: master's binary for the count; alone: the two-binary mode")
    ap.add_argument("--claims", action="append", default=[], help="a rule the head claims to turn (repeatable)")
    ap.add_argument("--record", action="store_true", help="with --whole: whole-summary.tsv written from this run")
    ap.add_argument("--oracle", action="store_true")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--work", default=os.environ.get("CO_WORK", "out/class-oracle/run"))
    a = ap.parse_args()
    if a.oracle:
        oracle(a.jobs)
        return
    two = bool(a.master) and not a.count
    if a.claims and not two:
        raise Red("--claims needs --master (the two-binary mode)")
    if a.record and (not a.whole or two):
        raise Red("--record writes the whole form's summary: it needs --whole and one binary")
    started = time.time()
    teq = os.environ.get("TEQ", "target/release/teq")
    work = Path(a.work).resolve()
    work.mkdir(parents=True, exist_ok=True)
    records = load_record()
    if not a.no_self_test:
        import plants
        ok, last = plants.run_all(teq, work / "selftest", records)
        print(last)
        if not ok:
            print("class-oracle: RED the self-test")
            sys.exit(2)
        if a.self_test:
            return
    chosen = population.cells(whole=a.whole)
    table = work / "table"
    generate(table, population.cells(whole=False, scalac_legs=True))
    stale = inputs.faults(INPUTS.read_text() if INPUTS.exists() else "", record_text(), str(table), oracle_inputs())
    if stale:
        for s in stale:
            print(f"STALE RECORD: {s}; record again: {RERECORD}")
        print(f"class-oracle: RED the record's binding ({len(stale)})")
        sys.exit(2)
    no_oracle = 0
    stale_capture, unlinked_sc = [], {}
    outside, inside, said, pfaults = set(), set(), [], []
    if a.whole:
        if not a.capture:
            raise Red("--whole needs --capture DIR (tests/lifted-members/capture.py's directory)")
        wf = [c for c in chosen if c[3] == "whole"]
        inside, said, pfaults, named = population_scope(a.capture, wf, sides.read_pins(KNOWN),
                                                        {k for k in load_known(KNOWN)[0] if k[1] != PIN})
        refusal = record_population_refusal(named, inside, wf) if a.record else None
        if refusal:
            raise Red(refusal)
        outside = {c[0] for c in wf} - inside
        wf = [c for c in wf if c[0] in inside]
        got, stale_capture, unlinked_sc = capture_records(a.capture, wf, work, a.jobs)
        no_oracle = len(wf) - len(got) - len(stale_capture)
        records.update(got)
        chosen = [c for c in chosen if c[3] != "whole" or c[0] in got]
    known, kreds = load_known(KNOWN)
    ids = {c[0] for c in chosen}
    elsewhere = {c[0] for c in population.cells(whole=False, scalac_legs=True)} - ids
    pins = binding_pins(sides.read_pins(KNOWN), inside) if a.whole else {}
    known = binding_lines(known, ids, elsewhere)
    held = lambda cid: not cid.startswith("wf_")  # noqa: E731
    observations = observe_side(work / "obs", chosen, teq, a.jobs)
    mine = {c: records[c] for c in ids if c in records}
    reds, states, details = judge(mine, observations, known, held)
    if not a.whole:
        reds = [r for r in reds if not r.startswith("wf_")]
    kreds += (sides.pin_faults(unlinked_sc, pins) + pfaults) if a.whole else []
    reds = kreds + [f"STALE CAPTURE {s}" for s in stale_capture] + reds
    if a.list:
        write_list(a.list, records, observations,
                   {c: d for c, d in details.items() if held(c) or states.get(c) == compare.UNLINKED}, unlinked_sc)
        print(f"class-oracle: the list written to {a.list}")
    if a.rows:
        with open(a.rows, "w") as f:
            for cid in sorted(details):
                for m, r in details[cid]:
                    f.write(json.dumps([cid, states[cid], m, *r]) + "\n")
    by_state = Counter(states.values())
    jb = sum(1 for c, s in states.items() if s == "scalac rejects")
    mechs = Counter(m for ds in details.values() for m, _ in ds)
    cells_by_mech = Counter(m for ds in details.values() for m in {m for m, _ in ds})
    print("rows by mechanism: " + json.dumps(dict(mechs.most_common())))
    print("cells by mechanism: " + json.dumps(dict(cells_by_mech.most_common())))
    for cid, ds in sorted(details.items()):
        for m, r in ds:
            if m == rules.NOT_EXPLAINED:
                print(f"NOT EXPLAINED {cid}: {show(r)[:300]}")
    for cid, s in sorted(states.items()):
        if s == compare.UNRECORDED:
            print(f"REFUSED WITH NO RECORD {cid}: {observations[cid]['build']['refusal']}")
    runs = [cid for cid, ds in details.items() if any(r[2] == "run" for _, r in ds)]
    print(f"runs differing: {len(runs)} {' '.join(sorted(runs))}")
    if a.count:
        master = a.master or teq
        mobs = observations if Path(master).resolve() == Path(teq).resolve() else observe_side(work / "master", chosen, master, a.jobs)
        _, _, mdet = judge(mine, mobs, {})
        print(f"count: list lines {len(known)}, unequal on master {sum(1 for c in mdet if mdet[c])}, "
              f"right on master and not on the head {sum(1 for c in mdet if not mdet[c] and details.get(c))}")
    summary_states = {**states, **{f"no oracle {n}": "no oracle" for n in range(no_oracle)}}
    tail = ""
    if two:
        mobs = observe_side(work / "master", chosen, a.master, a.jobs)
        mreds, mstates, mdetails = judge(mine, mobs, {}, lambda cid: False, lists=False)
        reds += [f"master: {r}" for r in mreds]
        moves, faults = moved.moved(mstates, mdetails, states, details, mobs, observations, mine)
        for kind, k, rs, va, vb in moves:
            print(f"MOVED {kind} {k[0]} {k[1]} {k[2]} {k[3]}: rule {' / '.join(rs)}; master "
                  f"{(va[1] + ' / ' + va[2])[:200] if va else 'equal'}; head {(vb[1] + ' / ' + vb[2])[:200] if vb else 'equal'}")
        reds += faults + moved.judge_moves(moves, a.claims, mdetails, details)
        kinds = Counter(m[0] for m in moves)
        by_rule = Counter(r for m in moves for r in m[2])
        print("moved by rule: " + json.dumps(dict(by_rule.most_common())))
        summary_states = {**mstates, **{f"no oracle {n}": "no oracle" for n in range(no_oracle)}}
        tail = (f"; two binaries: moved {len(moves)} (turned {kinds['turned']}, broken {kinds['broken']}, changed "
                f"{kinds['changed']}, state {kinds['state']}), claims {len(a.claims)}")
        details_for_summary = mdetails
    else:
        details_for_summary = details
    if a.whole:
        bound = moved.binding(chosen, records, pinned)
        summ = moved.summary(summary_states, details_for_summary)
        faults = [r for r in reds if r.startswith("wf_")] + kreds + stale_capture + \
            [f"{c}: {o['error']}" for c, o in sorted(observations.items()) if "error" in o]
        refusals = record_refusals(summary_states, faults) if a.record else []
        if refusals:
            reds += refusals
        elif a.record:
            moved.SUMMARY.write_text(moved.render(bound, summ))
            print(f"class-oracle: the whole form's summary written to {moved.SUMMARY.relative_to(REPO)}")
        elif outside:
            tail += f"; {'master' + chr(39) + 's ' if two else ''}summary not compared (a partial population)"
        else:
            sreds = moved.compare_summary(moved.SUMMARY.read_text() if moved.SUMMARY.exists() else "", bound, summ)
            reds += sreds
            tail += f"; {'master' + chr(39) + 's ' if two else ''}summary {'equal to the record' if not sreds else 'NOT the record'}"
        tail += f"; {said[-1]}"
    reds += counted_abnormal_reds(by_state["abnormal"] + (Counter(mstates.values())["abnormal"] if two else 0), reds)
    for r in reds:
        print(f"RED {r}")
    for line in said:
        print(line)
    differing = sum(len(ds) for ds in details.values())
    unexplained = mechs.get(rules.NOT_EXPLAINED, 0)
    print(f"class-oracle: cells {len(states)} (whole-form programs {sum(1 for c in states if c.startswith('wf_'))}, "
          f"no oracle {no_oracle}); states: both build {by_state['both build']}, refused here {by_state['refused here']}, "
          f"refused with no record {by_state[compare.UNRECORDED]}, "
          f"scalac rejects {by_state['scalac rejects'] + by_state['neither']} (built here {jb}), neither {by_state['neither']}, "
          f"abnormal {by_state['abnormal']}; differing rows {differing}, held by rule {differing - unexplained}, "
          f"not explained {unexplained}{tail}; {time.time() - started:.0f} s; {'RED ' + str(len(reds)) if reds else 'green'}")
    sys.exit(2 if reds else 0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Red as e:
        print(f"class-oracle: RED {e}")
        sys.exit(2)
    except BaseException:
        traceback.print_exc()
        print("class-oracle: RED the run ended by an exception")
        sys.exit(2)
