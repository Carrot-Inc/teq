#!/usr/bin/env python3
"""tests/mill-export/held.py [--line] [--versions "<v>..."]: the Mill files tests/mill-export.sh needs, checked against
tests/mill-export/mill.txt (each file's sha256 there), one line each: `launcher <version> held|missing|differs <path>`
and `dist <version> held|missing|differs|unlisted <path or platform>` for each version asked (default every
distribution the file lists for this platform). Exits 0 where every one is held, 1 otherwise, and 2 where the file
lists a launcher's version, or a distribution's version and platform, twice, or holds a line of no known form.
`--line` prints one line instead, `<versions held>` or `none`, then the others' states (the machines' pre-flight
prints it as `mill ...`).
The launcher's directory is TEQ_MILL_CACHE (default ~/.cache/teq/mill), the distributions' MILL_DOWNLOAD_PATH (default
~/.cache/mill/download), as the script and the launcher read them."""
import hashlib, os, platform, sys

HERE = os.path.dirname(os.path.abspath(__file__))
home = os.path.expanduser("~")
launcher_dir = os.environ.get("TEQ_MILL_CACHE") or os.path.join(home, ".cache", "teq", "mill")
dist_dir = os.environ.get("MILL_DOWNLOAD_PATH") or os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(home, ".cache"), "mill", "download")
machine = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "aarch64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
here = f"{'mac' if sys.platform == 'darwin' else 'linux'}-{machine}"

args = sys.argv[1:]
one_line = "--line" in args
asked = None
if "--versions" in args:
    asked = args[args.index("--versions") + 1].split()

launchers, dists, seen = [], {}, set()
for line in open(os.path.join(HERE, "mill.txt")):
    parts = line.split()
    if not parts or parts[0].startswith("#"):
        continue
    if parts[0] == "launcher" and len(parts) == 4:
        key = ("launcher", parts[1])
    elif parts[0] == "dist" and len(parts) == 5:
        key = ("dist", parts[1], parts[2])
    else:
        print(f"tests/mill-export/mill.txt: a line of no known form: {line.rstrip()}")
        sys.exit(2)
    # one row per launcher version and per distribution's version and platform: a second, the same or another file,
    # is refused, never read in place of the first
    if key in seen:
        print(f"tests/mill-export/mill.txt lists {' '.join(key)} twice: one row each")
        sys.exit(2)
    seen.add(key)
    if key[0] == "launcher":
        launchers.append((parts[1], parts[2], parts[3]))
    else:
        dists.setdefault(parts[1], {})[parts[2]] = (parts[3], parts[4])
if not launchers or not dists:
    print("tests/mill-export/mill.txt names no launcher or no distribution")
    sys.exit(2)


def state(path, sha):
    if not os.path.isfile(path):
        return "missing"
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return "held" if h.hexdigest() == sha else "differs"


rows = []
for version, name, sha in launchers:
    path = os.path.join(launcher_dir, name)
    rows.append(("launcher", version, state(path, sha), path))
for version in asked if asked is not None else sorted(v for v in dists if here in dists[v]):
    if here not in dists.get(version, {}):
        rows.append(("dist", version, "unlisted", here))
        continue
    name, sha = dists[version][here]
    path = os.path.join(dist_dir, name)
    rows.append(("dist", version, state(path, sha), path))
if one_line:
    held = [v for kind, v, s, _ in rows if kind == "dist" and s == "held"]
    others = [f"{kind} {v} {s}" for kind, v, s, _ in rows if s != "held"]
    print(" ".join(held) if held else "none", end="")
    print(f" ({'; '.join(others)})" if others else "")
else:
    for kind, version, s, where in rows:
        print(f"{kind} {version} {s} {where}")
sys.exit(0 if all(s == "held" for _, _, s, _ in rows) else 1)
