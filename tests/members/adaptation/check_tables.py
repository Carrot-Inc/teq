"""Check the landing tables against the tagged Dotty sources and the teq base."""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import sys

from scala_closure import SCALA_FILES, ScalaScope
from scope import EXTERNAL_ENTRIES, RUST_FUNCTIONS

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from corpus import ROOT, cases, legs

sys.path.insert(0, str(ROOT / "tests/board"))
from dotty import TAG_COMMIT, corpus as dotty_checkout

RUST_FN = re.compile(r"\s*(?:pub(?:\([^)]*\))?\s+)?fn\s+(\w+)")
UNPLACED = "unplaced: named, not owned"
OWNERS = {
    "annotations": UNPLACED,
    "base-types": UNPLACED,
    "capture-checking": UNPLACED,
    "comparer": "the comparer prerequisite landing",
    "completion": UNPLACED,
    "definitions": UNPLACED,
    "dependent-functions": UNPLACED,
    "escaping-references": UNPLACED,
    "expected-types": UNPLACED,
    "exports": UNPLACED,
    "inference": UNPLACED,
    "inlining": UNPLACED,
    "member-lookup": "the member lookup page (rules)",
    "reporting": UNPLACED,
    "signature-service": "the eraser's port (one signature service)",
    "type-application": UNPLACED,
    "typed-trees": UNPLACED,
    "wild-approximation": UNPLACED,
}
WHYS = ("accessor", "flag-test", "diagnostic-text", "other-overload", "other-class")
LIMITS = ("cannot see: calls into other files, overrides in other files, function values and by-name "
          "arguments, conversions and extensions defined elsewhere, symbolic operators")


def lines(repo, revision, path):
    return subprocess.check_output(["git", "-C", repo, "show", f"{revision}:{path}"],
                                   text=True, timeout=10).splitlines()


def tagged_sources():
    # dotty at the tag by the board's own resolution of its checkout (SCALA3_TAG, scala3-3.8.4 beside SCALA3,
    # teq-ref/scala3-3.8.4), which holds HEAD at the tag's commit. The files are read by that commit: a checkout fetched
    # by its hash (a depth-1 clone, the workflow's) has no tag name.
    repo = dotty_checkout()
    files = SCALA_FILES | EXTERNAL_ENTRIES.keys()
    return {file: lines(repo, TAG_COMMIT, "compiler/src/dotty/tools/dotc/" + file) for file in files}


def implementations():
    """teq's functions, by file and name, read from the tree as it stands: a gate machine's tree is no git checkout,
    and a line number is no claim of the table's (another part may rightly move it). A name a file defines twice takes
    `#2`, `#3` in the file's order."""
    entries = set()
    for file, names in RUST_FUNCTIONS.items():
        wanted = set(names.split())
        seen = Counter()
        path = ROOT / file
        if not path.is_file():
            raise ValueError(f"implementations: no file {file} in this tree")
        for line in path.read_text().splitlines():
            if (match := RUST_FN.match(line)) and (match[1] in wanted or "*" in wanted):
                seen[match[1]] += 1
                entries.add((file, match[1] if seen[match[1]] == 1 else f"{match[1]}#{seen[match[1]]}"))
    return entries


def previous_ports():
    git = ["git", "-C", ROOT]
    # The table on master: the merge base with master, or with origin/master where no local master is kept. A checkout
    # holding neither (a shallow CI clone) has nothing to compare with, and says so.
    for ref in ("master", "origin/master"):
        base = subprocess.run([*git, "merge-base", "HEAD", ref], capture_output=True, text=True, timeout=10)
        if base.returncode == 0:
            break
    else:
        print("descent check: no master here to compare the table with")
        return set()
    revision = base.stdout.strip()
    path = (HERE / "closure.tsv").relative_to(ROOT)
    if not subprocess.check_output([*git, "ls-tree", revision, "--", path], timeout=10):
        return set()
    return {line.split("\t")[0] for line in lines(ROOT, revision, path)
            if not line.startswith("#") and line.split("\t")[2] == "port"}


def why_of(argument, name):
    why, _, detail = argument.partition(" ")
    if why == "other-class":
        valid = re.fullmatch(r"[A-Za-z_$][\w$]*", detail)
    elif why == "other-overload":
        valid = detail.startswith(name) and detail != name
    else:
        valid = why in WHYS and argument == why
    if not valid:
        raise ValueError(f"invalid not-reached why {argument!r}")
    return why


