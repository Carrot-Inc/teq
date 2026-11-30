"""Import the programs and invocations of verify-*.md tables. The private map lives under out/."""
import argparse
import csv
import fcntl
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
MAP = HERE.parents[1] / "out/scalac-rows-map.tsv"


def commands(path):
    def walk(data):
        if isinstance(data, dict):
            for key, value in data.items():
                if key in ("command", "cmd") and isinstance(value, list):
                    yield value
                else:
                    yield from walk(value)

    return walk(json.loads(path.read_text()))


class Unsupported(ValueError):
    """An invocation the suite cannot express."""


def invocations(root, source, number):
    logs = {*source.parent.glob("*scalac*.json"), *source.parent.glob("results.json"),
            *root.glob(f"row{number}-*scalac*.json"), *root.glob(f"{source.stem}-scalac*.json"),
            *root.glob(f"{source.stem}-compile.json"), *root.glob("library.json")}
    found = []
    for log in sorted(logs):
        if log.parent == root and re.match(r"row\d+-", log.name) and not log.name.startswith(f"row{number}-"):
            continue
        for command in commands(log):
            if not any(Path(arg).name == source.name for arg in command):
                continue
            if "dotty.tools.dotc.Main" in command:
                start = command.index("dotty.tools.dotc.Main") + 1
            elif "scala-cli" in command:
                start = command.index("scala-cli") + 1
            else:
                continue
            flags = []
            args = iter(command[start:])
            for arg in args:
                if arg == "--":
                    break
                if arg in ("-S", "--jvm", "-d", "--workspace", "--jar", "--classpath", "-cp", "-classpath"):
                    next(args)
                elif arg in ("--power", "--offline", "--server=false", "--js") or not arg.startswith("-"):
                    continue
                elif (arg.startswith(("-Wunused:", "-Wconf:", "-language:"))
                      or arg in ("-Werror", "-Wtostring-interpolated", "-deprecation", "-feature")):
                    flags.append(arg)
                else:
                    raise Unsupported(f"unrepresented compiler option {arg}")
            invocation = flags, list(args)
            if invocation not in found:
                found.append(invocation)
    return found or [([], [])]


def entry(files):
    for path in files:
        source = path.read_text()
        annotated = re.search(r"@main\s+def\s+(\w+)", source)
        method = re.search(r"\bdef main\s*\(", source)
        if annotated:
            name = annotated[1]
        elif method:
            name = re.findall(r"\bobject\s+(\w+)", source[:method.start()])[-1]
        else:
            continue
        package = re.match(r"\s*package\s+([\w.]+)", source)
        return (package[1] + "." if package else "") + name


def programs(root, paths, number):
    for group in re.split(r"`\s*;\s*`", paths.strip("`")):
        first, *others = re.findall(r"[^`]+", group)
        parts = Path(first).parts
        prefix = parts.index(root.name)
        location = "/".join(parts[prefix + 1:])
        match = re.fullmatch(r"(.*)\{([^}]+)\}", location)
        if match:
            locations = [root / (match[1] + leaf) for leaf in match[2].split(",")]
        else:
            locations = [root / location]
        locations += [root / name for name in others if name.strip() != "+"]
        source, *lib = locations
        files = sorted(source.glob("*.scala")) if source.is_dir() else [source]
        name = entry(files)
        args = []
        if name is None:
            log = root / f"{source.stem}-scalac-run.command.json"
            if log.is_file():
                command, = commands(log)
                name, *args = command[command.index("-cp") + 2:]
                helper = root / (name + ".java")
                lib.append(helper)
                build = root / "javac.command.json"
                if build.is_file():
                    javac, = commands(build)
                    inputs = [root / Path(arg).name for arg in javac if arg.endswith(".java")]
                    if helper in inputs:
                        lib = inputs
        if not name:
            raise Unsupported("no runnable entry point in the source or command")
        for opts, program_args in invocations(root, files[0], number):
            spec = {"options": opts, "library": None, "main": name, "args": args or program_args}
            # A source of the Scala.js library is Scala.js's alone; a Java source is the JVM's alone (Scala.js compiles none).
            if any("scala.scalajs" in f.read_text() for f in files):
                spec["platforms"] = ["js"]
            elif any(f.suffix == ".java" for f in lib):
                spec["platforms"] = ["jvm"]
            if lib:
                lib_options = {tuple(opts) for f in lib if f.suffix == ".scala"
                               for opts, _ in invocations(root, f, number)}
                if len(lib_options) > 1:
                    raise Unsupported("library sources require different compiler options")
                spec["library"] = {"files": ["lib/" + f.name for f in lib], "options": list(next(iter(lib_options), ()))}
            yield first, files, lib, spec


