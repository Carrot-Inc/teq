# The judge of tests/watch-memory.sh: a session's line of the driver against its budget.
#
#   judge.py lines <file>    judges the lines of a run, or records them as budgets (RECORD)
#   judge.py accepts <session> <edits>
#                            whether a session of that many edits can be judged: it has to have
#                            the edits its budget was recorded at, whose memory at the end the
#                            budget holds, or two hundred and more, whose memory at the end is
#                            held against the memory after the hundredth; a peak row, none. Exits
#                            2 for a session whose budget is another platform's alone (`only`),
#                            which is not run here, and says so
#   judge.py baseline <session>
#                            the session a peak row's ceiling is a ratio of, if any
#   judge.py failing <file>  the sessions of a run's lines whose memory fails their budgets, one a
#                            line with its first failure: which of them to run again (not one that
#                            has no row to be held to, which a run again would not give it)
#   judge.py placements <file>
#                            the two-placements plant: the lines of one binary's session run from
#                            two filesystems, each's larger end within PLACEMENT_BOUND_MB of the
#                            other's in their metric, which the resident size, the binary's own
#                            file pages counted in, is not; both differences printed
#   judge.py recording begin|raise <mark> <session>...
#                            `begin` leaves a recording's mark (a RECORD=1 run's), `raise` says
#                            why a RECORD=max of those sessions may not raise their rows, exit 1
#   judge.py self-test       judges made-up lines and records made-up budgets, which says
#                            whether the judge can fail and the recording keeps what it does not
#                            record
#
# A session's budget is a row `<platform> <session> edits <n> growth_kb_per_edit <kb>
# memory_end_mb <mb> metric <m>`, the retained side, in the metric its line names (the driver's
# header: `Anonymous+SharedWritable+Swap` on Linux, `phys_footprint` on macOS); a line in another metric, or a row
# that names none, is not judged against it but fails, since a budget holds its numbers in one unit.
# A peak row holds a fresh process's full build: `<platform> <session> metric <the platform's peak>
# [placement <type>] ceiling_mb <mb> because <why>`, or `... ceiling_ratio <r> of <baseline session>
# because <why>`, the peak at most `r` times the baseline's in the same run. A peak in a metric that
# counts the binary's own file pages (`VmHWM`, Linux's: they follow the filesystem the binary is on,
# a tmpfs's counted whole) is held to a row of the placement it runs from, the filesystem's type the
# driver reads (`placement`): its ceiling in MB stands once for each placement recorded, the judge
# reading the row of the binary's own (PLACEMENT), and a ratio row is held to its baseline's row of
# that placement. A line from a placement with no row, or against a row that names none, is not
# judged but fails, naming the placements that have one, as one of another metric does, and
# `accepts` refuses such a session before it starts, exit 3, the suite's other sessions running; so
# every machine is judged against a record made where it runs. macOS's footprint counts no clean file
# page: its rows name no placement. What a recording measured stands apart from the ceilings, as
# `observed <platform> <session> metric <m> peak_mb <mb> [ratio <r> of <baseline>] [placement
# <type>] recorded <date>`, read by no judgement, which in `VmHWM` says it carries the binary's
# file pages. A recording rewrites the rows of the sessions it ran, a peak's ceiling the one of its
# placement, and keeps every other; under RECORD=max it raises a session's row to the run's growth
# and memory at the end where they are larger, and a peak's own ceiling in MB, of its metric and
# placement, to the run's peak with the tolerance where that is larger, leaving a ratio row as it
# is, so that several runs record their largest. RECORD=max raises ONLY INSIDE ONE RECORDING: a
# RECORD=1 run leaves a mark (the suite's out/watch-memory-recording: the platform, the placement,
# the binary's version and its sessions), a judging run removes it, and RECORD=max of a session the
# mark's RECORD=1 did not run, by another binary or at another placement, or with no mark, is
# refused before a session starts: a raise outside a recording would absorb a regression.
#
# A session whose budget the reference machine recorded on its platform alone is declared beside
# its row, `only <platform> <session> because <why>`: on another platform, where it has no row,
# it is not run, where a session that has no row and no such line fails. Its row is judged
# wherever the platform is the row's, on any machine, as every other row is.
#
# The environment: BUDGETS (the file), PLATFORM, PLACEMENT, TOLERANCE (percent), GROWTH_SLACK (KB
# per edit), FACTOR, FAILED (the sessions that gave no line), PASSED (what passed before the
# sessions ran), RECORD, TEQ_VERSION.
import datetime, os, sys, tempfile

# The peaks whose metric counts the binary's own file pages: their rows name the placement they were recorded at.
PLACED = {"VmHWM"}
# What an `observed` line of such a peak says.
FILE_PAGES = "VmHWM carries the binary's file pages"
# The two-placements plant's bound: one binary's resident check over forty body edits (and its JVM build, twice), run
# from a tmpfs and from a zfs one after the other, 22 pairs at host loads of 25 to 91 (1 Dec), ended at most 2.0 MB
# apart in Anonymous+Swap (the median 0.3), and 10.1 to 13.7 MB apart in the resident size. At host loads of 121 to
# 133 (2 Dec) one run's end dipped 7.9 to 11.4 MB in 3 of 12 pairs, always down: so each placement runs twice and its larger
# end is compared, and a failing plant runs again once after the load falls (tests/watch-memory.sh).
PLACEMENT_BOUND_MB = 5.0

LONG = 200
# The parallel typer's memory aim: a peak at most twice one worker's at eight workers and
# three times at sixteen, one worker's being the plain build's (`@1`); at twelve 2.5, provisional,
# the rows at 12 kept for the cap's next reading while the cap stays 8.
AIMS = {"8": 2.0, "12": 2.5, "16": 3.0}
# A session at the automatic count, named `<session>@auto`, is held to the budget of `<session>@<n>`
# for the count n it logged (its line's `workers`): the budgets of the counts it may choose.
AUTO = "@auto"


def row_of(parts):
    """The fields of a budget's row after its platform and session, and its reason."""
    if "because" in parts:
        at = parts.index("because")
        fields, why = parts[2:at], " ".join(parts[at + 1:])
    else:
        fields, why = parts[2:], ""
    row = {}
    i = 0
    while i < len(fields):
        if fields[i] == "ceiling_ratio":
            row["ceiling_ratio"] = (float(fields[i + 1]), fields[i + 3])
            i += 4
        else:
            row[fields[i]] = fields[i + 1]
            i += 2
    row["because"] = why
    return row


