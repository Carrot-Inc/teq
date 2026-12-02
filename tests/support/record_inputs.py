"""The files whose bytes reach a table's programs or a stored row of scalac's record, and the binding of the record to
them: its header holds each one's digest, and a run verifies the header before it judges.

The files are read from the table's own modules, not listed: its generator and the modules that write and run its
programs (`observing`), the modules of the table those import, every file of the tree their strings name (a source, a
fixture, a directory of sources, a script they run) and every file such a script names on a line that is not a
comment; the scala-library jar every program links against (SL); and the shared modules those import that read
scalac's run into a stored row for the table (`recording`: a stream's normal form, a diagnostic, a member's
descriptor, a row's bytes). The other shared modules the imports reach are listed beside them, not digested. A
directory of the tree a module adds to its import path is searched for its imports, not read as a named input.

What this module knows of a table is the table's own declaration, DECLARATION in its directory (a JSON object), which
is itself an input of that table's record and of no other's:
  record          the file of the table's directory whose first line is the record's header
  observing       the modules of the table's directory that write and run its programs, its generator among them
  recording       the shared modules (paths from the tree's root) that read scalac's run into a stored row for it,
                  digested where the imports of its modules reach them
  recorded with   the files of the tree its recording runs or reads besides, which write no program and no row: its
                  runner, the modules whose functions it calls or from which a function it calls reads a name, and the
                  tables it reads closed; each digested as a file (the paths their strings name are the judging runs':
                  the record, the list, the audit table); the witness of every stamping run (Witness) checks that the
                  set holds all it observed
  launcher        the script a person runs and what it sources or dispatches to that no recording runs or reads: it
                  names the library jar, digested by its bytes, and the directory the run starts in; it is never an
                  input, and a recording that opens it, starts it or runs a function of it is refused by the witness
  trace           the module of the table's directory whose `main` drives a recording (`trace` below)
  bound           the paths from the tree's root (a file or a directory) the table binds by other means, never found
                  as inputs: what its commands write, the directories of fixtures whose inputs each record's own header
                  digests
Every entry but `record`, which a recording writes, names a file or a directory that exists.

    python3 tests/support/record_inputs.py TABLE [TRACE]

prints every file found, how it reaches the record, and whether the header of the table's record digests it today;
with TRACE, the file `trace` writes, also what of each shared module a traced recording ran or read.

    python3 tests/support/record_inputs.py trace TABLE TRACE -- ARGS

runs the table's recording driver (its declaration's `trace`) with ARGS, and writes to TRACE each function of a module
of tests/support, tests/board or tests/scala3-typing that the run called after its imports, and each name a called
function read that its module imported from another such module.
"""
import ast
import atexit
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import threading

SHARED = ("tests/support", "tests/board", "tests/scala3-typing")
DECLARATION = "record-inputs.json"
# Each entry of a declaration: True where it is a list of paths, False where it is one name; where its paths are
# from (the tree's root, or the table's directory); and whether what it names must exist.
ENTRIES = {"record": (False, "table", False), "observing": (True, "table", True), "recording": (True, "root", True),
           "recorded with": (True, "root", True), "launcher": (True, "root", True), "trace": (False, "table", True),
           "bound": (True, "root", True)}
LIBRARY = "scala-library jar"
# A path from the tree's root, or one a script spells from $PWD (every runner runs from the root).
TREE_PATH = re.compile(r"(?:(?<![\w./-])|(?<=\$PWD/))tests/[\w./-]*\w")
DECLARED = {}


def declared(here):
    """The declaration of the table in `here`, read once a process; a table without one, a malformed one or an entry
    naming what does not exist ends the process with the table's named failure."""
    here = Path(here).resolve()
    if here not in DECLARED:
        DECLARED[here] = read_declaration(here)
    return DECLARED[here]


