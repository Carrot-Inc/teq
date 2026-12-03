#!/usr/bin/env python3
"""tests/support/fixture_readers.py [--self-test]: every script of the tree that reads a test's jars goes through
jars.sh's one rule (jars_require, tests/support/jars.sh), so that a jar of the tree's own builders that is not there
ends its suite by name, and no reader decides that for itself.

Over the tree's scripts under tests/ and bench/ (.sh, .py, .scala; tests/support/jars.sh itself apart), listed by
tests/support/tree_files.py:
- NO TEST OF JARS_MISSING: a script that tests the list itself (`[ -n "$JARS_MISSING" ]`, `[ -z ...]`, `-n "${...}"`,
  `if JARS_MISSING`) decides a missing jar by its own words, which is how a fixture the tree failed to build became a
  skip. JARS_MISSING written into a message is no test.
- EVERY READER OF jars_of CALLS jars_require: a script that calls `jars_of` and never `jars_require` reads the class
  path whatever jars_of found.
Each failing script is named with its line. Exit 0 when none, 1 when any; --self-test plants each kind.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tree_files import listing  # noqa: E402

SUFFIXES = (".sh", ".py", ".scala")
HELPERS = "tests/support/jars.sh"
TEST = re.compile(r'\[\[?\s*-[nz]\s+"?\$\{?JARS_MISSING|\$\{JARS_MISSING:[-+?]|\bif\s+\$JARS_MISSING')
CALLS_JARS_OF = re.compile(r'\bjars_of\b')
CALLS_REQUIRE = re.compile(r'\bjars_require\b')


def problems(name, text):
    out = []
    if name == HELPERS or name == "tests/support/fixture_readers.py":
        return out
    for i, line in enumerate(text.splitlines(), 1):
        if TEST.search(line):
            out.append(f"{name}:{i}: a test of JARS_MISSING of its own (call jars_require): {line.strip()[:120]}")
    # A Python reader takes jars_of from tests/support/case_jars.py, whose shell runs jars_require itself.
    through_helper = name.endswith(".py") and re.search(r"^from case_jars import .*\bjars_of\b|^import case_jars\b", text, re.M)
    if CALLS_JARS_OF.search(text) and not CALLS_REQUIRE.search(text) and not through_helper:
        out.append(f"{name}: calls jars_of and never jars_require")
    return out


def check(root):
    found = []
    _how, names = listing(root, scripts)
    for name in names:
        try:
            text = (root / name).read_text(errors="replace")
        except OSError:
            continue
        found += problems(name, text)
    return found


def scripts(p):
    return (p.startswith("tests/") or p.startswith("bench/")) and p.endswith(SUFFIXES)


def self_test():
    red = green = 0
    plants = [
        ("tests/run.sh", '  jars_of "$src"\n  jars_require "$name" || true\n  if [ -n "$JARS_MISSING" ]; then\n', 1),
        ("tests/x.sh", '  [ -z "$JARS_MISSING" ] || { skip; return 0; }\n  jars_require x\n', 1),
        ("tests/y.sh", '  jars_of "$src"\n  cp=$JARS_CP\n', 1),
        ("tests/z.sh", '  jars_of "$src"\n  if ! jars_require "$name"; then\n    echo "skip $name: not in the coursier cache:$JARS_MISSING"\n  fi\n', 0),
        (HELPERS, '  [ -n "${JARS_MISSING:-}" ]\n', 0),
        ("tests/support/a.py", 'from case_jars import jars_of\ncp = jars_of(src, "jvm")\n', 0),
        ("tests/support/b.py", 'def jars_of(src):\n    return run(["bash", "-c", "jars_of " + src])\n', 1),
    ]
    for name, text, want in plants:
        got = len(problems(name, text))
        if (got > 0) != (want > 0):
            print(f"fixture-readers self-test FAILED: {name}: {got} problems, {want} wanted")
            return 1
        red += want > 0
        green += want == 0
    print(f"fixture-readers self-test: plants: red {red}, green {green}")
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    found = check(ROOT)
    for f in found:
        print("FAIL fixture-readers: " + f)
    how, names = listing(ROOT, scripts)
    print(f"fixture-readers: {len(names)} scripts ({how}) of tests/ and bench/, every reader of a test's jars through jars_require; {len(found)} failed")
    sys.exit(1 if found else 0)