def budgets_of(path, platform, placement=None):
    """The budget file's lines and the platform's rows by session. A peak's ceiling in MB stands once for each
    placement it was recorded at: the session's row is the one of `placement` (the binary's), else any of them, which
    the judge then refuses; each placed row carries the placements its session has a row of (`placements`)."""
    budget, placed = {}, {}
    lines = open(path).read().splitlines() if os.path.exists(path) else []
    for line in lines:
        parts = line.split()
        if parts and parts[0] == platform:
            row = row_of(parts)
            if "placement" in row:
                placed.setdefault(parts[1], []).append(row)
            else:
                budget[parts[1]] = row
    for name, rows in placed.items():
        here = [r for r in rows if r["placement"] == placement]
        budget[name] = {**(here or rows)[-1], "placements": sorted({r["placement"] for r in rows})}
    return lines, budget


def conflicts_of(lines, platform):
    """The budget file's rows of `platform` that would stand in for one another, each named: a session's row given
    twice (or twice at one placement), or a session with both a row of no placement (a ratio or an absolute ceiling
    for every filesystem) and rows by placement. No row is chosen over another: a file that says two things of one
    session is refused whole, whichever came last."""
    seen, conflicts = {}, []
    for n, line in enumerate(lines, 1):
        parts = line.split()
        if not parts or parts[0] != platform:
            continue
        where = placement_of_line(parts)
        for k, m in seen.get(parts[1], []):
            if k == where:
                conflicts.append(f"{parts[1]} has two rows{f' at {where}' if where else ''} (lines {m} and {n})")
            elif None in (k, where):
                conflicts.append(f"{parts[1]} has a row for every placement and one at {k or where} (lines {m} and {n})")
        seen.setdefault(parts[1], []).append((where, n))
    return conflicts


def placement_of_line(parts):
    """The placement a budget file's row or observation names, or nothing: a row's before its `because`, an
    observation's before its `recorded`."""
    end = parts.index("because") if "because" in parts else parts.index("recorded") if "recorded" in parts else len(parts)
    head = parts[:end]
    return head[head.index("placement") + 1] if "placement" in head[:-1] else None


def only_of(lines):
    """The sessions whose budget is one platform's alone: the platform and why, by session."""
    only = {}
    for line in lines:
        parts = line.split()
        if len(parts) > 2 and parts[0] == "only":
            only[parts[2]] = (parts[1], " ".join(parts[4:]) if parts[3:4] == ["because"] else "")
    return only


def acceptance(name, edits, budget, only, platform, placement=None):
    """Whether a session of that many edits runs here: 0 and nothing, 1 and why it cannot be judged,
    2 and why it is not run, its budget another platform's alone, or 3 and why it fails without
    running, the binary on another filesystem than its peak row's (the other sessions running)."""
    why = cannot_judge(name, edits, budget)
    if why and name not in budget and name in only and only[name][0] != platform:
        return 2, f"{name} has its budget on {only[name][0]} alone ({only[name][1]}), and this is {platform}"
    if why:
        return 1, why
    why = misplaced(name, placement, budget)
    return (3, why) if why else (0, None)


def is_peak(row):
    return "ceiling_mb" in row or "ceiling_ratio" in row


def held_row(name, budget):
    """The row whose placement a peak row holds a line to and its session: its own, a ratio row its baseline's."""
    row = budget[name]
    by = row["ceiling_ratio"][1] if "ceiling_ratio" in row else name
    return budget.get(by, {}), by


def misplaced(name, placement, budget):
    """Why a peak session's binary on that filesystem cannot be held to its row, or nothing: a row in a metric that
    counts the binary's file pages is held to the row of the binary's placement (a ratio row, to its baseline's of
    that placement), and a placement with no row fails, naming those that have one."""
    row = budget.get(name)
    if row is None or not is_peak(row) or row.get("metric") not in PLACED:
        return None
    held, by = held_row(name, budget)
    kinds = held.get("placements", [])
    pages = f"({row['metric']} counts the binary's file pages)"
    if not kinds:
        return f"{name}'s peak is held to {by}'s placement, which {by}'s row does not name {pages}"
    if placement not in kinds:
        return f"{name}'s binary is on {placement or 'no filesystem named'}, and {by}'s peak has a row on {', '.join(kinds)} alone {pages}"
    if held.get("placement") != placement:
        return f"{name}'s binary is on {placement}, and {by}'s rows were read for a binary on {held.get('placement')} {pages}"
    return None


def budget_name(name, s):
    """The row a session's line is judged by: its own, or at the automatic count the row of the count it chose."""
    return name[: -len(AUTO)] + "@" + s["workers"] if name.endswith(AUTO) and "workers" in s else name


def cannot_judge(name, edits, budget):
    """Why a session of that many edits cannot be judged, or nothing; a session at the automatic
    count, whose count is known once it ran, by every row of a count it may choose."""
    if name.endswith(AUTO):
        rows = [n for n in budget if n.startswith(name[: -len(AUTO)] + "@") and n[len(name) - len(AUTO) + 1:].isdigit()]
        if not rows:
            return f"{name} has no budget of a count it may choose; record the rows at counts with WATCH_MEMORY_RECORD=1"
        return next((why for why in (cannot_judge(n, edits, budget) for n in rows) if why), None)
    if name not in budget:
        return f"{name} has no budget; record one with WATCH_MEMORY_RECORD=1"
    if is_peak(budget[name]):
        return None if edits == 0 else f"{name} is a peak row, of a first build and no edit"
    recorded = int(budget[name]["edits"])
    if edits != recorded and edits < LONG:
        return f"{name} would run {edits} edits, which is neither the {recorded} of its budget nor {LONG} and more, whose memory at the end is held against the hundredth edit's"
    return None


def judge_peak(name, s, row, sessions):
    """The failures of a peak session's line."""
    peak = float(s["peak_mb"])
    if "ceiling_mb" in row:
        limit = float(row["ceiling_mb"])
        return [f"{name} peaks at {peak} MB against a ceiling of {limit} ({row['because']})"] if peak > limit else []
    ratio, base = row["ceiling_ratio"]
    if base not in sessions:
        return [f"{name} is held to {ratio} times {base}, which did not run"]
    base_peak = float(sessions[base]["peak_mb"])
    if peak > ratio * base_peak:
        return [f"{name} peaks at {peak} MB, {peak / base_peak:.2f} times {base}'s {base_peak}, against {ratio} ({row['because']})"]
    return []