def import_tables(inputs):
    rows = HERE / "rows"
    rows.mkdir(exist_ok=True)
    old = list(csv.reader(MAP.read_text().splitlines(), delimiter="\t")) if MAP.exists() else []
    skipped = {(sl, n): (label, path) for label, sl, n, path in old if not re.fullmatch(r"r\d{4}", label)}
    keys = {(sl, n) for _, sl, n, _ in old} - skipped.keys()
    disk = {p.name for p in rows.iterdir()}
    ids = {key for key, *_ in old if re.fullmatch(r"r\d{4}", key)}
    if ids != disk:
        raise ValueError("row directories and the private map disagree")
    last = max((int(i[1:]) for i in ids), default=0)
    added = []
    with TemporaryDirectory(dir=MAP.parent) as tmp:
        staging = Path(tmp)
        for table in sorted(inputs.glob("verify-*.md")):
            sl = table.stem.removeprefix("verify-")
            for line in table.read_text().splitlines():
                row = re.match(r"^\s*\|\s*(\d+)\s*\|([^|]*)\|", line)
                if not row:
                    continue
                n, reproduced = row[1], row[2].strip()
                if (sl, n) in keys:
                    continue
                keys.add((sl, n))
                paths = line.rstrip().rstrip("|").rsplit("|", 1)[-1].strip()
                path = paths.strip("`").split("`")[0]
                reason = None
                if not re.match(r"YES\b", reproduced, re.I):
                    reason = reproduced
                elif "Index:" in line and "SemanticDB" in line:
                    reason = "a language-server index query: the suite judges builds and runs"
                elif sl == "s57" and int(n) in (2, 3, 4, 5, 6, 7, 13):
                    reason = "a watch session's sequence: held by its own table"
                elif (sl, n) in (("s57", "1"), ("s57", "9")):
                    reason = "a crafted archive: " + ("duplicate entries" if n == "1" else "a rewritten ZIP comment")
                if reason:
                    if skipped.get((sl, n)) != (reason, path):
                        added.append((reason, sl, n, path))
                    continue
                root, = (inputs / "probes").glob(f"*-{sl}-verify")
                try:
                    batch = list(programs(root, paths, n))
                except Unsupported as error:
                    if skipped.get((sl, n)) != (str(error), path):
                        added.append((str(error), sl, n, path))
                    continue
                for path, files, lib, spec in batch:
                    last += 1
                    key = f"r{last:04}"
                    dest = staging / key
                    dest.mkdir()
                    for f in files:
                        shutil.copyfile(f, dest / f.name)
                    for f in lib:
                        (dest / "lib").mkdir(exist_ok=True)
                        shutil.copyfile(f, dest / "lib" / f.name)
                    (dest / "row.json").write_text(json.dumps(spec, indent=2) + "\n")
                    added.append((key, sl, n, path))
        updated = {(sl, n) for _, sl, n, _ in added}
        kept = [line for line in old if (line[1], line[2]) not in updated]
        new_map = staging / "map.tsv"
        with new_map.open("w", newline="") as out:
            csv.writer(out, delimiter="\t", lineterminator="\n").writerows([*kept, *added])
        installed = []
        try:
            for dest in staging.glob("r[0-9]*"):
                target = rows / dest.name
                dest.rename(target)
                installed.append(target)
            if added or not MAP.exists():
                new_map.replace(MAP)
        except BaseException:
            for target in installed:
                target.rename(staging / target.name)
            raise
    print(f"scalac-rows: {last - len(ids)} new ids, {len(added)} new map lines, {last} rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    inputs = parser.parse_args().inputs
    MAP.parent.mkdir(parents=True, exist_ok=True)
    with MAP.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        import_tables(inputs)
