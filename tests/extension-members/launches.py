#!/usr/bin/env python3
"""tests/extension-members/launches.py [<file>...]: no runner of the table starts a JVM but through jvm.py. In run.py and
special.py (or the files given), a string literal that is `java`, `javap` or `scala-cli`, or a shell line launching one,
is a launch that bypasses the helper: each is printed with its line, and the check exits 1. Docstrings are not read."""
import ast, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
files = [Path(f) for f in sys.argv[1:]] or [HERE / "run.py", HERE / "special.py"]
HEADS = {"java", "javap", "javac", "scala-cli"}
SHELL = re.compile(r"(^|[\s;(|&])(java|javap|javac|scala-cli)(\s|$)")
found = []
for f in files:
    tree = ast.parse(f.read_text())
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            if n.value in HEADS or SHELL.search(n.value):
                found.append(f"{f.name}:{n.lineno}: {n.value[:80]!r}")
for x in found:
    print("launch outside jvm.py: " + x)
print(f"launches: {len(files)} files, {len(found)} outside jvm.py")
sys.exit(1 if found else 0)