def unjudged(name, s, budget):
    """Why a session's line cannot be held to a row at all, or nothing: no row of its count, or a row
    of another metric; a run of it again would not change that."""
    if name.endswith(AUTO) and "workers" not in s:
        return f"{name} logged no count of its workers"
    held = budget_name(name, s)
    why = cannot_judge(held, int(s["edits"]), budget)
    if why:
        return why
    measured, held_in = s.get("metric"), budget[held].get("metric")
    if measured is None or held_in is None or measured != held_in:
        return f"{name} measured {measured or 'in no metric named'}, its row holds {held_in or 'no metric'}"
    return misplaced(held, s.get("placement"), budget)


def judge(name, s, budget, tolerance, slack, factor, sessions=None):
    """The failures of a session's line."""
    why = unjudged(name, s, budget)
    if why:
        return [why]
    edits = int(s["edits"])
    row = budget[budget_name(name, s)]
    if is_peak(row):
        return judge_peak(name, s, row, sessions or {})
    recorded, limit_growth, limit_end = int(row["edits"]), float(row["growth_kb_per_edit"]), float(row["memory_end_mb"])
    growth, end = float(s["growth_kb_per_edit"]), float(s["memory_end_mb"])
    failures = []
    if growth > limit_growth + slack and growth > limit_growth * (1 + tolerance):
        failures.append(f"{name} grows {growth} KB per edit against a budget of {limit_growth}")
    if edits == recorded:
        if end > limit_end * (1 + tolerance):
            failures.append(f"{name} ends at {end} MB against a budget of {limit_end}")
    else:
        hundredth = float(s["memory_100_mb"])
        if end > hundredth * factor:
            failures.append(f"{name} ends at {end} MB after {edits} edits, {end / hundredth:.2f} times the {hundredth} MB after the hundredth (at most {factor})")
    return failures


def placements(lines):
    """The two-placements plant over its lines, [(name, fields)], one session's runs from two placements: its failures,
    and what it read (nothing where the lines are not that). Each placement's reading is the larger end of its runs:
    a session's memory at the end dips under load (the idle point's unmapping, as much as 11.4 MB on 2 Dec at a host
    load near 130), never rises, so the larger is the run the dip missed."""
    metrics = {s.get("metric") for _, s in lines}
    if len(metrics) != 1:
        return [f"the two-placements plant measured in {len(metrics)} metrics, {', '.join(sorted(str(m) for m in metrics))}"], None
    by = {}
    for _, s in lines:
        by.setdefault(s.get("placement"), []).append(s)
    kinds = sorted(by, key=str)
    if len(kinds) != 2 or None in by:
        return [f"the two-placements plant's lines are not of two placements: {', '.join(str(k or 'none named') for k in kinds) or 'no line'}"], None
    metric = metrics.pop()
    ends = {k: [float(s["memory_end_mb"]) for s in by[k]] for k in kinds}
    rss = {k: max(float(s["rss_end_mb"]) for s in by[k]) for k in kinds}
    (pa, pb), top = kinds, {k: max(v) for k, v in ends.items()}
    apart = abs(top[pa] - top[pb])
    said = (f"one binary from {pa} and from {pb}: {metric} at the end {top[pa]} and {top[pb]} MB, the larger of "
            f"{', '.join(map(str, ends[pa]))} and of {', '.join(map(str, ends[pb]))}, {apart:.1f} apart (at most {PLACEMENT_BOUND_MB:g}); "
            f"the resident size {rss[pa]} and {rss[pb]} MB, {abs(rss[pa] - rss[pb]):.1f} apart")
    if apart > PLACEMENT_BOUND_MB:
        return [f"the two placements end {apart:.1f} MB apart in {metric}, more than {PLACEMENT_BOUND_MB:g}: {said}"], said
    return [], said


def recording_mark(platform, placement, version, names):
    """The mark a RECORD=1 run leaves: which platform, placement and binary began the recording, and its sessions."""
    return "\n".join([f"{platform} {placement or '-'} {version}"] + sorted(set(names))) + "\n"


def may_raise(mark, platform, placement, version, names):
    """Why RECORD=max may not raise these sessions' rows, or nothing: it raises only inside one recording, after a
    RECORD=1 of the same sessions by the same binary at the same placement (`mark`, the text that run left, None
    where it left none or a judging run has removed it)."""
    if mark is None:
        return "no RECORD=1 began a recording here, or a judging run has ended it"
    head, *recorded = mark.splitlines()
    if head != f"{platform} {placement or '-'} {version}":
        return f"the recording was begun on {head}, and this run is {platform} {placement or '-'} {version}"
    missing = sorted(set(names) - set(recorded))
    if missing:
        return f"the recording's RECORD=1 did not run {', '.join(missing)}"
    return None


def baseline_of(name):
    """The plain build's peak session a peak session's aim is a ratio of."""
    session, _, workers = name.rpartition("@")
    return f"{session}@1" if name.startswith("peak-") and workers in AIMS else None