def read_declaration(here):
    root = here.parents[1]
    path = here / DECLARATION
    name = path.relative_to(root).as_posix()
    if not path.is_file():
        failed(here, f"no declaration of its record's inputs: {name}")
    try:
        entries = json.loads(path.read_bytes())
    except (ValueError, UnicodeDecodeError) as error:
        failed(here, f"{name} is malformed: {error}")
    if not isinstance(entries, dict):
        failed(here, f"{name} is malformed: it is no JSON object")
    lacking, unknown = [e for e in ENTRIES if e not in entries], [e for e in entries if e not in ENTRIES]
    if lacking or unknown:
        reasons = [*([f"it lacks {', '.join(lacking)}"] if lacking else []),
                   *([f"{', '.join(unknown)} is no entry"] if unknown else [])]
        failed(here, f"{name} is malformed: {'; '.join(reasons)}")
    for entry, (many, base, exists) in ENTRIES.items():
        value = entries[entry]
        paths = value if many else [value]
        if not isinstance(value, list if many else str) or not all(isinstance(p, str) and p for p in paths):
            failed(here, f"{name} is malformed: {entry} is " + ("a list of paths" if many else "one name"))
        if entry in ("observing", "launcher") and not paths:
            failed(here, f"{name} is malformed: {entry} names nothing")
        if entry in ("observing", "trace") and not all(p.endswith(".py") and "/" not in p for p in paths):
            failed(here, f"{name} is malformed: {entry} names modules of the table's directory")
        for given in paths if exists else ():
            if not (root / given if base == "root" else here / given).exists():
                failed(here, f"{name}: {entry} names {given}, which does not exist")
    return entries


def failed(here, message):
    print(f"FAIL {here.name}: {message}", flush=True)
    raise SystemExit(1)


def imports(path):
    for node in ast.walk(ast.parse(path.read_bytes(), str(path))):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and not node.level:
            yield node.module.split(".")[0]


def import_path(node):
    if isinstance(node, ast.Subscript):
        node = node.value
    return (isinstance(node, ast.Attribute) and node.attr == "path" and isinstance(node.value, ast.Name)
            and node.value.id == "sys")


def strings(path):
    """The string constants of `path`, and apart those of its changes to `sys.path`: the directories it imports from."""
    tree = ast.parse(path.read_bytes(), str(path))
    changes = [node for node in ast.walk(tree)
               if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and import_path(node.func.value)
               or isinstance(node, ast.Assign) and any(import_path(target) for target in node.targets)
               or isinstance(node, ast.AugAssign) and import_path(node.target)]
    added = {id(inner) for change in changes for inner in ast.walk(change)}
    texts, directories = [], []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            (directories if id(node) in added else texts).append(node.value)
    return texts, directories


def import_directories(path, root):
    return [root / token for text in strings(path)[1] for token in TREE_PATH.findall(text) if (root / token).is_dir()]


def script_lines(path):
    return [line for line in path.read_text().splitlines() if not line.lstrip().startswith("#")]