def validate(table, rows, cells, *, sources=None, rust=None):
    seen = {}
    counts = Counter()
    whys = Counter()
    exclusions = {}
    for i, line in enumerate(rows, 1):
        if line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) != 4:
            raise ValueError(f"{table}:{i}: malformed row")
        location, entry, disposition, note = fields
        key = (location, entry)
        kind, _, argument = disposition.partition(" ")
        if key in seen:
            if {seen[key], kind} == {"port", "not-reached"}:
                raise ValueError(f"{table}:{i}: port and not-reached for {key}")
            raise ValueError(f"{table}:{i}: duplicate row {key}")
        seen[key] = kind
        counts[kind] += 1
        has_note = note.strip() not in ("", "–")
        if kind == "owner":
            if argument not in OWNERS:
                raise ValueError(f"{table}:{i}: unknown owner {argument!r}")
            valid = has_note
        elif kind == "primitive":
            valid = disposition == kind and has_note
        elif table == "closure" and kind == "pin":
            if argument not in cells:
                raise ValueError(f"{table}:{i}: unknown pin {argument}")
            valid = has_note
        elif table == "closure" and kind == "not-applicable":
            valid = argument.strip()
        elif table == "closure" and kind == "not-reached":
            whys[why_of(argument, entry)] += 1
            exclusions[key] = argument
            valid = True
        else:
            valid = disposition in (("port",) if table == "closure" else ("caller", "delete"))
        if not valid or disposition != disposition.strip():
            raise ValueError(f"{table}:{i}: invalid disposition {disposition!r}")

    by_name = set()
    if sources is None:
        expected = rust
    else:
        scope = ScalaScope(sources)
        expected, by_name = scope.closure({k for k, v in seen.items() if v == "port"})
    errors = []
    if missing := expected - seen.keys():
        errors.append("missing row " + ", ".join(f"{loc} {name}" for loc, name in sorted(missing)))
    if stale := seen.keys() - expected:
        errors.append(f"stale row {min(stale)}")
    if errors:
        raise ValueError(f"{table}: " + "; ".join(errors))
    if exclusions:
        scope.check_exclusions(exclusions, expected)
    return counts, whys, by_name


def check(plants=False):
    cells = {f"{case.name}/{leg}" for case in cases() for leg in legs(case)}
    sources = tagged_sources()
    for table, kwargs in (("closure", {"sources": sources}), ("implementations", {"rust": implementations()})):
        rows = (HERE / (table + ".tsv")).read_text().splitlines()
        if table == "closure":
            previous = previous_ports()
            for row in rows:
                if not row.startswith("#"):
                    loc, name, disposition, _ = row.split("\t")
                    if loc in previous and disposition != "port":
                        print(f"descent stopped: {loc} {name} was port")
        counts, whys, by_name = validate(table, rows, cells, **kwargs)
        summary = f"{table}: {sum(counts.values())} rows, " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))
        if table == "closure":
            summary += "; " + ", ".join(f"{whys[w]} {w}" for w in WHYS)
            summary += f"; {len(by_name)} reached names; one hop by name inside {len(SCALA_FILES)} files; {LIMITS}"
        print(summary)
        if plants:
            plant_rows(table, rows, cells, kwargs)


def plant_rows(table, rows, cells, kwargs):
    i = next(i for i, row in enumerate(rows) if not row.startswith("#"))
    fields = rows[i].split("\t")

    def changed(column, text):
        copy = fields.copy()
        copy[column] = text
        return "\t".join(copy)

    def reject(label, reason, planted, inputs=kwargs):
        try:
            validate(table, planted, cells, **inputs)
        except ValueError as exc:
            required = (reason,) if isinstance(reason, str) else reason
            if not all(fragment in str(exc) for fragment in required):
                raise
            print(f"{table}: {label} rejected")
        else:
            raise ValueError(f"{table}: accepted {label} plant")

    reject("missing row", "missing row", rows[:i] + rows[i+1:])
    reject("stale row", "stale row", rows[:i] + [changed(1, "unknown_entry")] + rows[i+1:])
    reject("duplicate row", "duplicate row", rows + [rows[i]])
    replace = rows.copy()
    replace[i] = changed(2, "keep")
    reject("invalid disposition", "invalid disposition", replace)
    if table != "closure":
        return
    replace[i] = changed(2, "pin absent/check")
    reject("unknown pin", "unknown pin", replace)
    replace[i] = changed(2, "owner elsewhere")
    reject("unknown owner", "unknown owner", replace)
    port = next(row for row in rows if "\tport\t" in row)
    reject("not-reached for a port", "port and not-reached", rows + [port.replace("\tport\t", "\tnot-reached accessor\t")])
    excluded = next(row for row in rows if "\tnot-reached " in row)
    reject("unknown not-reached why", "invalid not-reached why",
           [re.sub(r"\tnot-reached [^\t]+", "\tnot-reached elsewhere", row) if row == excluded else row for row in rows])
    reject("missing dealiasKeepAnnots and dealias",
           ("core/Types.scala:1546 dealias", "core/Types.scala:1578 dealias", "core/Types.scala:1584 dealiasKeepAnnots"),
           [row for row in rows if row.startswith("#") or row.split("\t")[1] not in ("dealiasKeepAnnots", "dealias")])

    file = "core/Types.scala"
    for label, number, before, after, reason in (
        ("renamed isStable", 175, "def isStable(", "def isStableRenamed(", "missing Scala source anchor core/Types.scala:175 def isStable"),
        ("renamed widenSingleton", 1397, "def widenSingleton(", "def widenSingletonRenamed(", "missing Scala source anchor core/Types.scala:1397 def widenSingleton"),
        ("new call in port body", 1584, "dealias(KeepAnnots)", "dealias(KeepAnnots).dealiasKeepAnnotsAndOpaques",
         "missing row core/Types.scala:1610 dealiasKeepAnnotsAndOpaques"),
    ):
        copy = kwargs["sources"][file].copy()
        if before not in copy[number-1]:
            raise ValueError(f"no source for plant {file}:{number} {before}")
        copy[number-1] = copy[number-1].replace(before, after)
        reject(label, reason, rows, {"sources": kwargs["sources"] | {file: copy}})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    try:
        check(parser.parse_args().self_test)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(f"adaptation tables: {error}")
