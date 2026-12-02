#!/usr/bin/env python3
"""reporter_ledgers.py --check | --write [--span-census <sites.tsv>]: the reporter contract's generated ledgers
(tests/reporter-contract/README.md, "Ledgers"), each keyed by FILE and FUNCTION (never by line, so that an edit
elsewhere in a file does not move them):

- ledgers/deciders.tsv: every function of src/ that calls one of the reporter's deciders or raw readers (`DECIDERS`),
  with the callee and how many calls: the closure of what step 4 adopts or deletes. A new caller, or one gone, is a
  change of the ledger: --check fails and names it;
- ledgers/printer-sites.tsv: every function of src/ that calls the type printer (`show`, `show_pair` on the typer's
  worker), how many calls, and whether it also reports: step 2's message representation sites;
- ledgers/span-sites.tsv: the producers the span census measured (2 Dec 2026, master 22077bcd5c: witnessed pairs,
  equal, start differs, end differs, unwitnessed errors), each mapped to its function: step 2's span sites; --check
  verifies that each function still exists (the census itself is a measurement, not re-run here);
- ledgers/expectations.tsv: every tracked expectation file that pins two or more diagnostic headers, with its count
  and its class (active compiler expectation, pending, fix-lint, capture): step 6's migration list; a file new to the
  census or gone from it fails --check until it is classified.
--self-test plants a caller, a printer call and an unclassified expectation and finds each, and the census's listing
on planted trees (a repository against its archive, untracked files, the walk's left-out directories, empty trees)."""
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGERS = ROOT / "tests" / "reporter-contract" / "ledgers"
# The reporter's deciders and the raw readers step 4 replaces or contracts (the reporter page, section 2 and M6/M7).
DECIDERS = ("report_from", "report_diags", "report_new_diags", "render_shown", "render_ranked", "presented_from",
            "hidden_inlined", "typer_failed", "typing_failed", "attempt_told_error", "failed_since", "has_errors",
            "error_count", "fails", "errors_found", "flush_infos", "yielding", "error_yielding_by", "error_covers",
            "report_at_class", "history_mismatch", "history")
CALL = re.compile(r"(?<![A-Za-z0-9_])(?:[A-Za-z_][A-Za-z0-9_]*\s*\.\s*)?(" + "|".join(DECIDERS) + r")\s*\(")
# A raw count read: the records' length taken as a mark or a delta.
RAW_COUNT = re.compile(r"diags\s*\.\s*items\s*\.\s*len\s*\(")
PRINTER = re.compile(r"(?<![A-Za-z_.)])(self|t|w|typer)\.(show|show_pair)\(")
REPORTS = re.compile(r"\b(error|error_by|error_at|warn|warning|warn_by|late_error|late_error_of|report_at_class|"
                     r"given_failure_error|inline_val_error|error_yielding_by|migration|feature_warning|deprecation)\w*\(")
FN = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:const\s+)?(?:unsafe\s+)?(?:extern\s+\"C\"\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)")
HEADER = re.compile(r"^(?:[^\n ]*\.(?:scala|sc):\d+:\d+: (?:error|warning|migration warning|info):|(?:error|warning|info):|"
                    r"-- (?:\[E\d+\] )?(?:[^:\n]*?(?:Error|Warning)|Info):)", re.M)


def functions(text):
    """(function name, its body text) for each `fn` of a Rust file; a body runs to the next `fn` line."""
    lines = text.split("\n")
    starts = [(i, m.group(1)) for i, l in enumerate(lines) for m in [FN.match(l)] if m]
    for k, (i, name) in enumerate(starts):
        end = starts[k + 1][0] if k + 1 < len(starts) else len(lines)
        # The declaration line is the body's first line: a function written on one line keeps its calls.
        yield name, "\n".join(lines[i:end] if k + 1 < len(starts) else lines[i:]), i


def rust_files(root):
    return sorted(p for p in (root / "src").rglob("*.rs"))


