"""The constraint suite's shared parts: the cases, their headers, the compilers' runs, the TASTy readings and the
normalised observations (README.md says what each is)."""
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CASES = HERE / "cases"
EXPECTED = HERE / "expected"
sys.path.insert(0, str(ROOT / "tests" / "scala3-typing"))
from harness import scalac_options, teq_diagnostics, teq_flags  # noqa: E402

# SUITE RULE SEVEN: every JVM this suite starts takes these, through javac's -J and scala-cli's --java-opt.
JVM_FLAGS = ["-XX:-UsePerfData", "-Xlog:disable", "-Xlog:all=warning:stderr"]
TARGETS_HEADER = re.compile(r"^//\s*targets:\s*(.*)$")


def process(command, seconds=120, env=None, cwd=None):
    try:
        r = subprocess.run(["timeout", "-k", "5", str(seconds), *map(str, command)], capture_output=True,
                           text=True, env=env, cwd=cwd)
        return r.returncode, r.stdout, r.stderr
    except OSError as e:
        return 127, "", str(e)


class Case:
    def __init__(self, path):
        self.path = path
        self.name = path.name
        self.sources = sorted(p for p in path.glob("*.scala")) + sorted(p for p in path.glob("*.java"))
        self.javac = sorted((path / "javac").glob("*.java"))
        self.clients = sorted((path / "clients").glob("*.scala"))
        self.options = scalac_options([str(p) for p in self.sources])
        self.teq_flags, conflict = teq_flags(self.options)
        if conflict:
            raise ValueError(f"{self.name}: {conflict}")
        self.targets = []
        for p in self.sources:
            for line in p.read_text().splitlines()[:5]:
                m = TARGETS_HEADER.match(line)
                if m:
                    self.targets += m.group(1).split()
        if not self.sources:
            raise ValueError(f"{self.name}: no sources")


def cases(only=None):
    out = [Case(p) for p in sorted(CASES.iterdir()) if p.is_dir()]
    names = {c.name for c in out}
    with open(HERE / "cases.tsv") as fh:
        listed = [r["case"] for r in csv.DictReader((l for l in fh if not l.startswith("#")), delimiter="\t")]
    if set(listed) != names or len(listed) != len(names):
        raise ValueError("cases.tsv and cases/ disagree: " + ", ".join(sorted(set(listed) ^ names)))
    if only is not None:
        unknown = sorted(set(only) - names)
        if unknown:
            raise ValueError("--only names no such case: " + ", ".join(unknown))
        out = [c for c in out if c.name in only]
    if not out:
        raise ValueError("no case selected")
    return out


def javac(case, dest):
    """The case's javac/ sources compiled into dest by the javac at hand, the JVM flags behind -J."""
    if not case.javac:
        return None
    dest.mkdir(parents=True, exist_ok=True)
    code, out, err = process(["javac", *[f"-J{f}" for f in JVM_FLAGS], "-d", dest, *case.javac])
    if code:
        raise ValueError(f"{case.name}: javac failed: {err or out}")
    return dest


def scala_library():
    code, out, err = process(["bash", "-c", "source tests/support/jars.sh && scala_library_jar"], cwd=ROOT)
    jar = out.strip()
    if code or not jar or not Path(jar).is_file():
        raise ValueError(f"no scala-library jar: {err or out}")
    return jar


# Offline unless CONSTRAINT_ONLINE=1, which the hosted gate sets so that scala-cli fetches scala3-compiler once
# where the machine's cache lacks it.
OFFLINE = [] if os.environ.get("CONSTRAINT_ONLINE") else ["--offline"]


def recorder(jobs, work, seconds=1800):
    """Runs Recorder.scala over a jobs file in one scalac 3.8.4 JVM (scala-cli, offline, no Bloop server; its own
    `java -version` probe takes no flags: scala-cli starts it without --java-opt)."""
    cmd = ["scala-cli", "--power", "run", *OFFLINE, "--server=false", "-S", "3.8.4",
           *[x for f in JVM_FLAGS for x in ("--java-opt", f)],
           "--workspace", work / "workspace", "--dep", "org.scala-lang:scala3-compiler_3:3.8.4",
           HERE / "Recorder.scala", "--", jobs]
    code, out, err = process(cmd, seconds=seconds)
    if code:
        raise ValueError(f"the scalac driver failed ({code}): {err[-2000:] or out[-2000:]}")
    return out


# ---- TASTy readings ----------------------------------------------------------------------------------------------

MEMBER_TAGS = ("VALDEF", "DEFDEF")
TPT = re.compile(r"^\s*\d+:\s*(\s*)([A-Z][A-Za-z]*)")
PARAM_TAGS = {"TYPEPARAM", "PARAM", "EMPTYCLAUSE", "SPLITCLAUSE"}


