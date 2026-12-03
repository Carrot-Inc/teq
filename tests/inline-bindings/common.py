"""tests/inline-bindings/common.py: what run.py and scalac.py share. A command run under its bound, its process
group killed there; a record written whole or not at all; a directory removed only under the directory it belongs
to; and a machine's paths in what a run captured, as the four placeholders a record holds in their place:

  <out>   the directory the run wrote under (a table of gen.py's, or an earlier run's directory)
  <repo>  the repository
  <home>  the home directory
  <tmp>   a temporary directory (/tmp, and the system's own)

Each is replaced as written and as its real path, the longest first, where a path begins and ends (`build/tmp` is
no temporary directory); nothing else is touched. The runs' own scratch directories are named `temp`, since the judge
holds `/tmp/` anywhere in a record to be a machine's path. judge.py's MACHINE_RE is what a record must not hold after that: a path still there (another login's
home, a temporary directory of another system) is an error of the run, never a reason to replace more.
"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
from judge import MACHINE_RE  # noqa: E402

CAP = 20000          # characters kept of each captured stream; more is flagged as truncated

# Every JVM the runners start takes these, the one way they start one (java, and scala-cli's runs and compiles), so
# that nothing a JVM writes of its own enters a record: no hsperfdata file (a clash of two JVMs of one pid over one
# temporary directory HotSpot reports on standard output), and the JVM's unified logging off standard output. Not
# JAVA_TOOL_OPTIONS, which prints a line of its own. scala-cli keeps one -Xlog option of those its `run --java-opt`
# gives (the first), so a program it runs takes SCALA_CLI_JVM_FLAGS; its compile passes each to javac as
# `--javac-opt -J<option>`; scala-cli's own `java -version` probe takes no option at all.
JVM_FLAGS = ('-XX:-UsePerfData', '-Xlog:disable', '-Xlog:all=warning:stderr')
SCALA_CLI_JVM_FLAGS = ('-XX:-UsePerfData', '-Xlog:disable')


def java(executable, *args):
    """A JVM's command: the executable, JVM_FLAGS, then the arguments."""
    return [executable, *JVM_FLAGS, *args]


def scala_cli_jvm(verb):
    """The options a scala-cli verb takes for its JVMs (JVM_FLAGS' rule above)."""
    if verb == 'run':
        return [x for f in SCALA_CLI_JVM_FLAGS for x in ('--java-opt', f)]
    return [x for f in JVM_FLAGS for x in ('--javac-opt', '-J' + f)]


class Places:
    def __init__(self, out, repo=REPO, home=None, tmps=None):
        roots = [(out, '<out>'), (repo, '<repo>'), (home or os.path.expanduser('~'), '<home>')]
        roots += [(t, '<tmp>') for t in (tmps if tmps is not None else ['/tmp', tempfile.gettempdir()])]
        pairs, seen = [], set()
        for path, mark in roots:
            for p in (os.path.abspath(str(path)), os.path.realpath(str(path))):
                p = p.rstrip('/')
                if p and p not in seen:
                    seen.add(p)
                    pairs.append((p, mark))
        pairs.sort(key=lambda pm: -len(pm[0]))
        self.marks = [m for _, m in pairs]
        self.pattern = re.compile('|'.join('(?<![A-Za-z0-9._-])(%s)(?![A-Za-z0-9._-])' % re.escape(p) for p, _ in pairs))

    def text(self, s):
        return self.pattern.sub(lambda m: self.marks[m.lastindex - 1], s)

    def scrub(self, obj):
        """A JSON value with every string placeless."""
        if isinstance(obj, str):
            return self.text(obj)
        if isinstance(obj, list):
            return [self.scrub(v) for v in obj]
        if isinstance(obj, dict):
            return {k: self.scrub(v) for k, v in obj.items()}
        return obj


def leftover(obj):
    """The first machine's path a JSON value still holds, or None."""
    m = MACHINE_RE.search(json.dumps(obj))
    return m.group(0) if m else None


def cap(text, limit=CAP):
    return (text[:limit], True) if len(text) > limit else (text, False)


def bounded(cmd, cwd, env, bound):
    """Runs cmd from cwd under its bound -> (rc, stdout, stderr, timed out, seconds). The command leads a process
    group of its own, killed whole at the bound; a signal's death is 128 + the signal, as a shell gives it."""
    t0 = time.time()
    try:
        p = subprocess.Popen([str(c) for c in cmd], cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    except OSError as e:
        return 127, '', 'cannot run %s: %s\n' % (cmd[0], e.strerror), False, round(time.time() - t0, 2)
    timed = False
    try:
        out, err = p.communicate(timeout=bound)
    except subprocess.TimeoutExpired:
        timed = True
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            out, err = p.communicate(timeout=10)
        except subprocess.TimeoutExpired:   # a process outside the group holds the pipes
            p.kill()
            out, err = b'', b''
    rc = 124 if timed else p.returncode
    if rc < 0:
        rc = 128 - rc
    return rc, out.decode('utf-8', 'replace'), err.decode('utf-8', 'replace'), timed, round(time.time() - t0, 2)


def write_record(path, obj):
    """The record with its end mark, written to a .part file and renamed."""
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    obj = dict(obj)
    obj['end'] = 'END'
    part = path.with_name(path.name + '.part')
    part.write_text(json.dumps(obj, indent=1) + '\n', encoding='utf-8')
    os.replace(part, path)


def remove_under(p, base):
    """Removes p, a directory or file under base, and nothing outside it."""
    p, base = pathlib.Path(p), pathlib.Path(base).resolve()
    if not str(p.resolve()).startswith(str(base) + os.sep):
        raise SystemExit('refusing to remove %s: not under %s' % (p, base))
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    elif p.exists() or p.is_symlink():
        p.unlink()


def fresh(p, base):
    p = pathlib.Path(p)
    if p.exists():
        remove_under(p, base)
    p.mkdir(parents=True)
    return p


def zip_dir(src, dest, base=None):
    """The files under src zipped into dest, their names relative to base (default src)."""
    base = pathlib.Path(base or src)
    with zipfile.ZipFile(dest, 'w') as z:
        for p in sorted(pathlib.Path(src).rglob('*')):
            if p.is_file():
                z.write(p, p.relative_to(base))


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def tree_shas(root):
    """sha256 of every file under root, by its path relative to root."""
    root = pathlib.Path(root)
    return {str(p.relative_to(root)): sha256(p) for p in sorted(root.rglob('*')) if p.is_file()}
