"""The plants of the census of the recorded streams (tests/support/normaliser_census.py) in a table's own judging run:
a program that writes a frame of a JDK module outside an engine's trace is red by the census, green when the
table's census.tsv lists its cell; a listed cell the census no longer names is red; a census that reads no stream,
or fails, is red, never a zero."""
from contextlib import nullcontext
from unittest.mock import patch

import normaliser_census

KINDS = ("census: a program's line outside a trace", "census: that cell listed", "census control",
         "census: a listed cell no longer named", "census: no stream read", "census: the census failing")
EMPTY = "cell\treason\n"


def failing(*args):
    raise ValueError("census: planted failure")


def plants(root, judged, control, tools, side="teq"):
    """`judged(suite, key, work, env)`: the table judging the one cell `key` of the scratch table `suite` with its
    census, as its own runs do: its exit and what it printed. `control`: that scratch table and cell, a program whose
    JVM's stderr holds no line of an engine's form outside a trace. `tools(directory, name, change)`: the environment
    in which the program's JVM is the real one with the change "frame", which writes a frame of java.base where the
    table's compared fields do not see it."""
    suite, key = control
    table = suite / "census.tsv"
    listed = EMPTY + f"{key}\tplanted: the program writes a frame of java.base\n"
    outside = f"census: {side}: {key} holds a line of an engine's form outside an engine's trace"
    no_stream = patch.object(normaliser_census.Census, "installed", lambda self: nullcontext(self))
    cases = ((KINDS[0], EMPTY, "frame", nullcontext(), 1, outside),
             (KINDS[1], listed, "frame", nullcontext(), 0, "GREEN"),
             (KINDS[2], EMPTY, None, nullcontext(), 0, "GREEN"),
             (KINDS[3], listed, None, nullcontext(), 1, f"census: {side}: {key} is listed"),
             (KINDS[4], EMPTY, None, no_stream, 1, f"census: {side}: read no stream"),
             (KINDS[5], EMPTY, None, patch.object(normaliser_census.Census, "note", failing), 1,
              "census: planted failure"))
    root.mkdir()
    try:
        for number, (kind, text, change, planted, status, reason) in enumerate(cases):
            table.write_text(text)
            work = root / f"plant {number}"
            env = tools(work / "tools", "java", change) if change else {}
            with planted:
                got, output = judged(suite, key, work / "run", env)
            # A red plant is red by the census alone.
            other = [line for line in output.splitlines() if line.startswith("FAIL ") and "census: " not in line]
            if got != status or reason not in output or other:
                raise ValueError(f"{kind}: expected exit {status} and {reason!r} alone, got {got}: {output}")
            print(f"plant {kind}: {output.splitlines()[-1]} (exit {got})")
            yield kind
    finally:
        table.write_text(EMPTY)
