"""What a program writes to its stderr in forms an engine also writes, each kind as two texts that differ in one
value. None of it is an engine's: a cell listed with every first text reads stale with any one second text. The
last kind is a real program of an application's named module that fails, whose frames the JDK itself writes."""
import os
import subprocess

from program_observation import jvm

TEXTS = {
    "a program's hex data": ("checksum=0xabcdef\n", "checksum=0xabcdf0\n"),
    "a program's identity-like text": ("user@abcde\n", "user@abcdf\n"),
    "a program's module frame": ("\tat my.application/owned.Main.first(Main.scala:17)\n",
                                 "\tat my.application/owned.Main.second(Main.scala:17)\n"),
    "a program's node: line": ("    at app (node:userA:1:1)\n", "    at app (node:userB:1:1)\n"),
    # Two forms of an engine's trace that no stream of the tables holds, so no rule: kept as a program's.
    "a program's bare node frame": ("    at node:x:1:2\n", "    at node:x:1:3\n"),
    "a program's shared-frame-like text": ("Error: app\n\t... 3 more\n", "Error: app\n\t... 4 more\n"),
    "a program's version-like text": ("Node.js v20.0.0\n", "Node.js v21.0.0\n"),
    "a program's panic-like text": ("thread 'main' (1) panicked at a.rs:1:2:\n", "thread 'main' (2) panicked at a.rs:3:4:\n"),
}
JPMS = "a JPMS program's frames"
KINDS = (*TEXTS, JPMS)

# The limit of tests/support/recorded_stderr.py: a program's own copy of a line an engine writes, but for the part
# that varies, is normalised as the engine's is. Each pair differs in that part alone, and the cell stays green.
COPIES = {
    "limit: a program's copy of a JDK frame": ("\tat java.base/java.lang.Thread.run(Thread.java:1)\n",
                                               "\tat java.base/java.lang.Thread.run(Thread.java:2)\n"),
    "limit: a program's copy of a node frame": ("    at f (node:internal/x:1:1)\n", "    at f (node:internal/x:2:2)\n"),
    "limit: a program's copy of node's closing line": ("    at f (/x.js:1:1)\n\nNode.js v20.0.0\n",
                                                       "    at f (/x.js:1:1)\n\nNode.js v21.0.0\n"),
}


# What the copies leave of the stream: the frame before node's closing line, which no rule takes.
COPIED = "    at f (/x.js:1:1)\n\n"


def copied(kind):
    """Every first copy, but the second of `kind`; the closing line last, where node writes it."""
    if kind and kind not in COPIES:
        raise ValueError(f"no copy {kind}")
    return "".join(pair[kind == name] for name, pair in COPIES.items()).encode()

# The environment variable through which a planted JVM finds the named module's classes.
MODULE = "TEQ_PLANT_MODULE"
SOURCES = {
    "module-info.java": "module my.application {}\n",
    "owned/Main.java": """package owned;

public class Main {
    static void first() { throw new IllegalStateException("planted"); }
    static void second() { throw new IllegalStateException("planted"); }
    public static void main(String[] args) {
        if (args[0].equals("first")) first(); else second();
    }
}
""",
}


def module(root):
    """The named module `my.application`, compiled into `root/classes` by the javac at hand."""
    for name, text in SOURCES.items():
        (root / "src" / name).parent.mkdir(parents=True, exist_ok=True)
        (root / "src" / name).write_text(text)
    subprocess.run(jvm("javac", "-d", root / "classes", *(root / "src" / name for name in SOURCES)), check=True,
                   timeout=60)
    return str(root / "classes")


# The text a stream ends with, where node's closing line stands, though after no trace of node's.
LAST = "a program's version-like text"


def written(kind, java):
    """Every first text, but the second of `kind`; then the stream of the named module's program, which fails in
    `second` for JPMS and in `first` otherwise; then the text of LAST."""
    if kind and kind not in KINDS:
        raise ValueError(f"no text {kind}")
    texts = {name: pair[kind == name] for name, pair in TEXTS.items()}
    method = "second" if kind == JPMS else "first"
    proc = subprocess.run(jvm(java, "--module-path", os.environ[MODULE], "--module", "my.application/owned.Main",
                               method), capture_output=True, timeout=30)
    if proc.returncode != 1 or f"\tat my.application/owned.Main.{method}(Main.java:".encode() not in proc.stderr:
        raise ValueError(f"the named module's program did not fail in {method}: {proc.stderr!r}")
    last = texts.pop(LAST)
    return "".join(texts.values()).encode() + proc.stderr + last.encode()