def recorded_rows(platform, sessions, tolerance, version, raise_only=None):
    """The rows and observations a recording writes for the sessions of a run; with the budget
    of `raise_only`, a session's row no lower than the one there and no peak row."""
    rows, observed = [], []
    sessions = {name: v for name, v in sessions.items() if not name.endswith(AUTO)}
    today = datetime.date.today()
    for name, s in sessions.items():
        if s.get("workload") != "peak":
            growth, end = float(s["growth_kb_per_edit"]), float(s["memory_end_mb"])
            old = (raise_only or {}).get(name)
            if old:
                # Raised only by a run of the row's own edits; any other leaves the row as it is.
                if is_peak(old) or old.get("edits") != s["edits"]:
                    continue
                # A row of another metric holds other units: the run's numbers replace it.
                if old.get("metric") == s["metric"]:
                    growth, end = max(growth, float(old["growth_kb_per_edit"])), max(end, float(old["memory_end_mb"]))
            rows.append(f"{platform} {name} edits {s['edits']} growth_kb_per_edit {growth} memory_end_mb {end} metric {s['metric']}")
            continue
        peak = float(s["peak_mb"])
        base = baseline_of(name)
        # A ceiling in MB names the placement of a peak that counts the binary's file pages; a ratio row is held to
        # its baseline's.
        placed = f" placement {s['placement']}" if s["metric"] in PLACED and s.get("placement") else ""
        pages = f"; {FILE_PAGES}" if s["metric"] in PLACED else ""
        if raise_only is not None:
            # Raised only where the row is the peak's own ceiling in MB, of the line's metric and placement, and the
            # run's peak with the tolerance passes it: a ratio row, a ratio session's, or one of another metric or
            # placement is left as it is.
            old = raise_only.get(name)
            limit = round(peak * (1 + tolerance), 1)
            if (base is None and old and "ceiling_mb" in old and old.get("metric") == s["metric"]
                    and old.get("placement") == s.get("placement") and limit > float(old["ceiling_mb"])):
                rows.append(f"{platform} {name} metric {s['metric']}{placed} ceiling_mb {limit} because {peak} MB measured, the largest of the runs recording it, and the tolerance's {tolerance * 100:g}% over it")
                observed.append(f"observed {platform} {name} metric {s['metric']} peak_mb {peak}{placed} recorded {today}, {version}, the largest of the runs recording it{pages}")
            continue
        aim = AIMS.get(name.rpartition("@")[2])
        ratio_note = ""
        if base and base in sessions:
            measured = peak / float(sessions[base]["peak_mb"])
            ratio_note = f" ratio {measured:.2f} of {base}"
            if measured <= aim:
                rows.append(f"{platform} {name} metric {s['metric']} ceiling_ratio {aim} of {base} because the parallel typer's memory aim, at most {aim:g} times one worker's peak; {measured:.2f} measured")
            else:
                limit = round(peak * (1 + tolerance), 1)
                rows.append(f"{platform} {name} metric {s['metric']}{placed} ceiling_mb {limit} because the aim of {aim:g} times one worker's peak does not hold: {measured:.2f} measured, {peak} MB, and the tolerance's {tolerance * 100:g}% over it")
        else:
            limit = round(peak * (1 + tolerance), 1)
            rows.append(f"{platform} {name} metric {s['metric']}{placed} ceiling_mb {limit} because {peak} MB measured and the tolerance's {tolerance * 100:g}% over it")
        observed.append(f"observed {platform} {name} metric {s['metric']} peak_mb {peak}{ratio_note}{placed} recorded {today}, {version}{pages}")
    return rows, observed


def record(lines, platform, sessions, tolerance, version, raise_only=None):
    """The budget file's lines with the run's sessions recorded and every other row kept: a
    recorded session's row and observation replaced in place, a new one added after the
    platform's last row."""
    rows, observed = recorded_rows(platform, sessions, tolerance, version, raise_only)
    by_name = {r.split()[1]: r for r in rows}
    names = list(by_name)
    seen_by_name = {o.split()[2]: o for o in observed}
    # A placed row or observation replaces the one of its session that names its placement or none, and leaves
    # those of the session's other placements, beside which it is added.
    same = lambda old, new: placement_of_line(old) in (None, placement_of_line(new.split())) or placement_of_line(new.split()) is None
    out, last_row = [], None
    for line in lines:
        parts = line.split()
        if len(parts) > 1 and parts[0] == platform and parts[1] in by_name and same(parts, by_name[parts[1]]):
            out.append(by_name.pop(parts[1]))
            last_row = len(out)
        elif len(parts) > 2 and parts[0] == "observed" and parts[1] == platform and parts[2] in seen_by_name and same(parts, seen_by_name[parts[2]]):
            out.append(seen_by_name.pop(parts[2]))
        else:
            out.append(line)
            if parts and parts[0] == platform:
                last_row = len(out)
    what = "raised to the run's numbers where larger" if raise_only is not None else "recorded"
    kinds = sorted({p for p in (placement_of_line(r.split()) for r in rows) if p})
    where = f" (the peaks' ceilings at placement {', '.join(kinds)})" if kinds else ""
    note = [f"# {platform}: {', '.join(names)} {what} {datetime.date.today()}, {version}{where}"]
    added = note + list(by_name.values())
    at = len(out) if last_row is None else last_row
    out[at:at] = added
    return out + list(seen_by_name.values())


