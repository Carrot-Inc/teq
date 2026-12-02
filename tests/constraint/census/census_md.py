"""census_md.py: writes tests/constraint/CENSUS.md from the recorded runs under tests/constraint/census/master/ (each
number read from its file here): instr.txt (bench/instr-compare.sh's sides), callgrind-calls.txt, counters/*.txt and
sites.tsv."""
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
M = HERE / "master"
READ = {"depth_1": 299607363, "gview_1": 605714064, "core-only": 2466127435, "realistic-api": 5801713327,
        "realistic-frontend": 12286974945}
GATE = ["depth_1", "gview_1", "core-only", "realistic-api", "realistic-frontend"]
STRESS = ["giv_4", "gcx_64", "lam_16", "given_open_variable_joins", "singleton_union_wide"]
o = []
w = o.append
w("# The constraint programme's measurement census (master 1338326ca)")
w("")
w("Every number below is read by `census/census_md.py` from the files of `census/master/`, each written by the command "
  "named beside it. No number here is a port's: these are master's, the baseline the programme's units are held to.")
w("")
w("## The gate's five instruction programs: master against itself")
w("")
w("`bench/instr-compare.sh`'s protocol (tests/gate.sh names the five programs), one side a command because the whole "
  "does not fit six minutes: `census/instr-side.sh <binary> <program> <log>` (one plain warming check at one worker, "
  "then cachegrind's instruction references of one check, a jar cache per binary and program). Master's binary built "
  "in the measuring worktree (`teq 0.1.11 1338326cab`), measured twice (A, B); the read's master count beside them.")
w("")
rows = {}
for line in (M / "instr.txt").read_text().splitlines():
    f = line.split()
    if len(f) >= 7 and f[-2] == "exit":
        label, prog, version, count, secs, code = f[0], f[1], f[2], f[3], f[4], f[-1]
        rows.setdefault(prog, {})[label] = (int(count) if count.isdigit() else None, secs, code)
w("| program | master A | master B | B against A | the read's master | A against the read's |")
w("|---|---:|---:|---:|---:|---:|")
for p in GATE:
    a = rows.get(p, {}).get("masterA", (None, "", ""))[0]
    b = rows.get(p, {}).get("masterB", (None, "", ""))[0]
    ab = f"{(b - a) / a * 100:+.4f}%" if a and b else "-"
    ar = f"{(a - READ[p]) / READ[p] * 100:+.4f}%" if a else "-"
    w(f"| {p} | {a:,} | {b:,} | {ab} | {READ[p]:,} | {ar} |" if a and b else f"| {p} | {a} | {b} | {ab} | {READ[p]:,} | {ar} |")
w("")
w("Each side's seconds and exit: " + "; ".join(f"{p} {l} {v[1]} s exit {v[2]}" for p in GATE
                                              for l, v in sorted(rows.get(p, {}).items())) + ".")
w("")
w("## The subtype-to-bound-addition calls (core-only, callgrind)")
w("")
w("`valgrind --tool=callgrind` over one check of core-only at one worker (the jar cache warmed), read by "
  "`census/callgrind_calls.py <profile>`: every call from `Worker::is_sub` (its recursion suffixes included) into "
  "`add_lower` and `add_upper`. The read counted 46,003 (22,437 + 8,977 + 14,589); the same reader gives 46,003 on "
  "the read's own profile.")
w("")
w("```")
w((M / "callgrind-calls.txt").read_text().rstrip())
w("```")
w("")
calls = re.search(r"total subtype-to-bound-addition calls: (\d+)", (M / "callgrind-calls.txt").read_text())
core = rows.get("core-only", {}).get("masterA", (None,))[0]
if calls and core:
    n = int(calls.group(1))
    w(f"0.5% of core-only's {core:,} instructions over {n:,} counted calls is {core * 0.005 / n:.1f} instructions per "
      "call: the programme's allowance (section 3(iii)), dotty's own short circuits priced in by the two counts below.")
    w("")
w("## The counters (a probe, never landed)")
w("")
w("The counters are a patch kept in the tree as the census's own tool, `tests/constraint/census/counters.patch`: "
  "process-wide atomics in a module of their own (the trail's frozen depth a thread-local), printed on stderr at exit "
  "with `TEQ_CONSTRAINT_COUNTERS=1`; unset, one relaxed load. It is measuring code and never lands. "
  "`tests/constraint/census/probe.sh <a new dir>` makes a worktree of the checkout's HEAD, applies the patch (failing "
  "aloud, with git's message, where it no longer applies) and builds the probe; `tests/constraint/census/counters.sh "
  "<probe teq> <out dir>` then checks each input once at one worker, writes its counters and its call sites, and classes "
  "the sites by `ledger/state-calls.tsv` (`census/sites.py`, a probe's line taken back to the checkout's through the "
  "patch's hunks).")
w("")
w("What each counts: `vars` every variable made (`fresh_var`); `bounds` every call of `add_upper` and `add_lower` "
  "(a variable's lower bound that is a variable delegates to `add_upper`, counted once there); `ordering links` the "
  "bounds that are variables; `snapshots`, `rollbacks` the call lines of `snapshot` and `rollback` (`rollback_to` "
  "counts every undo, `rollback`'s included); `set_asides`, `restores` the attempts' (state.rs); `largest trail` the "
  "trail's length at its deepest snapshot or undo; `gadt entries` every GADT fact pushed; and the two pricing counts: "
  "`right-var comparisons` every comparison with a variable on the right (dotty's `compareTypeParamRef` on the right, "
  "TC 628-640), those under `frozen_sub` apart (dotty short-circuits a frozen state; teq has no `assumedTrue`, so none "
  "is short-circuited by it), and `unions met with an open variable` every union on the right met with a variable on "
  "either side, those whose first success changed the constraint apart (where dotty's `either` tries the second "
  "alternative, TC 2053).")
w("")
w("| input | exit | seconds | counters |")
w("|---|---|---:|---|")
for p in GATE + STRESS:
    f = M / "counters" / f"{p}.txt"
    t = f.read_text() if f.exists() else ""
    h = re.search(r"^input \S+ exit (\d+) seconds (\d+)", t, re.M)
    c = re.search(r"^teq constraint counters: (.*)$", t, re.M)
    w(f"| {p} | {h.group(1) if h else '-'} | {h.group(2) if h else '-'} | {c.group(1) if c else 'none'} |")
w("")
pp = M / "probe-products.txt"
if pp.exists():
    counts = {}
    for line in pp.read_text().splitlines():
        if line.strip():
            counts[line.split()[0]] = counts.get(line.split()[0], 0) + 1
    w("The counters move no product: every tests/cases program and tests/tasty/src source checked with `--products` "
      "by master and by the probe with `TEQ_CONSTRAINT_COUNTERS=1` at one worker, the products compared byte for byte "
      "(`lean-products.sh`'s comparison; `census/master/probe-products.txt`, a line per program): "
      + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ".")
    w("")
w("The call lines of the four state operations, by the class `ledger/classify.py` gives each line (`census/master/sites.tsv`):")
w("")
w("| input | snapshot | rollback | set_aside | restore |")
w("|---|---|---|---|---|")
for line in (M / "sites.tsv").read_text().splitlines()[1:]:
    f = line.split("\t")
    if len(f) == 6:
        w(f"| {f[0]} | {f[2]} | {f[3]} | {f[4]} | {f[5]} |")
w("")
(HERE.parent / "CENSUS.md").write_text("\n".join(o) + "\n")
print(f"CENSUS.md: {len(o)} lines")
