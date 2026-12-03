"""Writes tests/match-reducer/BASELINE.md from the files under probe/master/, each written by the command BASELINE.md
names beside it: every number in BASELINE.md is read here from those files, none typed.

Usage (from the repository root): python3 tests/match-reducer/probe/baseline_md.py [--check]
With --check, BASELINE.md must equal what it writes. Fails aloud on a missing file.
"""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE / "master"
OUT = HERE.parent / "BASELINE.md"


def need(p):
    if not p.is_file():
        raise SystemExit(f"baseline: {p.relative_to(HERE.parents[2])}: no such file")
    return p.read_text()


def counters():
    rows = []
    for p in sorted((DATA / "counters").glob("*.txt")):
        lines = need(p).strip().split("\n")
        m = re.match(r"input (\S+) exit (\d+) seconds (\d+)", lines[0])
        if not m:
            raise SystemExit(f"baseline: {p.name}: no input line")
        c = next((l[len("teq match counters: "):] for l in lines[1:] if l.startswith("teq match counters: ")), None)
        if c is None:
            raise SystemExit(f"baseline: {p.name}: no counters line")
        rows.append((m.group(1), m.group(2), m.group(3), c))
    order = ["depth_1", "gview_1", "core-only", "realistic-api", "realistic-frontend"]
    rows.sort(key=lambda r: (order.index(r[0]) if r[0] in order else len(order), r[0]))
    return rows


def instr():
    out = {}
    for line in need(DATA / "instr.txt").strip().split("\n"):
        m = re.match(r"(\S+) (\S+) (\S+) (\d+) (\d+) exit (\d+) seconds (\d+)$", line)
        if not m:
            raise SystemExit(f"baseline: instr.txt: cannot read `{line}`")
        label, prog, version, refs = m.group(1), m.group(2), m.group(3), int(m.group(4))
        out.setdefault(prog, {})[label] = (refs, version, int(m.group(6)), int(m.group(7)))
    return out


DEEP_STACK = 1 << 30  # src/alloc.rs DEEP_STACK: the compiler's and the typer's thread stacks


def ladder_time(passed):
    """The seconds of the two largest N, as the lines give them."""
    two = sorted(passed)[-2:]
    if len(two) < 2:
        return ""
    return (f"; its seconds went from {two[0][3]} at N = {two[0][0]:,} to {two[1][3]} at N = {two[1][0]:,} (the ladder's "
            f"last doubling)")


def stack_reading(stack):
    """What stack.txt's lines give: the largest N checked on the compiler's own stacks, where a small stack dies, the
    check at four times its size, and the number for the typer's own stack at the same bytes a level."""
    runs = []
    for l in stack:
        m = re.match(r"Down(\d+) stack (\S+) exit (\d+) seconds (\d+)", l)
        if m:
            runs.append((int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4))))
    own = [r for r in runs if r[1] == "own"]
    if not own:
        raise SystemExit("baseline: stack.txt: no Down line on the compiler's own stacks")
    passed = [r for r in own if r[2] in (0, 1)]
    died = [r for r in own if r[2] not in (0, 1)]
    out = [f"\nRead from these lines. On the compiler's own stacks ({DEEP_STACK:,} bytes, src/alloc.rs DEEP_STACK) every "
           f"`Down[N]` up to N = {max(r[0] for r in passed):,} ended with an exit of 0 or 1"
           + (f", and N = {died[0][0]:,} died with exit {died[0][2]}" if died else "") + ladder_time(passed) + ".\n"]
    m = next((re.match(r"small stack (\d+): Down\[(\d+)\] passes, Down\[(\d+)\] dies", l) for l in stack
              if l.startswith("small stack ")), None)
    if m:
        small, lo, hi = int(m.group(1)), int(m.group(2)), int(m.group(3))
        death = [r for r in runs if r[1] == str(small) and r[0] == hi]
        how = next((l.split(" last: ", 1)[1] for l in stack if l.startswith(f"Down{hi} stack {small} ")), "")
        four = [r for r in runs if r[1] == str(small * 4)]
        out.append(f"On stacks of {small:,} bytes `Down[{lo:,}]` passes and `Down[{hi:,}]` dies"
                   + (f" (exit {death[0][2]}: `{how}`: the process aborts, nothing is reported and no state is restored)"
                      if death else "")
                   + f": {small // hi:,} to {small // lo:,} bytes a level of this reduction. ")
        if four:
            out.append("On stacks four times that size: " + "; ".join(
                f"`Down[{r[0]:,}]` exit {r[2]}" for r in four) + ". ")
        out.append(f"At the same bytes a level the typer's own stack holds `Down[N]` to about N = "
                   f"{lo * (DEEP_STACK // small):,} to {hi * (DEEP_STACK // small):,}: the depth at which this compiler's "
                   f"typer stack gives out on this reduction, where scalac reports RecursionOverflow with its state "
                   f"restored (Types 5326-5332, TypeErrors 88-149; this suite's `down_520` and `recursive` record it).\n")
    return "".join(out)