def self_test():
    budget = {
        "split-body": {"edits": "40", "growth_kb_per_edit": "600.0", "memory_end_mb": "290.0", "metric": "Rss+Swap"},
        "split-body@8": {"edits": "40", "growth_kb_per_edit": "900.0", "memory_end_mb": "700.0", "metric": "Rss+Swap"},
        "hot-full": {"edits": "20", "growth_kb_per_edit": "600.0", "memory_end_mb": "280.0", "metric": "Rss+Swap"},
        "check-day": {"edits": "40", "growth_kb_per_edit": "200.0", "memory_end_mb": "180.0"},
        "lsp-day": {"edits": "40", "growth_kb_per_edit": "7.0", "memory_end_mb": "8.0", "metric": "Anonymous+Swap"},
        "peak-core@1": {"metric": "VmHWM", "placement": "zfs", "placements": ["zfs"], "ceiling_mb": "300", "because": "measured"},
        "peak-core@8": {"metric": "VmHWM", "ceiling_ratio": (2.0, "peak-core@1"), "because": "the aim"},
        "peak-unplaced@1": {"metric": "VmHWM", "ceiling_mb": "300", "because": "measured"},
        "peak-mac@1": {"metric": "phys_footprint_peak", "ceiling_mb": "300", "because": "measured"},
    }
    line = lambda edits, growth, end, hundredth=None, metric="Rss+Swap": {"edits": str(edits), "growth_kb_per_edit": str(growth), "memory_end_mb": str(end), "metric": metric, **({"memory_100_mb": str(hundredth)} if hundredth else {})}
    peak = lambda mb, metric="VmHWM", placement="zfs": {"workload": "peak", "edits": "0", "metric": metric, "peak_mb": str(mb), **({"placement": placement} if placement else {})}
    cases = [
        ("a session within its budget", "split-body", line(40, 700, 300), {}, False),
        ("a session that ends over its budget", "split-body", line(40, 0, 5000), {}, True),
        ("a session that grows over its budget", "split-body", line(40, 25000, 300), {}, True),
        ("a growth within the slack", "split-body", line(40, 1600, 300), {}, False),
        ("a session without a budget", "check-body", line(40, 0, 100), {}, True),
        ("a half-length session of another count", "hot-full", line(80, 0, 5000), {}, True),
        ("a long session within the factor", "split-body", line(3000, 10, 310, 300), {}, False),
        ("a long session past the factor", "split-body", line(3000, 10, 1896, 303), {}, True),
        ("a long session that grows", "split-body", line(3000, 2500, 310, 300), {}, True),
        ("a peak under its ceiling", "peak-core@1", peak(290), {}, False),
        ("a peak over its ceiling", "peak-core@1", peak(310), {}, True),
        ("a peak of another metric", "peak-core@1", peak(290, "phys_footprint_peak"), {}, True),
        ("a peak within its ratio of the baseline", "peak-core@8", peak(500), {"peak-core@1": peak(260)}, False),
        ("a peak past its ratio of the baseline", "peak-core@8", peak(530), {"peak-core@1": peak(260)}, True),
        ("a ratio without its baseline", "peak-core@8", peak(100), {}, True),
        ("a peak row asked to run edits", "peak-core@1", {**peak(100), "edits": "40"}, {}, True),
        ("a session at the automatic count within the row of its count", "split-body@auto", {**line(40, 700, 650), "workers": "8"}, {}, False),
        ("a session at the automatic count past the row of its count", "split-body@auto", {**line(40, 0, 900), "workers": "8"}, {}, True),
        ("a session at the automatic count of a count without a row", "split-body@auto", {**line(40, 700, 300), "workers": "3"}, {}, True),
        ("a session at the automatic count that logged no count", "split-body@auto", line(40, 700, 300), {}, True),
        ("a session in another metric than its row's", "split-body", line(40, 700, 250, metric="Anonymous+Swap"), {}, True),
        ("a session whose row names no metric", "check-day", line(40, 0, 100), {}, True),
        ("a session that names no metric against a row that names none", "check-day", {**line(40, 0, 100), "metric": None}, {}, True),
        ("the server's own memory within its budget", "lsp-day", line(40, 7.7, 8.5, metric="Anonymous+Swap"), {}, False),
        # The server's file-backed pages counted in again: 15 MB passed the 13.4 MB row of the
        # resident size, and its anonymous memory is held to its own 8.
        ("the server's own memory over its budget", "lsp-day", line(40, 0, 15.0, metric="Anonymous+Swap"), {}, True),
        ("the server's resident size against its row of anonymous memory", "lsp-day", line(40, 0, 8.0), {}, True),
        ("a peak at its row's placement", "peak-core@1", peak(290), {}, False),
        ("a peak of macOS's footprint, whose row names no placement", "peak-mac@1", peak(290, "phys_footprint_peak", None), {}, False),
    ]
    wrong = [what for what, name, s, others, fails in cases if bool(judge(name, s, budget, 0.15, 1500.0, 1.5, others)) != fails]
    # The placements' reds, each held to its own failure: a binary on another filesystem than its row's, at a peak
    # under its ceiling and within its ratio, so that nothing else fails them.
    placed = [
        ("a peak from another placement than its row's", "peak-core@1", peak(290, placement="tmpfs"), {}, "peak-core@1's binary is on tmpfs, and peak-core@1's peak has a row on zfs alone"),
        ("a peak that names no placement", "peak-core@1", peak(290, placement=None), {}, "binary is on no filesystem named"),
        ("a peak whose row names no placement", "peak-unplaced@1", peak(290), {}, "which peak-unplaced@1's row does not name"),
        ("a ratio peak from another placement than its baseline row's", "peak-core@8", peak(500, placement="tmpfs"), {"peak-core@1": peak(260)}, "peak-core@8's binary is on tmpfs, and peak-core@1's peak has a row on zfs alone"),
    ]
    for what, name, s, others, said in placed:
        failures = judge(name, s, budget, 0.15, 1500.0, 1.5, others)
        if len(failures) != 1 or said not in failures[0]:
            wrong.append(f"{what}: {failures}")
    # A session whose budget is one platform's alone: run where the platform is the row's, not run
    # on another, and a session without a row or such a line refused.
    only = only_of(["only Linux-x86_64 index-std-day because the reference machine's alone"])
    here = {"index-std-day": {"edits": "40", "growth_kb_per_edit": "1.0", "memory_end_mb": "270.0", "metric": "Rss+Swap"}}
    accepted = [
        ("a session of one platform on its platform", acceptance("index-std-day", 40, here, only, "Linux-x86_64")[0] == 0),
        ("a session of one platform on another", acceptance("index-std-day", 40, {}, only, "Darwin-arm64")[0] == 2),
        ("a session of one platform on its platform without its row", acceptance("index-std-day", 40, {}, only, "Linux-x86_64")[0] == 1),
        ("a session without a row on another platform", acceptance("index-day", 40, {}, only, "Darwin-arm64")[0] == 1),
        ("a session of one platform at another count", acceptance("index-std-day", 80, here, only, "Linux-x86_64")[0] == 1),
        ("a peak from another placement than its row's, refused before it starts", acceptance("peak-core@1", 0, budget, {}, "Linux-x86_64", "tmpfs")[0] == 3),
        ("a ratio peak from another placement than its baseline row's, refused before it starts", acceptance("peak-core@8", 0, budget, {}, "Linux-x86_64", "tmpfs")[0] == 3),
        ("a peak at its row's placement, run", acceptance("peak-core@1", 0, budget, {}, "Linux-x86_64", "zfs")[0] == 0),
        ("a session that is no peak, run from any placement", acceptance("split-body", 40, budget, {}, "Linux-x86_64", "tmpfs")[0] == 0),
    ]
    wrong += [what for what, ok in accepted if not ok]
    # The recording: the run's sessions replaced and added, every other row kept.
    lines = [
        "# Linux-x86_64: recorded before",
        "Linux-x86_64 split-body edits 40 growth_kb_per_edit 1.0 memory_end_mb 100.0 metric Rss+Swap",
        "Linux-x86_64 hot-full edits 20 growth_kb_per_edit 2.0 memory_end_mb 200.0 metric Rss+Swap",
        "Linux-x86_64 lsp-day edits 40 growth_kb_per_edit 7.0 memory_end_mb 13.4 metric Rss+Swap",
        "Darwin-arm64 hot-full edits 20 growth_kb_per_edit 3.0 memory_end_mb 300.0 metric phys_footprint",
    ]
    run = {"hot-full": {"workload": "full", "metric": "Rss+Swap", "edits": "20", "growth_kb_per_edit": "9.0", "memory_end_mb": "210.0"},
           "peak-core@1": peak(250), "peak-core@8": peak(600), "peak-core@16": peak(700)}
    out = record(lines, "Linux-x86_64", run, 0.15, "teq test")
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("\n".join(out) + "\n")
    _, kept = budgets_of(f.name, "Linux-x86_64")
    _, other = budgets_of(f.name, "Darwin-arm64")
    os.unlink(f.name)
    checks = [
        ("the recording keeps a row it did not run", kept.get("split-body", {}).get("memory_end_mb") == "100.0"),
        ("the recording replaces a row it ran", kept.get("hot-full", {}).get("memory_end_mb") == "210.0"),
        ("the recording names the row's metric", kept.get("hot-full", {}).get("metric") == "Rss+Swap"),
        ("the recording keeps another platform's rows", other.get("hot-full", {}).get("memory_end_mb") == "300.0"),
        ("the baseline's ceiling is its peak with the tolerance", kept.get("peak-core@1", {}).get("ceiling_mb") == "287.5"),
        ("a peak past the aim holds its own number", kept.get("peak-core@8", {}).get("ceiling_mb") == "690.0"),
        ("a peak within the aim holds the aim", kept.get("peak-core@16", {}).get("ceiling_ratio") == (3.0, "peak-core@1")),
        ("the observations stand apart", sum(l.startswith("observed Linux-x86_64 peak-core@") for l in out) == 3),
        ("a recorded ceiling in MB names its placement", kept.get("peak-core@1", {}).get("placement") == "zfs"),
        ("a peak past the aim names its placement", kept.get("peak-core@8", {}).get("placement") == "zfs"),
        ("a recorded ratio row names none, held to its baseline row's", "placement" not in kept.get("peak-core@16", {"placement": "?"})),
        ("an observation names its placement and that it carries the file pages",
         all("placement zfs" in l and l.endswith(FILE_PAGES) for l in out if l.startswith("observed Linux-x86_64 peak-core@"))),
    ]
    raised = record(out, "Linux-x86_64", {"hot-full": {"workload": "full", "metric": "Rss+Swap", "edits": "20", "growth_kb_per_edit": "5.0", "memory_end_mb": "220.0"},
                                          "split-body": {"workload": "body", "metric": "Rss+Swap", "edits": "40", "growth_kb_per_edit": "3.0", "memory_end_mb": "90.0"},
                                          "lsp-day": {"workload": "day", "metric": "Anonymous+Swap", "edits": "40", "growth_kb_per_edit": "6.0", "memory_end_mb": "8.0"},
                                          "peak-core@1": peak(1000), "peak-core@16": peak(5000)}, 0.15, "teq test", kept)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("\n".join(raised) + "\n")
    _, after = budgets_of(f.name, "Linux-x86_64")
    os.unlink(f.name)
    checks += [
        ("a raising recording keeps the larger growth", after["hot-full"]["growth_kb_per_edit"] == "9.0" and after["hot-full"]["memory_end_mb"] == "220.0"),
        ("a raising recording takes a larger growth", after["split-body"]["growth_kb_per_edit"] == "3.0" and after["split-body"]["memory_end_mb"] == "100.0"),
        ("a raising recording raises a peak's own ceiling to a larger peak at its placement", after["peak-core@1"].get("ceiling_mb") == "1150.0" and after["peak-core@1"].get("placement") == "zfs"),
        ("a raising recording replaces the raised peak's observation", sum(l.startswith("observed Linux-x86_64 peak-core@1 metric VmHWM peak_mb 1000.0 placement zfs") for l in raised) == 1),
        ("a raising recording leaves a ratio row", after["peak-core@16"].get("ceiling_ratio") == (3.0, "peak-core@1")),
        ("a raising recording of another metric replaces the row", after["lsp-day"]["memory_end_mb"] == "8.0" and after["lsp-day"]["metric"] == "Anonymous+Swap"),
    ]
    longer = record(raised, "Linux-x86_64", {"hot-full": {"workload": "full", "metric": "Rss+Swap", "edits": "200", "growth_kb_per_edit": "0.1", "memory_end_mb": "1.0"},
                                             "peak-core@1": peak(2000, placement="tmpfs")}, 0.15, "teq test", after)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("\n".join(longer) + "\n")
    _, last = budgets_of(f.name, "Linux-x86_64")
    os.unlink(f.name)
    lower = record(raised, "Linux-x86_64", {"peak-core@1": peak(500)}, 0.15, "teq test", after)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
        f.write("\n".join(lower) + "\n")
    _, lowered = budgets_of(f.name, "Linux-x86_64")
    os.unlink(f.name)
    checks += [
        ("a raising recording of other edits leaves the row", last["hot-full"] == after["hot-full"]),
        ("a raising recording from another placement leaves a peak's ceiling", last["peak-core@1"] == after["peak-core@1"]),
        ("a raising recording of a smaller peak leaves its ceiling and observation", lowered["peak-core@1"] == after["peak-core@1"] and not any("peak_mb 500.0" in l for l in lower)),
    ]
    wrong += [what for what, ok in checks if not ok]
    # A peak's ceiling once for each placement: the row of the binary's placement read, a ratio row held to its
    # baseline's of that placement, a placement with no row refused naming those that have one; a recording at one
    # placement replaces that placement's row and observation and keeps the other's.
    two_places = [
        "Linux-x86_64 peak-core@1 metric VmHWM placement ext4 ceiling_mb 300.0 because 260.9 MB measured",
        "Linux-x86_64 peak-core@1 metric VmHWM placement zfs ceiling_mb 200.0 because 173.9 MB measured",
        "Linux-x86_64 peak-core@8 metric VmHWM ceiling_ratio 2.0 of peak-core@1 because the aim",
        "observed Linux-x86_64 peak-core@1 metric VmHWM peak_mb 260.9 placement ext4 recorded 2026-12-02, teq test; " + FILE_PAGES,
        "observed Linux-x86_64 peak-core@1 metric VmHWM peak_mb 173.9 placement zfs recorded 2026-12-02, teq test; " + FILE_PAGES,
    ]
    def read(lines, placement):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("\n".join(lines) + "\n")
        _, got = budgets_of(f.name, "Linux-x86_64", placement)
        os.unlink(f.name)
        return got
    on_ext4, on_zfs, on_btrfs = read(two_places, "ext4"), read(two_places, "zfs"), read(two_places, "btrfs")
    rerecorded = record(two_places, "Linux-x86_64", {"peak-core@1": peak(180, placement="zfs")}, 0.15, "teq test")
    added = record(two_places[:1] + two_places[2:4], "Linux-x86_64", {"peak-core@1": peak(180, placement="zfs")}, 0.15, "teq test")
    per_place = [
        ("a peak read on ext4 holds ext4's ceiling", on_ext4["peak-core@1"].get("ceiling_mb") == "300.0" and not judge("peak-core@1", peak(250, placement="ext4"), on_ext4, 0.15, 1500.0, 1.5, {})),
        ("a peak read on zfs holds zfs's ceiling", judge("peak-core@1", peak(250), on_zfs, 0.15, 1500.0, 1.5, {}) == ["peak-core@1 peaks at 250.0 MB against a ceiling of 200.0 (173.9 MB measured)"]),
        ("a ratio peak on zfs follows its baseline's zfs row", not judge("peak-core@8", peak(300), on_zfs, 0.15, 1500.0, 1.5, {"peak-core@1": peak(170)})),
        ("a peak from a placement with no row, refused naming those with one",
         acceptance("peak-core@1", 0, on_btrfs, {}, "Linux-x86_64", "btrfs") == (3, "peak-core@1's binary is on btrfs, and peak-core@1's peak has a row on ext4, zfs alone (VmHWM counts the binary's file pages)")),
        ("a ratio peak from a placement with no baseline row, refused", "peak-core@1's peak has a row on ext4, zfs alone" in (misplaced("peak-core@8", "btrfs", on_btrfs) or "")),
        ("a recording on zfs replaces zfs's row and observation and keeps ext4's",
         sum(l.startswith("Linux-x86_64 peak-core@1 metric VmHWM placement ext4 ceiling_mb 300.0") for l in rerecorded) == 1
         and sum(l.startswith("Linux-x86_64 peak-core@1 metric VmHWM placement zfs ceiling_mb 207.0") for l in rerecorded) == 1
         and sum(l.startswith("Linux-x86_64 peak-core@1 ") for l in rerecorded) == 2
         and sum(l.startswith("observed Linux-x86_64 peak-core@1 ") for l in rerecorded) == 2 and two_places[3] in rerecorded),
        ("a recording on zfs beside ext4's alone adds zfs's row and observation",
         sum(l.startswith("Linux-x86_64 peak-core@1 ") for l in added) == 2 and sum(l.startswith("observed Linux-x86_64 peak-core@1 ") for l in added) == 2),
    ]
    wrong += [what for what, ok in per_place if not ok]
    # RECORD=max inside one recording alone: after a RECORD=1 of the same sessions by the same binary at the same
    # placement, and never with no mark, another binary's or placement's, or a session the RECORD=1 did not run.
    mark = recording_mark("Linux-x86_64", "ext4", "teq 1 abc", ["peak-core@1", "split-body"])
    raising = [
        ("a raise inside its recording", may_raise(mark, "Linux-x86_64", "ext4", "teq 1 abc", ["split-body"]) is None),
        ("a raise with no recording begun", "no RECORD=1 began" in (may_raise(None, "Linux-x86_64", "ext4", "teq 1 abc", ["split-body"]) or "")),
        ("a raise by another binary", "begun on Linux-x86_64 ext4 teq 1 abc" in (may_raise(mark, "Linux-x86_64", "ext4", "teq 2 def", ["split-body"]) or "")),
        ("a raise at another placement", "this run is Linux-x86_64 zfs" in (may_raise(mark, "Linux-x86_64", "zfs", "teq 1 abc", ["split-body"]) or "")),
        ("a raise of a session the recording did not run", "did not run check-body" in (may_raise(mark, "Linux-x86_64", "ext4", "teq 1 abc", ["split-body", "check-body"]) or "")),
    ]
    wrong += [what for what, ok in raising if not ok]
    # The two-placements plant: one binary's session from a tmpfs and from a disk ends within the bound in its
    # metric (the anonymous memory, 1 Dec's pair) and fails past it (the 13 MB a pool machine's resident size moved).
    two = lambda end_a, end_b, pa="tmpfs", pb="zfs", ma="Anonymous+SharedWritable+Swap", mb_="Anonymous+SharedWritable+Swap": [
        ("placement-a", {"metric": ma, "memory_end_mb": str(end_a), "rss_end_mb": str(end_a + 28), "placement": pa}),
        ("placement-b", {"metric": mb_, "memory_end_mb": str(end_b), "rss_end_mb": str(end_b + 15), "placement": pb})]
    # Two runs of each placement, A B A B: one run's end dipped under load, 2 Dec's (209.4 against 199.7).
    twice = lambda a1, b1, a2, b2: two(a1, b1) + two(a2, b2)
    plant = [
        ("two placements within the bound", two(403.7, 403.2), None),
        ("two placements past the bound", two(425.7, 412.6), "end 13.1 MB apart in Anonymous+SharedWritable+Swap, more than 5"),
        ("two lines of one placement", two(403.7, 403.2, pb="tmpfs"), "not of two placements: tmpfs"),
        ("two lines in two metrics", two(403.7, 403.2, mb_="Rss+Swap"), "measured in 2 metrics, Anonymous+SharedWritable+Swap, Rss+Swap"),
        ("one line", two(403.7, 403.2)[:1], "not of two placements: tmpfs"),
        ("two runs of each, one dipped", twice(209.4, 209.6, 209.5, 199.7), None),
        ("two runs of each, the placement's both past the bound", twice(225.7, 209.6, 224.9, 209.5), "end 16.1 MB apart in Anonymous+SharedWritable+Swap, more than 5"),
    ]
    for what, lines, said in plant:
        failures, _ = placements(lines)
        if (said is None and failures) or (said is not None and (len(failures) != 1 or said not in failures[0])):
            wrong.append(f"the two-placements plant on {what}: {failures}")
    # A budget file saying two things of one session is refused whole, whichever came last: the review's input (a
    # ratio row after a ceiling at a placement, the ceiling once standing in for the ratio), a row twice, a row twice
    # at one placement. Rows of one session at two placements stand, and so do two platforms' rows.
    def conflict(text):
        return conflicts_of(text.strip().splitlines(), "Linux-x86_64")
    review = """
Linux-x86_64 peak-core@1 metric VmHWM placement zfs ceiling_mb 300 because baseline
Linux-x86_64 peak-core@8 metric VmHWM placement zfs ceiling_mb 900 because old absolute
Linux-x86_64 peak-core@8 metric VmHWM ceiling_ratio 2 of peak-core@1 because current aim"""
    conflicting = [
        ("a ratio row after a ceiling at a placement",
         conflict(review) == ["peak-core@8 has a row for every placement and one at zfs (lines 2 and 3)"]),
        ("a row twice", conflict("Linux-x86_64 split-body ceiling_mb 10\nLinux-x86_64 split-body ceiling_mb 20") ==
         ["split-body has two rows (lines 1 and 2)"]),
        ("a row twice at one placement", conflict(
            "Linux-x86_64 peak-core@1 metric VmHWM placement zfs ceiling_mb 300\n"
            "Linux-x86_64 peak-core@1 metric VmHWM placement zfs ceiling_mb 900") == ["peak-core@1 has two rows at zfs (lines 1 and 2)"]),
        ("rows at two placements", conflict(
            "Linux-x86_64 peak-core@1 metric VmHWM placement zfs ceiling_mb 300\n"
            "Linux-x86_64 peak-core@1 metric VmHWM placement ext2/ext3 ceiling_mb 290") == []),
        ("two platforms' rows of one session", conflict("Linux-x86_64 split-body ceiling_mb 10\nDarwin-arm64 split-body ceiling_mb 20") == []),
    ]
    wrong += [what for what, ok in conflicting if not ok]
    for what in wrong:
        print(f"FAIL the judge on {what}")
    total = len(cases) + len(placed) + len(accepted) + len(checks) + len(per_place) + len(raising) + len(plant) + len(conflicting)
    print(f"{total - len(wrong)} passed, {len(wrong)} failed")
    return 1 if wrong else 0