def tasty_files(d):
    return sorted(p for p in Path(d).rglob("*.tasty"))


def inferred_members(teq, tasty):
    """The class members whose result type is inferred in this pickle: a VALDEF or DEFDEF directly in a TEMPLATE whose
    type tree is a type (its tag no `...tpt`), not a written type tree; synthetic members left out. Read from
    `teq tasty --trees`: (owner path, kind, name)."""
    code, out, err = process([teq, "tasty", "--trees", tasty])
    if code:
        raise ValueError(f"teq tasty --trees {tasty}: {err or out}")
    lines = out.split("\n")
    rows = []
    for i, line in enumerate(lines):
        m = re.match(r"^\s*\d+:(\s*)(TYPEDEF|VALDEF|DEFDEF|TEMPLATE)\(\d+\)\s+\d+\s+\[([^\]]*)\]", line)
        if m:
            rows.append((i, len(m.group(1)), m.group(2), m.group(3)))
        else:
            t = re.match(r"^\s*\d+:(\s*)(TEMPLATE)\(", line)
            if t:
                rows.append((i, len(t.group(1)), "TEMPLATE", ""))
    out_members = []
    stack = []  # (indent, kind, name)
    for (i, ind, tag, name) in rows:
        while stack and stack[-1][0] >= ind:
            stack.pop()
        if tag in MEMBER_TAGS and stack and stack[-1][1] == "TEMPLATE":
            # the first child after the clauses is the type tree
            j = i + 1
            child = None
            while j < len(lines):
                cm = re.match(r"^\s*\d+:(\s*)([A-Z][A-Za-z]*)", lines[j])
                if not cm:
                    j += 1
                    continue
                if len(cm.group(1)) <= ind:
                    break
                if len(cm.group(1)) == ind + 2:
                    if cm.group(2) in PARAM_TAGS:
                        j += 1
                        continue
                    child = cm.group(2)
                    break
                j += 1
            k = i + 1
            synthetic = False
            while k < len(lines):
                cm = re.match(r"^\s*\d+:(\s*)([A-Z][A-Za-z]*)", lines[k])
                if cm and len(cm.group(1)) <= ind:
                    break
                if cm and len(cm.group(1)) == ind + 2 and cm.group(2) == "SYNTHETIC":
                    synthetic = True
                k += 1
            if child and not child.endswith("tpt") and not synthetic and name not in ("<init>",):
                path = [n for (_, k, n) in stack if k == "TYPEDEF"]
                owner = ".".join(n.rstrip("$") for n in path)
                out_members.append((owner, "val" if tag == "VALDEF" else "def", name,
                                    all(n.endswith("$") for n in path)))
        stack.append((ind, tag, name))
    return out_members


SIG = re.compile(r"^(\s*)(?:@\S+\s+)*(?:<[^>]+>\s+)*(?:(?:private|protected|final|override|lazy|implicit|given|inline|"
                 r"transparent|erased|abstract|sealed|case|opaque|open)(?:\[[^\]]*\])?\s+)*(val|var|def|object|class|trait|type|"
                 r"module class|enum)\s+(\S+?)(?=[\[(:\s]|$)")


def signatures(teq, tasty):
    """`teq tasty --full`'s members: (owner path, kind, name) -> [(result type, without clauses)] in order, the type the
    text after the clauses' last top-level `: `, its ` = ...` dropped."""
    code, out, err = process([teq, "tasty", "--full", tasty])
    if code:
        raise ValueError(f"teq tasty --full {tasty}: {err or out}")
    found = {}
    stack = []
    for line in out.split("\n"):
        if not line.strip() or line.startswith("//") or line.startswith("package "):
            continue
        if line.strip() == "}":
            if stack:
                stack.pop()
            continue
        m = SIG.match(line)
        if not m:
            # a line the pattern does not read that opens a body (an enum case's `final case S(...) extends ... {`)
            # still owns its closing brace: a placeholder keeps the stack's pops in step, so the members after it
            # keep their owner
            if line.rstrip().endswith("{"):
                ind = len(line) - len(line.lstrip())
                while stack and stack[-1][0] >= ind:
                    stack.pop()
                stack.append((ind, None))
            continue
        ind, kind, name = len(m.group(1)), m.group(2), m.group(3)
        while stack and stack[-1][0] >= ind:
            stack.pop()
        if kind in ("val", "var", "def"):
            rest = line[m.end():]
            rest = re.sub(r"\s*=\s*\.\.\.\s*$", "", rest)
            i, depth = 0, 0
            while i < len(rest):
                c = rest[i]
                if c in "([":
                    depth += 1
                elif c in ")]":
                    depth -= 1
                elif depth == 0 and rest.startswith(": ", i):
                    break
                i += 1
            result = rest[i + 2:] if rest.startswith(": ", i) else ""
            owner = ".".join(n for (_, n) in stack if n is not None)
            found.setdefault((owner, "val" if kind in ("val", "var") else "def", name), []).append(
                (result.strip(), not re.match(r"\s*[\[(]", rest)))
        if line.rstrip().endswith("{"):
            stack.append((ind, name.rstrip("$")))
    return found


