"""The last module is the client, with its predecessors on its class path."""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
NAMED = frozenset("""
    calibration nestedaccessordollars literalaccessor outersuper accessorbyname
    tupleselectioncast inlineoverloadsnamed erasurearity23 erasureprefixbound iarray_ops
""".split())
CROSS_PRODUCTS = NAMED | {
    "cal-26", "cal-39-nested", "cal-49", "cal-50-results",
    "s43-39", "s43-40", "s43-40-companion", "s43-53", "s43-54",
}


def fixtures():
    result = {}
    for family in (ROOT / "tests/modules", HERE / "cases", HERE / "rows"):
        for path in sorted(family.glob("*/")):
            if not path.is_dir():
                continue
            if path.name in result:
                raise ValueError(f"duplicate fixture {path.name}")
            result[path.name] = path
    if missing := NAMED - result.keys():
        raise ValueError(f"missing fixture {sorted(missing)}")
    return result


def prepare(path, work):
    if (path / "generate.py").is_file():
        target = work / "sources"
        shutil.copytree(path, target)
        subprocess.run([sys.executable, path / "generate.py", target], check=True, timeout=90)
        path = target
    modules = [m for m in ("a", "b", "c") if (path / m).is_dir()]
    if modules == ["a"] and (path / "main").is_dir():
        modules.append("main")
    if len(modules) < 2:
        raise ValueError(f"{path.name}: missing producer or client")
    return path, modules


def sources(path, module):
    files = sorted((path / module).rglob("*.scala"))
    if not files:
        raise ValueError(f"no sources in {path / module}")
    return files


def digest(files, root):
    h = hashlib.sha256()
    for path in sorted(files):
        data = path.read_bytes()
        h.update(str(path.relative_to(root)).encode() + b"\0" + str(len(data)).encode() + b"\0" + data)
    return h.hexdigest()