def main():
    env = os.environ
    if sys.argv[1] == "self-test":
        return self_test()
    if sys.argv[1] == "placements":
        lines = [(p[0], dict(zip(p[1::2], p[2::2]))) for p in (line.split() for line in open(sys.argv[2])) if p]
        failures, said = placements(lines)
        if said:
            print(f"two placements: {said}")
        for failure in failures:
            print(f"FAIL {failure}")
        return 1 if failures else 0
    if sys.argv[1] == "baseline":
        base = baseline_of(sys.argv[2])
        if base:
            print(base)
        return 0
    platform, placement = env["PLATFORM"], env.get("PLACEMENT") or None
    if sys.argv[1] == "recording":
        # `recording begin <mark> <session>...` leaves the mark, `recording raise <mark> <session>...` says why a
        # RECORD=max of those sessions may not raise, exit 1, or nothing.
        what, path, names = sys.argv[2], sys.argv[3], sys.argv[4:]
        if what == "begin":
            open(path, "w").write(recording_mark(platform, placement, env["TEQ_VERSION"], names))
            return 0
        why = may_raise(open(path).read() if os.path.exists(path) else None, platform, placement, env["TEQ_VERSION"], names)
        if why:
            print(why)
        return 1 if why else 0
    lines, budget = budgets_of(env["BUDGETS"], platform, placement)
    conflicts = conflicts_of(lines, platform)
    if conflicts:
        for c in conflicts:
            print(f"FAIL {env['BUDGETS']}: {c}: the budgets refused, no row chosen over another")
        return 1
    if sys.argv[1] == "accepts":
        code, why = (0, None) if env.get("RECORD") else acceptance(sys.argv[2], int(sys.argv[3]), budget, only_of(lines), platform, placement)
        if why:
            print(why)
        return code
    sessions = {}
    for line in open(sys.argv[2]):
        parts = line.split()
        sessions[parts[0]] = dict(zip(parts[1::2], parts[2::2]))
    tolerance, slack, factor = float(env["TOLERANCE"]) / 100, float(env["GROWTH_SLACK"]), float(env["FACTOR"])
    if sys.argv[1] == "failing":
        for name, s in sessions.items():
            failures = [] if unjudged(name, s, budget) else judge(name, s, budget, tolerance, slack, factor, sessions)
            if failures:
                print(f"{name}\t{failures[0]}")
        return 0
    failed = int(env["FAILED"])
    for name, s in sessions.items():
        joined = f", {s['workers']} workers joined in {s['joined']} full builds" if "workers" in s else ""
        if s.get("workload") == "peak":
            print(f"{name}: a fresh process's full build, peak {s['peak_mb']} MB ({s['metric']}), {s['memory_first_mb']} MB after it, {s['first_build_ms']} ms{joined}")
            continue
        print(f"{name}: {s['incremental']} incremental and {s['full']} full builds, memory ({s.get('metric')}) {s['memory_first_mb']} MB after the first build, "
              f"{s['memory_end_mb']} MB at the end (peak {s['peak_mb']}), growth {s['growth_kb_per_edit']} KB per edit, build {s['build_ms_median']} ms (median), {s['build_ms_max']} ms at most{joined}")
    if env.get("RECORD"):
        if failed:
            print(f"watch-memory: nothing recorded, {failed} sessions failed")
            return 1
        out = record(lines, platform, sessions, tolerance, env["TEQ_VERSION"], budget if env["RECORD"] == "max" else None)
        open(env["BUDGETS"], "w").write("\n".join(out) + "\n")
        print(f"watch-memory: recorded {len(sessions)} sessions for {platform}")
        return 0
    for name, s in sessions.items():
        failures = judge(name, s, budget, tolerance, slack, factor, sessions)
        for failure in failures:
            print(f"FAIL {failure}")
        failed += 1 if failures else 0
    print(f"{len(sessions) + int(env['FAILED']) - failed + int(env.get('PASSED', 0))} passed, {failed} failed ({len(sessions)} sessions against their budgets for {platform})")
    return 1 if failed else 0


sys.exit(main())