def deciders(root):
    rows = Counter()
    for p in rust_files(root):
        for name, body, _ in functions(p.read_text(errors="replace")):
            for m in CALL.finditer(body):
                if m.group(1) != name:
                    rows[str(p.relative_to(root)), name, m.group(1)] += 1
            for _ in RAW_COUNT.finditer(body):
                rows[str(p.relative_to(root)), name, "diags.items.len"] += 1
            if name in DECIDERS:
                rows[str(p.relative_to(root)), name, "(its definition)"] += 1
    return [f"{f}\t{fn}\t{callee}\t{n}" for (f, fn, callee), n in sorted(rows.items())]


def printer_sites(root):
    rows = []
    for p in rust_files(root):
        rel = p.relative_to(root)
        if rel.parts[1] in ("fix", "native", "task", "tasty") or p.name in ("show.rs", "tree_text.rs"):
            continue
        for name, body, _ in functions(p.read_text(errors="replace")):
            n = len(PRINTER.findall(body))
            if n:
                rows.append(f"{rel}\t{name}\t{n}\t{'reports' if REPORTS.search(body) else '-'}")
    return rows


def function_at(root, site):
    """The function a `src/file.rs:line` site stands in."""
    path, _, line = site.rpartition(":")
    best = None
    for name, _, i in functions((root / path).read_text(errors="replace")):
        if i + 1 <= int(line):
            best = name
    return path, best


def span_sites(root, census):
    rows = Counter()
    data = {}
    for line in Path(census).read_text().splitlines():
        if line.startswith("#"):
            continue
        site, records, pairs, equal, start, end, unwitnessed = line.split("\t")
        key = function_at(root, site)
        old = data.get(key, [0, 0, 0, 0, 0, 0])
        data[key] = [a + int(b) for a, b in zip(old, (records, pairs, equal, start, end, unwitnessed))]
    return [f"{f}\t{fn}\t" + "\t".join(map(str, v)) for (f, fn), v in sorted(data.items())]


# The tree's files, the same set in a repository and in a tree shipped without one (a gate machine's mirror, `git
# archive`'s extract): in the repository that IS the tree (its toplevel the tree's root), the tracked files, so that a
# file the worktree holds untracked (an editor's backup, a run's output) is not an expectation; anywhere else, a walk
# of the tree following no link that leaves out, at any depth, .git, out/ and target/ (the runs' and the builds', this
# line's own run directory among them: the gate's precedent, tests/gate-scripts.sh's landing and
# tests/gate-agent/sync.sh) and every other directory the tree's root .gitignore ignores as a directory: by its name
# at any depth (`name/`: a builder's .scala-build/, python's __pycache__/) or by its path from the root (`a/b/`,
# `/a/`). In the repository the walk is taken too and must find every tracked expectation, so that one under a
# directory the walk leaves out is red here before it differs there. A run's output elsewhere that holds two headers
# is listed by the walk and is red as an unclassified expectation, by its name.
def walk_left_out(root):
    names, paths = {".git", "out", "target"}, set()
    ignore = root / ".gitignore"
    for line in (ignore.read_text(errors="replace").splitlines() if ignore.is_file() else []):
        line = line.strip()
        if not line.endswith("/") or re.search(r"[*?\[\\!#]", line) or not line.strip("/"):
            continue
        body = line[:-1]
        if "/" in body:
            paths.add(body.lstrip("/"))
        else:
            names.add(body)
    return names, paths


class CensusError(Exception):
    pass


