#!/usr/bin/env python3
"""tests/watch-memory/allocating.py <teq arguments...>: a stand-in for the session the driver measures, which runs the
real teq (ALLOCATING_TEQ) as its child, passing its input and output through, and itself keeps ALLOCATING_MB of
memory per `build` line it passes for each kind ALLOCATING_KIND names (a space-separated list), touched and never
freed: `shared` (anonymous and shared, mmap's MAP_SHARED), `private` (anonymous and private) or `file` (a file of its
own, written through a shared mapping). The suite's plant (tests/watch-memory.sh, `measured`) holds the driver to
seeing that growth, whatever the kind; `--version` is the real teq's."""
import mmap
import os
import subprocess
import sys
import tempfile
import threading

real = os.environ["ALLOCATING_TEQ"]
if sys.argv[1:] == ["--version"]:
    os.execv(real, [real, "--version"])
size = int(os.environ.get("ALLOCATING_MB", "10")) * 1048576
kinds = os.environ.get("ALLOCATING_KIND", "shared").split()
child = subprocess.Popen([real, *sys.argv[1:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE)


def relay():
    for line in child.stdout:
        sys.stdout.buffer.write(line)
        sys.stdout.buffer.flush()


thread = threading.Thread(target=relay)
thread.start()
held = []
for line in sys.stdin.buffer:
    for kind in kinds if line.startswith(b"build ") and size else []:
        if kind == "file":
            f = tempfile.TemporaryFile()
            f.truncate(size)
            block = mmap.mmap(f.fileno(), size, flags=mmap.MAP_SHARED)
            held.append(f)
        else:
            block = mmap.mmap(-1, size, flags=(mmap.MAP_SHARED if kind == "shared" else mmap.MAP_PRIVATE) | mmap.MAP_ANONYMOUS)
        for offset in range(0, size, 4096):
            block[offset] = 1
        held.append(block)
    child.stdin.write(line)
    child.stdin.flush()
child.stdin.close()
thread.join(10)
sys.exit(child.wait(timeout=10))
