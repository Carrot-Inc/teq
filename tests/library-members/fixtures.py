"""The last module is the client, with its predecessors on its class path."""
import hashlib
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests/support"))
import program_observation  # noqa: E402

# A fixture's generator writes a few source files.
GENERATE_SECONDS = 90
NAMED = frozenset("""
    calibration nestedaccessordollars literalaccessor outersuper accessorbyname
    tupleselectioncast inlineoverloadsnamed erasurearity23 erasureprefixbound iarray_ops
""".split())
CROSS_PRODUCTS = NAMED | {
    "cal-26", "cal-39-nested", "cal-49", "cal-50-results",
    "s43-39", "s43-40", "s43-40-companion", "s43-53", "s43-54",
}


def fixtures(suite=HERE):
    """Locate recorded names without traversing the modules directory."""
    from audit import verdicts
    names = {p.stem for p in (suite / "records").glob("*.jsonl")}
    if not names:
        raise ValueError("empty fixture population")
    own = {}
    for family in (suite / "cases", suite / "rows"):
        for path in family.iterdir():
            if path.is_dir():
                if path.name in own:
                    raise ValueError(f"duplicate fixture {path.name}")
                own[path.name] = path
    audit = {n for row in verdicts(suite) for n in row["fixtures"].split(",") if n != "-"}
    if missing := (NAMED | audit | own.keys()) - names:
        raise ValueError(f"missing fixture record: {sorted(missing)}: "
                         f"tests/library-members/run.sh --record {' '.join(sorted(missing))}")
    modules = suite.parent / "modules"
    return {name: own[name] if name in own else modules / name for name in sorted(names)}


def sample(cases, suite=HERE):
    from audit import verdicts
    modules = sorted(n for n, p in cases.items() if p.parent == suite.parent / "modules")
    selected = {*NAMED, "exportgiven", *modules[::256]}
    selected.update(n for row in verdicts(suite) for n in row["fixtures"].split(",") if n != "-")
    return {n: p for n, p in cases.items() if n in selected or p.parent == suite / "rows"}


def check_paths(cases, suite=HERE):
    modules = suite.parent / "modules"
    for name, path in cases.items():
        if not path.is_dir():
            raise ValueError(f"missing recorded fixture {name}, a record file of no directory {path}: "
                             f"tests/library-members/run.sh --record {name}")
        if path.parent != modules and (modules / name).is_dir():
            raise ValueError(f"duplicate fixture {name}")


def unrecorded(cases, suite=HERE):
    return sorted(p.name for p in (suite.parent / "modules").iterdir() if p.name not in cases and p.is_dir())


def prepare(path, work):
    if (path / "generate.py").is_file():
        from observe import fixture_inputs
        target = work / "sources"
        inputs = set(fixture_inputs(path))
        # The generator's copy holds the fixture's inputs alone: the files its record's header digests.
        shutil.copytree(path, target, ignore=lambda directory, names: [
            name for name in names if (Path(directory) / name).is_file() and Path(directory) / name not in inputs])
        status, timed_out, stdout, stderr = program_observation.bounded(
            [sys.executable, path / "generate.py", target], GENERATE_SECONDS)
        if timed_out or status:
            raise ValueError(f"{path.name}: generate.py " + (f"timed out at its bound of {GENERATE_SECONDS} s"
                             if timed_out else f"exit {status}: {(stdout + stderr).decode()[-2000:]}"))
        path = target
    modules = [m for m in ("a", "b", "c") if (path / m).is_dir()]
    if modules == ["a"] and (path / "main").is_dir():
        modules.append("main")
    if len(modules) < 2:
        raise ValueError(f"{path.name}: missing producer or client")
    return path, modules


def uses_cli(path):
    """Whether a source of the fixture's modules holds a Scala CLI directive."""
    from observe import module_sources
    return any(line.lstrip().startswith("//>") for f in module_sources(path) for line in f.read_text().splitlines())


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
