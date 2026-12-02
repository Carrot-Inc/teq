#!/usr/bin/env python3
"""tests/support/tree_files.py [--self-test]: a tree's files, the same set in a repository and in a tree shipped
without one (a gate machine's mirror, `git archive`'s extract), for the checks that list the tree:
tests/support/reporter_ledgers.py's expectation census and tests/support/dirs_read.py's census of program directories.

In the repository that IS the tree (its toplevel the tree's root): the tracked files, so that a file the worktree
holds untracked (an editor's backup, a run's output) is not counted. Anywhere else: a walk of the tree following no
link that leaves out, at any depth, .git, out/ and target/ (the runs' and the builds') and every other directory the
tree's root .gitignore ignores as a directory: by its name at any depth (`name/`: a builder's .scala-build/, python's
__pycache__/) or by its path from the root (`a/b/`, `/a/`). The same rule is written twice in shell, for what they
ship rather than what they count: tests/gate-scripts.sh's landing (this tree's files in a repository of its own) and
tests/gate-agent/sync.sh (a tree's tracked and untracked files but what git ignores, mirrored to a machine).

listing(root, select, untracked_too=False): the files `select` keeps (it is given each file's path from the root,
with `/`). In the repository the walk is taken too: a tracked file kept that the walk would not list is an error (a
machine's tree would differ), and with untracked_too so is a kept file the walk lists that is not tracked (the sync
ships it, and the walk on the machine counts it). An empty selection is an error, never a listing that agrees with
an empty record. --self-test plants trees: a repository and its archive extracted with no repository, untracked
files, the walk's left-out directories, a tree inside another repository's work tree, empty trees."""
import os
import re
import subprocess
import sys
from pathlib import Path


class ListingError(Exception):
    pass


def walk_left_out(root):
    """The directories the walk leaves out: ({names at any depth}, {paths from the root})."""
    names, paths = {".git", "out", "target"}, set()
    ignore = Path(root) / ".gitignore"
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


def tracked_files(root):
    """The tracked files when `root` is a repository's own toplevel, else None (no git, not a repository, or a
    repository whose toplevel is elsewhere: a tree shipped under another work tree is not that work tree's)."""
    try:
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=root, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if top.returncode != 0 or Path(top.stdout.strip()).resolve() != Path(root).resolve():
        return None
    listing_ = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, timeout=60)
    if listing_.returncode != 0:
        raise ListingError(f"git ls-files failed in the repository {root}: {listing_.stderr.decode(errors='replace').strip()}")
    return [f for f in listing_.stdout.decode("utf-8", "surrogateescape").split("\0") if f]


def walked_files(root):
    root = Path(root)
    names, paths = walk_left_out(root)
    out = []
    for top, dirs, files in os.walk(root, followlinks=False):
        rel = Path(top).relative_to(root)
        dirs[:] = [d for d in dirs if d not in names and (rel / d).as_posix() not in paths]
        out += [(rel / f).as_posix() if rel != Path(".") else f for f in files if f != ".git"]
    return out


def listing(root, select, untracked_too=False):
    """(how the tree was listed, [the files select keeps])."""
    tracked = tracked_files(root)
    walked = [f for f in walked_files(root) if select(f)]
    if tracked is None:
        files, how = walked, "a walk of a tree with no repository of its own"
    else:
        files, how = [f for f in tracked if select(f)], "the repository's tracked files"
        unwalked = sorted(set(files) - set(walked))
        if unwalked:
            raise ListingError("tracked files a tree with no repository would not list: " + ", ".join(unwalked[:20])
                               + (" ..." if len(unwalked) > 20 else ""))
        if untracked_too:
            untracked = sorted(set(walked) - set(files))
            if untracked:
                raise ListingError("files the repository does not track, which a machine's tree holds and counts "
                                   "(tests/gate-agent/sync.sh ships them): " + ", ".join(untracked[:20])
                                   + (" ..." if len(untracked) > 20 else ""))
    if not files:
        raise ListingError(f"the listing of {root} kept no file ({how})")
    return how, sorted(files)


def self_test():
    import io
    import shutil
    import tempfile
    import zipfile

    def plant(root, files):
        for f, text in files.items():
            (root / f).parent.mkdir(parents=True, exist_ok=True)
            (root / f).write_text(text)

    def red(root, says, **kw):
        try:
            listing(root, lambda f: f.endswith(".check"), **kw)
        except ListingError as e:
            assert says in str(e), (root, str(e))
            return
        raise AssertionError(f"the listing of {root} is not red")

    checks = lambda f: f.endswith(".check")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        bare = tmp / "bare"
        plant(bare, {".gitignore": "# a/\n/anchored/\nsite/made/\nbuilt/\n*.log\n", "tests/a.check": "x", "tests/one.txt": "x",
                     "out/run/b.check": "x", "target/c.check": "x", "tests/sub/.git/d.check": "x", "tests/sub/out/e.check": "x",
                     "tests/built/f.check": "x", "anchored/g.check": "x", "tests/anchored/h.check": "x",
                     "site/made/i.check": "x", "a/j.check": "x"})
        how, got = listing(bare, checks)
        assert how.startswith("a walk") and got == ["a/j.check", "tests/a.check", "tests/anchored/h.check"], (how, got)
        (tmp / "empty").mkdir()
        red(tmp / "empty", "kept no file")
        git = shutil.which("git")
        if git is None:
            print("tree-files self-test: a tree with no repository walked as planted, an empty tree red; no git here: "
                  "the repository's cells did not run")
            return 0
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        cfg = ["-c", "user.name=tree-files", "-c", "user.email=tree-files@localhost", "-c", "commit.gpgsign=false"]
        repo = tmp / "repo"
        plant(repo, {".gitignore": "out/\n", "tests/a.check": "x", "tests/one.txt": "x"})
        for args in (["init", "-q"], ["add", "-A"], [*cfg, "commit", "-q", "-m", "the tree"]):
            subprocess.run([git, *args], cwd=repo, check=True, env=env, capture_output=True)
        plant(repo, {"tests/new.check": "x", "tests/a.check~": "x", "out/run/b.check": "x"})
        how, got = listing(repo, checks)
        assert how.startswith("the repository") and got == ["tests/a.check"], (how, got)
        red(repo, "which a machine's tree holds and counts (tests/gate-agent/sync.sh ships them): tests/new.check", untracked_too=True)
        archive = subprocess.run([git, "archive", "--format=zip", "HEAD"], cwd=repo, check=True, env=env, capture_output=True).stdout
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            z.extractall(tmp / "shipped")
        assert listing(tmp / "shipped", checks) == ("a walk of a tree with no repository of its own", got)
        # a tree shipped inside another repository's work tree is walked, not listed by that repository
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            z.extractall(repo / "inner")
        assert listing(repo / "inner", checks) == ("a walk of a tree with no repository of its own", got)
        plant(repo, {"target/c.check": "x"})
        subprocess.run([git, "add", "-f", "target/c.check"], cwd=repo, check=True, env=env, capture_output=True)
        red(repo, "a tree with no repository would not list: target/c.check")
    print("tree-files self-test: a repository equal to its archive with no repository, its untracked file not counted "
          "(and red where asked), a tree inside its work tree walked, the walk's directories as planted, a tracked file "
          "the walk misses red, an empty tree red")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    print("usage: tests/support/tree_files.py --self-test", file=sys.stderr)
    sys.exit(2)