def tracked_files(root):
    """The tracked files when `root` is a repository's own toplevel, else None (no git, not a repository, or a
    repository whose toplevel is elsewhere: a tree shipped under another work tree is not that work tree's)."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != Path(root).resolve():
        return None
    listing = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, timeout=60)
    if listing.returncode != 0:
        raise CensusError(f"git ls-files failed in the repository {root}: {listing.stderr.decode(errors='replace').strip()}")
    return [f for f in listing.stdout.decode("utf-8", "surrogateescape").split("\0") if f]


def walked_files(root):
    names, paths = walk_left_out(root)
    out = []
    for top, dirs, files in os.walk(root, followlinks=False):
        rel = Path(top).relative_to(root)
        dirs[:] = [d for d in dirs if d not in names and (rel / d).as_posix() not in paths]
        out += [(rel / f).as_posix() if rel != Path(".") else f for f in files if f != ".git"]
    return out


def census_of(root, files):
    out = {}
    for f in files:
        p = root / f
        if p.suffix not in (".check", ".expected", ".stderr", ".out", ".txt") or p.is_symlink() or not p.is_file():
            continue
        try:
            n = len(HEADER.findall(p.read_text()))
        except (UnicodeError, OSError):
            continue
        if n >= 2:
            out[f] = n
    return out


def expectation_census(root):
    """(how the tree was listed, {file: diagnostic headers}); an empty listing or an empty census is an error, never
    a census that agrees with an empty ledger."""
    tracked = tracked_files(root)
    walked = walked_files(root)
    files, how = (tracked, "the repository's tracked files") if tracked is not None else (walked, "a walk of a tree with no repository of its own")
    if not files:
        raise CensusError(f"the expectation census listed no file in {root} ({how})")
    out = census_of(root, files)
    if not out:
        raise CensusError(f"the expectation census found no expectation file in {root} ({how}, {len(files)} files)")
    if tracked is not None:
        unwalked = sorted(set(out) - set(census_of(root, walked)))
        if unwalked:
            raise CensusError("tracked expectations a tree with no repository would not list: " + ", ".join(unwalked))
    return how, out


def expectations(root):
    kept = {}
    path = LEDGERS / "expectations.tsv"
    if path.exists():
        for line in path.read_text().splitlines()[1:]:
            f, n, cls = line.split("\t")
            kept[f] = cls
    how, now = expectation_census(root)
    print(f"reporter-ledgers: the expectation census listed {how}: {len(now)} expectation files")
    return [f"{f}\t{n}\t{kept.get(f, 'UNCLASSIFIED')}" for f, n in sorted(now.items())]


HEADS = {"deciders.tsv": "# file\tfunction\tcallee\tcalls",
         "printer-sites.tsv": "# file\tfunction\ttype printer calls\talso reports",
         "span-sites.tsv": "# file\tfunction\trecords\twitnessed pairs\tequal\tstart differs\tend differs\tunwitnessed errors",
         "expectations.tsv": "# file\tdiagnostic headers\tclass"}


def generated(root):
    return {"deciders.tsv": deciders(root), "printer-sites.tsv": printer_sites(root), "expectations.tsv": expectations(root)}


# The places the reporter page (edition 2: section 0, M6, M7) names as deciders, readers or consumers, each by file and
# function: each must be a row of deciders.tsv or of named.tsv (a place no callee above catches: a sort of the answer,
# a raw admission), so that the closure the page claims is the closure the ledger holds.
NAMED_PLACES = [("src/source.rs", "report_from"), ("src/source.rs", "typer_failed"), ("src/main.rs", "compile"),
                ("src/main.rs", "answer_diagnostics"), ("src/watch.rs", "check_report"), ("src/watch.rs", "render_check_one"),
                ("src/typer/mod.rs", "report_new_diags"), ("src/typer/mod.rs", "flush_infos"),
                ("src/typer/state.rs", "attempt_told_error"), ("src/typer/quoted.rs", "typing_suspends"),
                ("src/typer/quoted.rs", "run_macro_settling"), ("src/typer/check.rs", "type_secondary_ctor"),
                ("src/typer/expr.rs", "check_case_class_in_inline"), ("src/typer/infix.rs", "error_covers"),
                ("src/typer/resolve.rs", "set_deferred_mirror_parent"), ("src/typer/loader/mod.rs", "load_everything"),
                ("src/emit/admit.rs", "admit"), ("src/main.rs", "run_interp"), ("src/typer/inlining.rs", "typing_failed"),
                ("src/typer/merge.rs", "history_mismatch")]


def predictions(root):
    """The seven cells' events are a WANT: pending until the oracle's capture holds them. Before the capture lands this
    reports the predictions as unconfirmed; once it exists, a wanted cell without its events in it fails, and each
    prediction is to be named confirmed or refuted against it (the comparison is written with the capture's form)."""
    wants = [l.split("\t")[0] for l in (LEDGERS / "wants.tsv").read_text().splitlines()[1:]]
    predicted = {l.split("\t")[0] for l in (LEDGERS / "predictions-events.tsv").read_text().splitlines() if not l.startswith("#")}
    bad = [] if set(wants) == predicted else [f"wants.tsv and predictions-events.tsv name other cases: {sorted(set(wants) ^ predicted)}"]
    capture = root / "tests" / "run-presents" / "scalac.jsonl"
    if not capture.exists():
        print(f"reporter-ledgers: {len(wants)} cases want the oracle's events; its capture is not in the tree: "
              "their predictions neither confirmed nor refuted")
        return bad
    held = capture.read_text()
    for w in wants:
        if f'"{w}"' not in held:
            bad.append(f"wants.tsv: {w}: the reporter's events are the oracle's capture, and it holds none for this case")
    bad.append("predictions-events.tsv: the oracle's capture is present; compare each prediction with it (confirmed or refuted)")
    return bad


def check(root):
    bad = predictions(root)
    rows = {tuple(l.split("\t")[:2]) for l in (LEDGERS / "deciders.tsv").read_text().splitlines()[1:]}
    named = {tuple(l.split("\t")[:2]) for l in (LEDGERS / "named.tsv").read_text().splitlines()[1:]}
    for f, fn in named:
        if not any(name == fn for name, _, _ in functions((root / f).read_text(errors="replace"))):
            bad.append(f"named.tsv: {f} {fn} no longer exists")
    for place in NAMED_PLACES:
        if place not in rows and place not in named:
            bad.append(f"a place the page names is in no ledger: {place[0]} {place[1]}")
    roles = {l.split("\t")[0] for l in (LEDGERS / "roles.tsv").read_text().splitlines()[1:]}
    for callee in {l.split("\t")[2] for l in (LEDGERS / "deciders.tsv").read_text().splitlines()[1:]}:
        if callee not in roles:
            bad.append(f"roles.tsv: no role for {callee}")
    for name, rows in generated(root).items():
        kept = (LEDGERS / name).read_text().splitlines()
        if kept[:1] != [HEADS[name]]:
            bad.append(f"{name}: header")
        diff = sorted(set(rows) ^ set(kept[1:]))
        if diff:
            bad.append(f"{name}: {len(diff)} rows differ, first: {diff[0]}")
        if name == "expectations.tsv" and any(r.endswith("\tUNCLASSIFIED") for r in rows):
            bad.append("expectations.tsv: an expectation file is not classified")
    for line in (LEDGERS / "span-sites.tsv").read_text().splitlines()[1:]:
        f, fn = line.split("\t")[:2]
        if fn == "None" or not any(name == fn for name, _, _ in functions((root / f).read_text(errors="replace"))):
            bad.append(f"span-sites.tsv: {f} {fn} no longer exists")
    return bad


def self_test(root):
    text = "fn a(&mut self) {\n    let m = self.show(t);\n    self.error(span, m);\n    self.diags.typer_failed();\n}\nfn b() {\n    x.show(e);\n}\n"
    fs = list(functions(text))
    assert [n for n, _, _ in fs] == ["a", "b"], fs
    assert [m.group(1) for m in CALL.finditer(fs[0][1])] == ["typer_failed"]
    assert len(PRINTER.findall(fs[0][1])) == 1 and not PRINTER.findall(fs[1][1]) and REPORTS.search(fs[0][1])
    assert len(HEADER.findall("A.scala:1:2: error: x\n-- Warning: B.scala:1:1 ---\n")) == 2
    # A caller on its declaration line is found as its multi-line twin is.
    one = list(functions("fn review_probe(d: &Diagnostics) -> bool { d.has_errors() }\n"))
    two = list(functions("fn review_probe(d: &Diagnostics) -> bool {\n    d.has_errors()\n}\n"))
    assert [m.group(1) for m in CALL.finditer(one[0][1])] == ["has_errors"] == [m.group(1) for m in CALL.finditer(two[0][1])], (one, two)
    listing_self_test()
    print("reporter-ledgers self-test: a caller, a printer call, a reporting function, two headers, and a one-line caller and its multi-line twin found as planted")


def listing_self_test():
    """The census's listing on planted trees: a repository's census equals its commit's archive extracted with no
    repository; a worktree's untracked expectation, its editor's backup and its out/ are not counted; a tree with no
    repository leaves out .git, out/, target/ and the root .gitignore's directories, by name at any depth or by path
    from the root, and no other; a tracked expectation under target/ is red in the
    repository; an empty tree, and a tree holding no expectation, are red."""
    import io, shutil, tempfile, zipfile
    two = "A.scala:1:2: error: x\nB.scala:3:4: warning: y\n"

    def plant(root, files):
        for f, text in files.items():
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_text(text)

    def red(root, says):
        try:
            expectation_census(root)
        except CensusError as e:
            assert says in str(e), (root, str(e))
            return
        raise AssertionError(f"the census of {root} is not red")

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        bare = tmp / "bare"
        plant(bare, {".gitignore": "# a/\n/anchored/\nsite/made/\nbuilt/\n*.log\n", "tests/a.check": two,
                     "tests/one.txt": "error: only one\n", "out/run/b.check": two, "target/c.check": two,
                     "tests/sub/.git/d.check": two, "tests/sub/out/e.check": two, "tests/built/f.check": two,
                     "anchored/g.check": two, "tests/anchored/h.check": two, "site/made/i.check": two, "a/j.check": two})
        how, got = expectation_census(bare)
        assert how.startswith("a walk") and got == {"tests/a.check": 2, "tests/anchored/h.check": 2, "a/j.check": 2}, (how, got)
        (tmp / "empty").mkdir()
        red(tmp / "empty", "listed no file")
        plant(tmp / "none", {"tests/one.txt": "error: only one\n"})
        red(tmp / "none", "found no expectation file")
        git = shutil.which("git")
        if git is None:
            print("reporter-ledgers self-test: the census's listing: a tree with no repository walked as planted, empty trees red; "
                  "no git here: the repository's cells did not run")
            return
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        cfg = ["-c", "user.name=ledgers", "-c", "user.email=ledgers@localhost", "-c", "commit.gpgsign=false"]
        repo = tmp / "repo"
        plant(repo, {".gitignore": "out/\n", "tests/a.check": two, "tests/one.txt": "error: only one\n"})
        for args in (["init", "-q"], ["add", "-A"], [*cfg, "commit", "-q", "-m", "the tree"]):
            subprocess.run([git, *args], cwd=repo, check=True, env=env, capture_output=True)
        plant(repo, {"tests/new.check": two, "tests/a.check~": two, "out/run/b.check": two})
        how, got = expectation_census(repo)
        assert how.startswith("the repository") and got == {"tests/a.check": 2}, (how, got)
        archive = subprocess.run([git, "archive", "--format=zip", "HEAD"], cwd=repo, check=True, env=env, capture_output=True).stdout
        shipped = tmp / "shipped"
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            z.extractall(shipped)
        assert expectation_census(shipped) == ("a walk of a tree with no repository of its own", got), expectation_census(shipped)
        # A tree shipped inside another repository's work tree is walked, not listed by that repository.
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            z.extractall(repo / "inner")
        assert expectation_census(repo / "inner") == ("a walk of a tree with no repository of its own", got), expectation_census(repo / "inner")
        plant(repo, {"target/c.check": two})
        subprocess.run([git, "add", "-f", "target/c.check"], cwd=repo, check=True, env=env, capture_output=True)
        red(repo, "a tree with no repository would not list: target/c.check")
        print("reporter-ledgers self-test: the census's listing: a repository equal to its archive with no repository, its "
              "untracked expectation not counted, a tree inside its work tree walked, the walk's directories as planted, a tracked one the walk misses red, empty trees red")


def main():
    root = ROOT
    if "--self-test" in sys.argv:
        self_test(root)
        return 0
    if "--write" in sys.argv:
        LEDGERS.mkdir(parents=True, exist_ok=True)
        try:
            rows = generated(root)
        except CensusError as e:
            print("reporter-ledgers: " + str(e))
            return 1
        if "--span-census" in sys.argv:
            rows["span-sites.tsv"] = span_sites(root, sys.argv[sys.argv.index("--span-census") + 1])
        for name, r in rows.items():
            (LEDGERS / name).write_text(HEADS[name] + "\n" + "\n".join(r) + "\n")
            print(f"reporter-ledgers: wrote {name}: {len(r)} rows")
        return 0
    self_test(root)
    try:
        bad = check(root)
    except CensusError as e:
        print("reporter-ledgers: " + str(e))
        return 1
    for b in bad:
        print("reporter-ledgers: " + b)
    print(f"reporter-ledgers: {len(HEADS)} ledgers, {len(bad)} differences")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