BINDER_LISTS = re.compile(r"\[((?:[A-Za-z_$][\w$]*(?:\s*(?:>:|<:)\s*[^,\]\[]+)?\s*,\s*)*[A-Za-z_$][\w$]*"
                          r"(?:\s*(?:>:|<:)\s*[^,\]\[]+)?)\]\s*(=>>|=>)")


NAME_LINE = re.compile(r"^\s*\d+\s+([a-z]+)\s+(.+?)\s*$")
# The name kinds that carry a compiler's number (teq tasty --names; dotty's NameKinds.UniqueNameKind): the only
# names the judge folds, by that fact and never by a spelling (a user's backticked `A$1` is a simple name).
GENERATED_KINDS = {"unique"}


def generated_names(teq, product_dir):
    """The names of a product's TASTy files whose kind is a compiler's numbered one, from each file's name table."""
    out = set()
    for t in tasty_files(product_dir):
        code, text, err = process([teq, "tasty", "--names", t])
        if code:
            raise ValueError(f"teq tasty --names {t}: {err or text}")
        for line in text.split("\n"):
            m = NAME_LINE.match(line)
            if m and m.group(1) in GENERATED_KINDS:
                out.add(m.group(2))
    return out


def normalise_type(text, generated=frozenset()):
    """Binders alpha-renamed: a type lambda's or a polymorphic function's parameters become X1, X2, ... in the order
    met, each renamed over the text it binds; a name the product's name table marks as a compiler's numbered one
    (`generated`) loses its number (`x$proxy1` becomes `x$proxy`). Nothing else is folded."""
    k = 0
    out = text
    for m in list(BINDER_LISTS.finditer(text)):
        names = [re.match(r"\s*([A-Za-z_$][\w$]*)", p).group(1) for p in m.group(1).split(",")]
        for n in names:
            k += 1
            out = re.sub(r"(?<![\w$.])" + re.escape(n) + r"(?![\w$])", f"X{k}", out)
    for g in sorted(generated, key=len, reverse=True):
        stem = re.sub(r"\d+$", "", g)
        if stem != g:
            out = re.sub(r"(?<![\w$])" + re.escape(g) + r"(?![\w$])", stem, out)
    return out


# item 3: what could not be read is never an agreeing observation
UNREAD = "<unread>"


def unread(value):
    """Whether an observation holds something the judge could not read (a member's signature not found)."""
    if isinstance(value, str):
        return value.startswith(UNREAD)
    if isinstance(value, dict):
        return any(unread(v) for v in value.values())
    if isinstance(value, list):
        return any(unread(v) for v in value)
    return False


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


PATHS = re.compile(r"(?:[\w.@+-]*/)+([\w.@+$-]+)")
TEQ_HEAD = re.compile(r"^(.*?):(\d+):(\d+): (migration warning|warning|error|info): ")
TEQ_UNPLACED = re.compile(r"^(migration warning|warning|error|info): ")
SUMMARY = re.compile(r"^\d+ (warning|error)s? found")


def unpath(text):
    """A path written in a message read as its last name, a symbol's id (`#4715`) dropped: the place a run happens to
    use and the order its compiler numbered symbols in are no observation."""
    return re.sub(r"#\d+", "#", PATHS.sub(r"\1", text)) if text else text


def teq_diags(text):
    """teq's diagnostics whole: (severity, file name, line, column, message lines), each message's paths unpathed."""
    return [[d[0], d[1], d[2], d[3], [unpath(l) for l in d[4]]] for d in teq_diagnostics(text)]


def teq_other(text):
    """What teq printed beside its diagnostics: the lines no diagnostic holds (a message without a place, such as a
    product it cannot write), the summary line left out, paths unpathed. A diagnostic holds its head, the indented
    lines after it and its message's lines up to the next head."""
    out = []
    in_diag = False
    for line in text.replace("\r", "").split("\n"):
        if not line.strip():
            continue
        if TEQ_HEAD.match(line) or TEQ_UNPLACED.match(line):
            in_diag = True
            continue
        if SUMMARY.match(line.strip()):
            in_diag = False
            continue
        if in_diag and (line.startswith(" ") or line.startswith("\t") or not re.match(r"^[^\s:]+\.(scala|java): ", line)):
            continue
        in_diag = False
        out.append(unpath(line.strip()))
    return out