def main():
    check = "--check" in sys.argv[1:]
    t = ["# The match reducer's baseline: master's numbers before the port\n",
         "Every number below is read by `probe/baseline_md.py` from the files of `probe/master/`, each written by the command "
         "named beside it. None is a port's: these are master's (273a831a5), the baseline the port is paired against "
         "(the design's finding 6). Measured on one machine, a shared x86-64 Linux build host of 16 cores, the same one "
         "as the earlier set at db20974a83: the seconds compare only with numbers taken on that machine under its "
         "load; the instructions and counters are the binary's.\n"]
    t.append("## The gate's five instruction programs: master against itself\n")
    t.append("`bench/instr-compare.sh`'s protocol, one side a command (the whole does not fit six minutes): the constraint "
             "suite's `tests/constraint/census/instr-side.sh <binary> <program> <log>` (one warming check at one worker, then "
             "cachegrind's instruction references of one check, a jar cache per binary and program), master's binary built in "
             "the measuring worktree, measured twice (A, B): `instr.txt`.\n")
    ins = instr()
    t.append("| program | master A | master B | B against A | A seconds, exit | B seconds, exit |\n|---|---:|---:|---:|---|---|\n")
    for prog in ["depth_1", "gview_1", "core-only", "realistic-api", "realistic-frontend"]:
        a, b = ins[prog]["masterA"], ins[prog]["masterB"]
        t.append(f"| {prog} | {a[0]:,} | {b[0]:,} | {100.0 * (b[0] - a[0]) / a[0]:+.4f}% | {a[3]} s, {a[2]} | "
                 f"{b[3]} s, {b[2]} |\n")
    versions = sorted({v[1] for p in ins.values() for v in p.values()})
    t.append(f"\nThe binary: `{', '.join(versions)}`, built at its commit.\n")
    t.append("\n## The counters (a probe, never landed)\n")
    t.append("`probe/counters.patch` (README.md, \"The probe\"); `probe/probe.sh <a new dir>` builds the probe, "
             "`probe/counters.sh <probe> <out dir>` checks each input once at one worker with `TEQ_MATCH_COUNTERS=1`: the gate's "
             "five programs, `bench/features.py`'s `mt` and `mtd` at 1, 4 and 16 (`bench/programs.sh`'s `mt_k`, `mtd_k`), the "
             "board's match-type cases of the design read's measurement plan (dotty's tests, `board-*`) and this suite's "
             "probes (`case-*`). Each count is master's mechanism as it is:\n")
    t.append("- `requests`: `reduce_match` calls; `cache hits`; `computed`: the reductions run, by why the cache was not read "
             "(`initial`: cacheable and absent; `open variables`, `gadt`, `recording a trace`: not cacheable); the context "
             "footprint: none in teq (its cache key is the match type alone, where dotty's validity reads the footprint, "
             "Types 5261-5310);\n"
             "- `recursion reports`: the stack or cap refusals (`MAX_DEPTH`, a match type met again); `deepest nesting`: the "
             "most reductions and disjointness queries one thread was inside at once, and the stack below the outermost "
             "of them at that point (teq's reduction of a reduction's result runs outside `reduce_match`, so a chain such "
             "as `Down[N]` nests two deep here: the stack's number below measures it otherwise);\n"
             "- `snapshots` and their `undo entries`: the reducer's own (each case tried; the trace's note apart);\n"
             "- `alias expansions` (computed: the memo's misses), `normalize visits` (irreducible ones skipped), `head reductions`;\n"
             "- `disjointness queries` (`provably_disjoint`), the `pairs` they visit (`disjoint_at`), the depth cap and the "
             "pending pairs met, the boundary's steps and its cap, the common-base queries and the bases compared, the "
             "field queries (`param_is_field`) and the member bounds read;\n"
             "- `allocations`: those made while a reduction or a disjointness query is on the thread (the allocator's hook), "
             "and the process's peak RSS (`VmHWM`).\n")
    t.append("\n| input | exit | seconds | counters |\n|---|---|---:|---|\n")
    for name, code, secs, c in counters():
        t.append(f"| {name} | {code} | {secs} | {c} |\n")
    # the lines stack.sh printed (bash's own note of an aborted check, on the same stream, left out)
    stack = [l for l in need(DATA / "stack.txt").strip().split("\n") if re.match(r"(Down|small stack|Loop)", l)]
    t.append("\n## The stack's number (the design's finding 3)\n")
    t.append("`probe/stack.sh <probe> <out dir>`: `Down[N]` (the read's `down_520` with N) checked at one worker with the "
             "reduction's nesting cap raised past N (`TEQ_MATCH_MAX_DEPTH`) and the disjointness caps lifted "
             "(`TEQ_MATCH_DISJOINT_CAPS=off`), N doubling until a check ends otherwise than with an exit of 0 or 1; then "
             "`Loop[String]` (the read's `recursive`). Each line as `stack.txt` holds it:\n\n```\n")
    t.append("\n".join(stack) + "\n```\n")
    t.append(stack_reading(stack))
    t.append("\nWhat the dying check printed on stderr (`death-stderr.txt`, the first small-stack N that died, its blank "
             "lines left out):\n\n```\n" + need(DATA / "death-stderr.txt").strip() + "\n```\n")
    t.append("\n`Loop[String]` on the compiler's own stacks with the caps raised (`loop-stderr.txt`, its stderr whole, the "
             "directory of its file left out): teq reports its own recursion where the reduction meets the same match "
             "type again on its stack (src/typer/matchtypes.rs 334, `report_match_recursion` 470), whatever the caps, "
             "then the mismatch; scalac's answer is this suite's `recursive`:\n\n```\n"
             + need(DATA / "loop-stderr.txt").rstrip() + "\n```\n")
    t.append("\n## The counters move no product\n")
    pp = need(DATA / "probe-products.txt").strip().split("\n")
    t.append("Every tests/cases program and tests/tasty/src source checked with `--products` by master and by the probe "
             "with `TEQ_MATCH_COUNTERS=1`, at one worker, the products compared byte for byte (`lean-products.sh`'s "
             "comparison; `probe-products.txt`, its count of each outcome):\n\n```\n" + "\n".join(pp) + "\n```\n")
    t.append("\n" + need(DATA / "projects.md"))
    text = "".join(t)
    if check:
        if not OUT.is_file() or OUT.read_text() != text:
            print("baseline: BASELINE.md is not what baseline_md.py writes")
            return 1
        print("baseline: BASELINE.md as written")
        return 0
    OUT.write_text(text)
    print(f"baseline: BASELINE.md written ({len(counters())} inputs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