def files(path):
    if path.is_dir():
        return sorted(p for p in path.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return [path]


def named(texts, here, root, own_names):
    """The files of the tree that `texts` name: a path from the tree's root anywhere in a text, or a whole text that
    names an entry of the table's directory (`own_names`)."""
    found = []
    for text in texts:
        for token in TREE_PATH.findall(text):
            if (root / token).exists():
                found += files(root / token)
        first = text.split("/")[0]
        if first in own_names and (here / text).exists():
            found += files(here / text)
    return found


def walk(here, listing=False):
    """Every file found from the table in `here`, in the order found: (path, how it reaches the record, digested).
    What the table binds by other means, its launcher and its record are never found as inputs."""
    here = Path(here)
    root = here.parents[1]
    declaration = declared(here)
    search = [here, *(root / directory for directory in SHARED)]
    own_names = {p.name for p in here.iterdir()}
    elsewhere = [*(root / path for path in (*declaration["bound"], *declaration["launcher"])),
                 here / declaration["record"]]
    found = {}

    def add(path, how, digested):
        if any(path == other or other in path.parents for other in elsewhere):
            return False
        if path not in found:
            found[path] = (how, digested)
            return True
        return False

    shared = walk_shared(found, root, search, listing, frozenset(declaration["recording"]))
    add(here / DECLARATION, "the table's declaration of its record's inputs", True)
    for name in declaration["recorded with"]:
        add(root / name, "run or read by the recording", True)
    queue = [(here / name, "generator" if name == "generate.py" else "writes and runs the programs")
             for name in declaration["observing"]]
    for path, how in queue:
        if not add(path, how, True):
            continue
        searched = [*search, *import_directories(path, root)]
        for name in imports(path):
            module = next((d / (name + ".py") for d in searched if (d / (name + ".py")).is_file()), None)
            if module is None:
                continue
            if module.parent == here:
                queue.append((module, f"a module of the table, imported by {path.name}"))
            else:
                shared(module, f"imported by {path.name}")
        for named_path in named(strings(path)[0], here, root, own_names):
            if named_path.suffix == ".py" and named_path.parent == here:
                continue
            if add(named_path, f"named by {path.name}", True) and named_path.suffix == ".sh":
                for script_path in named(script_lines(named_path), here, root, set()):
                    add(script_path, f"named by {named_path.name}", True)
    return {path.relative_to(root).as_posix(): entry for path, entry in found.items()}


def walk_shared(found, root, search, listing, recordings):
    """`recordings`: the table's shared modules that read scalac's run into a stored row; `listing`: the shared modules
    that are not digested too, and what they import; a run's digests need neither."""
    def shared(module, how):
        recording = module.relative_to(root).as_posix() in recordings
        if module in found or not (recording or listing):
            return
        found[module] = ("shared, " + ("reads scalac's run into a stored row" if recording else "listed") + ", " + how,
                         recording)
        for name in imports(module):
            other = next((d / (name + ".py") for d in search[1:] if (d / (name + ".py")).is_file()), None)
            if other is not None:
                shared(other, "imported by " + module.relative_to(root).as_posix())
    return shared


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def library_digest(library=None):
    library = library or os.environ.get("SL")
    return sha256(Path(library).read_bytes()) if library and Path(library).is_file() else "no scala-library jar"


DIGESTS = {}


def digests(here, library=None):
    """The header's `inputs`: each digested file by its path from the tree's root, and the scala-library jar (`library`,
    or the one SL names); read once a process."""
    here = Path(here).resolve()
    key = (here, library)
    if key not in DIGESTS:
        root = here.parents[1]
        DIGESTS[key] = {**{path: sha256((root / path).read_bytes()) for path, (_, digested)
                           in sorted(walk(here).items()) if digested}, LIBRARY: library_digest(library)}
    return DIGESTS[key]


def header(path):
    with Path(path).open() as record:
        head = json.loads(record.readline())
    if not isinstance(head, dict):
        raise ValueError(f"{path}: the record's first line is no header")
    head.pop("sha256", None)
    return head


def verify(record, version, again):
    """Ends a run whose record's header is not `version`: the record is stale, named with the inputs whose digests
    moved and with the command that records it again."""
    head = header(record)
    if head == version:
        return len(version["inputs"])
    before, now = head.get("inputs"), version["inputs"]
    before = before if isinstance(before, dict) else {}
    moved = sorted(k for k in before.keys() | now.keys() if before.get(k) != now.get(k))
    moved += sorted(k for k in head.keys() | version.keys() if k != "inputs" and head.get(k) != version.get(k))
    name = Path(record).resolve().relative_to(Path(record).resolve().parents[2]).as_posix()
    raise ValueError(f"{name} is stale: {', '.join(moved)} changed since it was recorded; record it again: {again}")


def digested_today(head, path, suite):
    """Whether the header `head` of a record digests `path`, by the header's own fields."""
    inputs = head.get("inputs")
    if isinstance(inputs, dict):
        return path in inputs
    prefix = f"tests/{suite}/"
    return ((path == prefix + "generate.py" and "generator" in head)
            or (path.startswith(prefix + "rows/") and path.endswith(".scala") and "row_sources" in head)
            or (path.startswith(prefix + "fixtures/") and path.removeprefix(prefix + "fixtures/") in head.get("fixtures", {})))


# Where the interpreter has it, a function that starts is seen through sys.monitoring: on every thread of the process,
# each function once (its event is then disabled), at no cost after; else through a profiler on this thread and on the
# threads started after the witness.
MONITORING = getattr(getattr(sys, "monitoring", None), "PROFILER_ID", None)


class Witness:
    """What a recording process reads of the tree, observed while it records: every file of the tree it opens to read
    (the audit event `open`, which `open`, `io.open`, `io.open_code` and `os.open` raise), every file of the tree an
    argument of a process it starts names (the event `subprocess.Popen`: each argument and each word of it that is a
    path of the tree, relative to the process's directory; a directory counts with the files under it), every module
    of the tree in which a function ran (MONITORING), and every module of the tree from which a function that ran
    imported a name its code names. The tree is the root's files but those under `out/`, `target/` and `.git/`, a run's
    scratch and build products.

    The limit: it sees what this process opens and what it hands a child as an argument, not what a child reads by
    itself (a script another script sources, what scalac or the reader of pickles loads from its class path); for those
    the static walk (`walk`) stays a required check, and a module imported before `start` counts only by a function of
    it that runs, or a name of it that one names."""

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.opened, self.named, self.codes = set(), set(), set()
        self.active = False
        # The witness's own reading of what it saw is not the recording's.
        self.own = threading.local()
        # Reentrant: what `save` opens comes back through the audit hook on the same thread.
        self.lock = threading.RLock()

    def start(self):
        """Watches from now, and counts every function running now on every thread: each frame and its chain to its
        root (a runner's `main`, a capture's driver), whose names are read like those of a function that starts."""
        self.active = True
        sys.addaudithook(self.audit)
        for frame in sys._current_frames().values():
            while frame is not None:
                self.codes.add(frame.f_code)
                frame = frame.f_back
        if MONITORING:
            sys.monitoring.use_tool_id(MONITORING, "record inputs witness")
            sys.monitoring.register_callback(MONITORING, sys.monitoring.events.PY_START, self.started)
            sys.monitoring.set_events(MONITORING, sys.monitoring.events.PY_START)
            sys.monitoring.restart_events()
        else:
            threading.setprofile(self.profile)
            sys.setprofile(self.profile)
        return self

    def stop(self):
        if MONITORING:
            sys.monitoring.set_events(MONITORING, 0)
            sys.monitoring.register_callback(MONITORING, sys.monitoring.events.PY_START, None)
            sys.monitoring.free_tool_id(MONITORING)
        else:
            sys.setprofile(None)
            threading.setprofile(None)
        self.active = False

    def started(self, code, offset):
        self.codes.add(code)
        return sys.monitoring.DISABLE

    def tree_file(self, path, cwd=None):
        try:
            resolved = (Path(cwd or os.getcwd()) / os.fsdecode(path)).resolve()
            relative = resolved.relative_to(self.root)
        except (ValueError, OSError, TypeError):
            return None
        if not relative.parts or relative.parts[0] in ("out", "target", ".git") or not resolved.exists():
            return None
        return resolved

    def audit(self, event, args):
        if not self.active or getattr(self.own, "reading", False):
            return
        if event == "open":
            path, mode, flags = args
            writes = any(c in mode for c in "wax+") if isinstance(mode, str) else flags & (os.O_WRONLY | os.O_RDWR)
            if isinstance(path, (str, bytes, os.PathLike)) and not writes:
                found = self.tree_file(path)
                if found and found.is_file():
                    with self.lock:
                        self.opened.add(found)
        elif event == "subprocess.Popen":
            _, argv, cwd, _ = args
            words = [w for a in ([argv] if isinstance(argv, (str, bytes, os.PathLike)) else argv)
                     for w in {os.fsdecode(a), *os.fsdecode(a).split()}]
            for word in words:
                found = self.tree_file(word, cwd)
                if found:
                    with self.lock:
                        self.named.update(files(found))

    def profile(self, frame, event, arg):
        if event == "call":
            self.codes.add(frame.f_code)

    def inputs(self):
        """Each file of the tree the run read, by its path from the root, with how it was seen."""
        self.own.reading = True
        try:
            return self.seen()
        finally:
            self.own.reading = False

    def seen(self):
        seen = {}
        for path in self.opened:
            seen.setdefault(self.relative(path), set()).add("opened")
        for path in self.named:
            seen.setdefault(self.relative(path), set()).add("named in a started process's arguments")
        imported = {}
        for code in list(self.codes):
            path = self.tree_file(code.co_filename)
            if path is None or path.suffix != ".py":
                continue
            seen.setdefault(self.relative(path), set()).add("a function of it ran")
            if path not in imported:
                imported[path] = imported_names(path)
            for name in code.co_names:
                source = imported[path].get(name)
                module = next((d / (source + ".py") for d in (path.parent, *(self.root / s for s in SHARED))
                               if source and (d / (source + ".py")).is_file()), None)
                if module is not None:
                    seen.setdefault(self.relative(module.resolve()), set()).add(f"{name} read by {path.name}")
        return {path: sorted(how) for path, how in sorted(seen.items())}

    def relative(self, path):
        return path.relative_to(self.root).as_posix()

    def save(self, path):
        """Merges this process's inputs into the file `path` (the inputs of every process of one recording)."""
        observed = self.inputs()
        with self.lock:
            self.own.reading = True
            try:
                self.merge(path, observed)
            finally:
                self.own.reading = False

    def merge(self, path, observed):
        merged = json.loads(Path(path).read_text()) if Path(path).exists() else {}
        for name, how in observed.items():
            merged[name] = sorted(set(merged.get(name, [])) | set(how))
        temporary = Path(str(path) + ".part")
        temporary.write_text(json.dumps(merged, indent=1, sort_keys=True) + "\n")
        temporary.replace(path)


def refused(observed, version, covered=frozenset()):
    """The inputs a recording observed that the header `version` does not digest, each with how it was seen;
    `covered`: the files bound by other means (a fixture's inputs, by its own record's header)."""
    digested = version["inputs"]
    return {name: how for name, how in observed.items() if name not in digested and name not in covered}


def stamp(observed, version, record, covered=frozenset()):
    """Refuses to write the header of `record` while a recording observed an input it does not digest."""
    missing = refused(observed, version, covered)
    if missing:
        raise ValueError(f"the stamp of {record} is refused: the recording read "
                         + "; ".join(f"{name} ({', '.join(how)})" for name, how in missing.items())
                         + ", which its header does not digest")
    return len(observed)


# A binding plant's run in a copy of the tree names the copy and the tree it was made from: each module the run loaded
# from the tree outside the copy is a line on its stderr at its exit, which makes the plant red.
COPY, TREE = "TEQ_BINDING_COPY", "TEQ_BINDING_TREE"


def loaded_outside(copy, tree):
    for module in list(sys.modules.values()):
        path = getattr(module, "__file__", None)
        if path:
            resolved = Path(path).resolve()
            if resolved.is_relative_to(tree) and not resolved.is_relative_to(copy):
                print(f"binding plant: {module.__name__} was loaded from {resolved}, outside the copy", file=sys.stderr)


if os.environ.get(COPY) and os.environ.get(TREE):
    atexit.register(loaded_outside, Path(os.environ[COPY]).resolve(), Path(os.environ[TREE]).resolve())


def imported_names(path):
    """The names `path` imports from another module, by `from M import name` (name -> M) or `import M` (M -> M)."""
    names = {}
    for node in ast.walk(ast.parse(path.read_bytes(), str(path))):
        if isinstance(node, ast.ImportFrom) and not node.level:
            for alias in node.names:
                names[alias.asname or alias.name] = node.module.split(".")[0]
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names[alias.asname or alias.name.split(".")[0]] = alias.name.split(".")[0]
    return names


def trace(suite, out, args):
    """Runs the table's recording driver under a profiler (main thread and its threads) and writes what of each
    shared module it called or read."""
    root = Path.cwd()
    here = root / "tests" / suite
    driving = declared(here)["trace"]
    sys.path[:0] = [str(here), str(root / "tests/support")]
    driver = __import__(driving.removesuffix(".py"))
    shared = tuple(str(root / directory) + "/" for directory in SHARED)
    codes = set()

    def profile(frame, event, arg):
        if event == "call" and frame.f_code.co_filename.startswith(shared):
            codes.add(frame.f_code)

    sys.argv = [driver.__file__, *args]
    threading.setprofile(profile)
    sys.setprofile(profile)
    try:
        status = driver.main()
    except SystemExit as end:
        status = end.code
    finally:
        sys.setprofile(None)
        threading.setprofile(None)
    used = {}
    imported = {}
    for code in codes:
        path = Path(code.co_filename)
        module = path.relative_to(root).as_posix()
        used.setdefault(module, set()).add(f"{code.co_name}()")
        if path not in imported:
            imported[path] = imported_names(path)
        for name in code.co_names:
            source = imported[path].get(name)
            target = next((root / d / (source + ".py") for d in SHARED if source and (root / d / (source + ".py")).is_file()),
                          None)
            if target is not None:
                used.setdefault(target.relative_to(root).as_posix(), set()).add(f"{name}, read by {path.name}")
    Path(out).write_text(json.dumps({module: sorted(names) for module, names in sorted(used.items())}, indent=1) + "\n")
    print(f"record inputs trace {suite}: driver exit {status}, {len(codes)} functions of {len(used)} shared modules")
    return status


USAGE = ("usage: python3 tests/support/record_inputs.py TABLE [TRACE]\n"
         "       python3 tests/support/record_inputs.py trace TABLE TRACE -- ARGS")


def main():
    arguments = sys.argv[1:]
    if arguments[:1] == ["trace"] and len(arguments) >= 4 and arguments[3] == "--":
        sys.exit(trace(arguments[1], arguments[2], arguments[4:]))
    if not 1 <= len(arguments) <= 2 or arguments[0] == "trace" or arguments[0].startswith("-"):
        sys.exit(USAGE)
    suite = arguments[0]
    traced = json.loads(Path(arguments[1]).read_text()) if len(arguments) > 1 else None
    here = Path.cwd() / "tests" / suite
    record = here / declared(here)["record"]
    if not record.is_file():
        failed(here, f"no record at {record.relative_to(Path.cwd()).as_posix()}: nothing digests its inputs yet")
    head = header(record)
    entries = walk(here, listing=True)
    if {p for p, (_, d) in entries.items() if d} != {p for p, (_, d) in walk(here).items() if d}:
        sys.exit("record inputs: a module that reads scalac's run is reached only through a listed module")
    print("file\thow it reaches the record\tdigested by the record's header\tdigested from now"
          + ("\twhat the traced recording ran or read of it" if traced is not None else ""))
    for path, (how, digested) in entries.items():
        line = f"{path}\t{how}\t{'yes' if digested_today(head, path, suite) else 'no'}\t{'yes' if digested else 'no'}"
        if traced is not None and how.startswith("shared"):
            line += "\t" + ("; ".join(traced.get(path, [])) or "nothing")
        print(line)
    library = "yes" if isinstance(head.get("inputs"), dict) and LIBRARY in head["inputs"] else "no"
    print(f"$SL ({os.environ.get('SL', 'unset')})\tthe library every program links against\t{library}\tyes")
    found = [path for path, (_, digested) in entries.items() if digested and not digested_today(head, path, suite)]
    print(f"record inputs {suite}: {sum(d for _, d in entries.values()) + 1} digested from now, "
          f"{len(found) + (library == 'no')} of them outside the record's header today; "
          f"{sum(not d for _, d in entries.values())} shared modules listed")


if __name__ == "__main__":
    main()
