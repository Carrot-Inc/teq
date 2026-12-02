"""dotty 3.8.4's calls over its constraint handling: nodes, edges, boundaries, from the sources at the tag.

Usage: extract.py <scala3 checkout> <out dir>
Every file is read at the tag 3.8.4 with `git show` (never the checkout's working tree). Writes nodes.tsv, edges.tsv,
boundaries.tsv and ambiguous.tsv to <out dir>. RULES.md beside this script states each rule; resolve.tsv beside it is
the table of references resolved by reading, read here and applied before any rule.
"""
import collections
import csv
import os
import re
import subprocess
import sys

TAG = "3.8.4"
pattern_counts = collections.Counter()
forms = {}  # form -> [count, (path, line, text, recorded)]


def form(name, path, line, text, recorded):
    f = forms.setdefault(name, [0, None])
    f[0] += 1
    if f[1] is None:
        f[1] = (path, line, text.strip()[:140], recorded)
BASE = "compiler/src/dotty/tools/dotc/"
HERE = os.path.dirname(os.path.abspath(__file__))

# Rule U1: the universe's whole files.
WHOLE = [
    "core/ConstraintHandling.scala", "core/OrderingConstraint.scala", "core/Constraint.scala",
    "core/TyperState.scala", "core/GadtConstraint.scala", "core/PatternTypeConstrainer.scala",
    "core/TypeComparer.scala", "typer/Inferencing.scala", "typer/ProtoTypes.scala",
]
# Rule U2: the brief's named entry ranges outside the whole files (Implicits' eligibility, the implicit search's
# wildProto and its candidate states; Applications' widenEnumCase): a definition overlapping one joins.
ENTRY_RANGES = [("typer/Implicits.scala", 239, 364), ("typer/Implicits.scala", 1286, 1289),
                ("typer/Implicits.scala", 1429, 1432), ("typer/Applications.scala", 1697, 1697)]
# Rule B-cc: capture checking is the constraint programme's named boundary (its mechanisms' last row): its
# definitions stay outside the universe, whatever they touch.
CUT_DIRS = ("cc/",)
# Rule D: a selection of one of these names whose receiver's type is not read at its binding is taken on a Type,
# the root of the type layer: Type's definition is reached, and every overrider in a subclass by dispatch.
TYPE_FAMILY = {"stripTypeVar", "isRef", "widenUnionWithoutNull", "widenSingletons", "=:=", "findMember", "underlying",
               "&", "|", "bounds", "subst", "<:<", "frozen_<:<", "frozen_=:=", "relaxed_<:<", "widen", "dealias",
               "resultType", "unusableForInference", "isErroneous", "isMatchedBy", "reduced", "signature",
               "widenUnion", "instanceOpt", "atoms"}
# The boundaries' contract classes, by the defining file (units.md states each contract).
BOUNDARY_CLASSES = [
    ("cc/", "capture checking (the named boundary)"),
    ("core/Types.scala", "the type layer"), ("core/TypeOps.scala", "the type layer"),
    ("core/TypeApplications.scala", "the type layer"), ("core/TypeErasure.scala", "the type layer"),
    ("core/Substituters.scala", "the type layer"), ("core/TypeEval.scala", "the type layer"),
    ("core/Variances.scala", "the type layer"), ("core/TypeUtils.scala", "the type layer"),
    ("core/MatchTypes.scala", "the type layer"), ("core/TypeErrors.scala", "the type layer"),
    ("core/Denotations.scala", "symbols and denotations"), ("core/SymDenotations.scala", "symbols and denotations"),
    ("core/Symbols.scala", "symbols and denotations"), ("core/Flags.scala", "symbols and denotations"),
    ("core/Names", "symbols and denotations"), ("core/NameKinds.scala", "symbols and denotations"),
    ("core/NameOps.scala", "symbols and denotations"), ("core/StdNames.scala", "symbols and denotations"),
    ("core/Definitions.scala", "symbols and denotations"), ("core/Scopes.scala", "symbols and denotations"),
    ("core/Annotations.scala", "symbols and denotations"), ("core/SymUtils.scala", "symbols and denotations"),
    ("core/NamerOps.scala", "symbols and denotations"),
    ("core/Contexts.scala", "contexts, modes and settings"), ("core/Mode.scala", "contexts, modes and settings"),
    ("core/Phases.scala", "contexts, modes and settings"), ("core/Periods.scala", "contexts, modes and settings"),
    ("config/", "contexts, modes and settings"),
    ("ast/", "trees"), ("typer/", "the typer outside the programme"), ("inlines/", "inlining and macros"),
    ("quoted/", "inlining and macros"), ("staging/", "inlining and macros"), ("transform/", "phases"),
    ("reporting/", "reporting and printing"), ("printing/", "reporting and printing"),
]
# Rule P's layer: the type operations the comparer stands on.
P_FILES = {"core/Types.scala", "core/TypeOps.scala", "core/TypeApplications.scala"}
# Rule T: a definition's own lines touch the store (S) or the handling's state (H); rule E: they enter the relation.
STORE_CLASSES = {"OrderingConstraint", "Constraint", "TyperState", "GadtConstraint", "GadtState", "ProperGadtState"}
TOUCH_STORE = re.compile(r"\btyperState\b|\bTyperState\b|\bgadt\b|\bgadtState\b|\bmyConstraint\b|\bownedVars\b"
                         r"|\bsetNewTyperState\b|\bsetTyperState\b|\bwithTyperState\b|\bsetGadtState\b"
                         r"|\bsetFreshGADTBounds\b|\bwithoutGadt\b|\.constraint\b")
CH_FLAGS = ["frozenConstraint", "caseLambda", "homogenizeArgs", "comparedTypeLambdas", "canWidenAbstract", "poisoned",
            "myNecessaryConstraintsOnly", "addConstraintInvocations", "myTrustBounds", "trustBounds"]
CH_FLAGS_RE = re.compile(r"\b(?:" + "|".join(CH_FLAGS) + r")\b")
ENTER_RELATION = re.compile(r"\bTypeComparer\s*\.\s*[A-Za-z_]|\bcomparing\s*\(|\btypeComparer\b")
COMPARER_STATE = re.compile(r"\b(?:recCount|pendingSubTypes|monitoredIsSubType|needsGc|approx|leftRoot|myInstance|"
                            r"GADTused|opaquesUsed|successCount|totalCount|maxRecCount)\b")
# Rule M1's variables: the handling's state (CH 38-128) and the comparer's (TC 43-191) at the tag, each named once.
STATE_VARS = {"core/ConstraintHandling.scala": CH_FLAGS,
              "core/TypeComparer.scala": ["state", "pendingSubTypes", "recCount", "monitored", "maxErrorLevel",
                                          "errorNotes", "needsGc", "canCompareAtoms", "GADTused", "opaquesUsed",
                                          "myInstance", "successCount", "totalCount", "approx", "leftRoot",
                                          "frozenGadt", "joined", "sameLevel", "sames"]}
STATE_OWNERS = {"core/ConstraintHandling.scala": {"ConstraintHandling", "TypeComparer", "MatchReducer",
                                                  "ExplainingTypeComparer", "ProperGadtState"},
                "core/TypeComparer.scala": {"TypeComparer", "MatchReducer", "ExplainingTypeComparer"}}

# Parents inside the universe, for inherited lookup and dispatch (read at the class headers at the tag).
PARENTS = {
    "TypeComparer": ["ConstraintHandling", "PatternTypeConstrainer"],
    "MatchReducer": ["TypeComparer"],
    "ExplainingTypeComparer": ["TypeComparer"],
    "OrderingConstraint": ["Constraint"],
    "ProperGadtState": ["ConstraintHandling", "GadtState"],
    "FreshContext": ["Context"],
    "FunProto": ["ApplyingProto", "FunOrPolyProto"],
    "PolyProto": ["FunOrPolyProto"],
    "ViewProto": ["ApplyingProto"],
    "FunProtoTyped": ["FunProto"],
    "UnapplyFunProto": ["FunProto"],
    "CachedSelectionProto": ["SelectionProto"],
    "CachedViewProto": ["ViewProto"],
}
# Scala library and JDK names: a selection or infix use of one of these is a library call, never an edge.
LIBRARY = set("""apply update map flatMap foreach filter filterNot exists forall find foldLeft foldRight fold reduce
head tail isEmpty nonEmpty length size get getOrElse orElse contains toList toSet toMap mkString zip zipWithIndex
collect collectFirst take drop reverse last init indices iterator hashCode equals toString ne eq isInstanceOf
asInstanceOf unapply copy sum max min sortBy sortWith groupBy distinct mapConserve sameElements lengthCompare
corresponds add remove clear put updated removed keys values keySet isDefined assert require println print format
stripMargin split trim startsWith endsWith toArray result empty newBuilder addOne addAll dropWhile takeWhile span
partition flatten transpose count indexWhere indexOf lastIndexOf slice splitAt padTo prepended appended concat diff
union intersect subsetOf toIndexedSeq toVector toSeq view lazyZip tabulate fill range until to by tapEach nn
zipWithConserve filterConserve mapWithIndexConserve exists_and contains_and getClass asScala""".split())
OPERATOR = re.compile(r"[!#%&*+\-/<=>?@\\^|~:]+$")
KEYWORDS = set("""def val var if then else match case new this super true false null return while do for yield try
catch finally throw import with extends using given inline type object class trait end private protected override
final lazy _ export enum sealed abstract implicit erased transparent opaque infix open""".split())
SKIP_OPERATORS = {"=", "=>", "<-", ":", "::", ":::", "|", "&", "@", "#", "=:", "<:", ">:", "?", "*", "+", "-", "/", "%",
                  "==", "!=", "<", ">", "<=", ">=", "&&", "||", "!", "++", "+=", "-=", "++=", "->", "<<", ">>", "^",
                  "~", "*=", "|=", "&=", ":+", "+:", "..."}
# The operators kept as calls: Types' relation and lattice forwarders (Types 1004-1360 at the tag) and the bounds'.
RELATION_OPERATORS = {"<:<", "frozen_<:<", "=:=", "frozen_=:=", "relaxed_<:<", "&", "|", "safe_&", "frozen_<:<"}

DEF_RE = re.compile(
    r"^(\s*)((?:(?:override|private|protected|final|inline|transparent|implicit|lazy|abstract|sealed|case|open|"
    r"infix|erased|opaque)(?:\[[\w.]+\])?\s+)*)(def|class|trait|object|val|var|enum|type)\s+"
    r"(`[^`]+`|[A-Za-z$][A-Za-z0-9$]*(?:_[A-Za-z0-9$]+)*(?:_[!#%&*+\-/:<=>?@\\^|~]+)?|[!#%&*+\-/:<=>?@\\^|~]+)")
EXTENSION_DEF = re.compile(r"^(\s*)extension\b.*\bdef\s+([A-Za-z_$][\w$]*|[!#%&*+\-/:<=>?@\\^|~]+)")
DEF_NAME = re.compile(r"\bdef\s+(?:`[^`]+`|[A-Za-z_$][A-Za-z0-9$]*(?:_[A-Za-z0-9$]+)*(?:_[^\s(\[\w]+)?|[^\s\w(\[]+)")
IDENT = re.compile(r"[A-Za-z_$][A-Za-z0-9$]*(?:_[A-Za-z0-9$]+)*_?(?:_[!#%&*+\-/:<=>?@\\^|~]+|(?<=_)[!#%&*+\-/:<=>?@\\^|~]+)?|[!#%&*+\-/<=>?@\\^|~:]+")
CONTINUATION = re.compile(r"^\s*(?:[})\]]|end\b|\.(?!\.)|\|\||&&|else\b|catch\b|finally\b|yield\b|do\b|then\b|with\b"
                          r"|extends\b|=>|\+\+|::|:::|\+)")


def show(path):
    return subprocess.run(["git", "-C", SCALA3, "show", f"{TAG}:{BASE}{path}"], check=True,
                          capture_output=True, text=True).stdout


def strip(text):
    """Comments and string literals blanked, the line structure kept. An interpolated string's `${...}` is code and
    may span lines; its nested strings are blanked in turn."""
    out = []
    n = len(text)

    def blank(a, b):
        out.append("".join("\n" if ch == "\n" else " " for ch in text[a:b]))

    def fill(a, b):
        # a one-line string's text: its non-space characters a placeholder that is no space, no identifier and no
        # operator character, so that `em"... ${param} ..."` cannot read as the space between two tokens (`em param`,
        # an infix call)
        out.append("".join(ch if ch in "\n " else "\u00b7" for ch in text[a:b]))

    def code(i, until_brace):
        depth = 0
        while i < n:
            c = text[i]
            if text.startswith("//", i):
                j = text.find("\n", i)
                j = n if j < 0 else j
                blank(i, j); i = j
            elif text.startswith("/*", i):
                d, j = 1, i + 2
                while j < n and d:
                    if text.startswith("/*", j):
                        d += 1; j += 2
                    elif text.startswith("*/", j):
                        d -= 1; j += 2
                    else:
                        j += 1
                blank(i, j); i = j
            elif c == '"':
                interp = i > 0 and (text[i - 1].isalnum() or text[i - 1] == "_")
                i = string(i, interp)
            elif c == "'" and i + 2 < n and (text[i + 2] == "'" or (text[i + 1] == "\\" and text.find("'", i + 2) - i <= 7)):
                j = text.find("'", i + 2 if text[i + 1] != "\\" else i + 3)
                blank(i, j + 1); i = j + 1
            else:
                if until_brace:
                    if c == "{":
                        depth += 1
                    elif c == "}":
                        if depth == 0:
                            return i
                        depth -= 1
                out.append(c); i += 1
        return i

    def string(i, interp):
        triple = text.startswith('"""', i)
        q = 3 if triple else 1
        blank(i, i + q)
        j = i + q
        while j < n:
            if triple and text.startswith('"""', j):
                k = j + 3
                while k < n and text[k] == '"':
                    k += 1
                blank(j, k)
                return k
            ch = text[j]
            if not triple and ch == '"':
                blank(j, j + 1)
                return j + 1
            if not triple and ch == "\n":
                return j
            if interp and text.startswith("$$", j):
                blank(j, j + 2); j += 2
            elif interp and text.startswith("${", j):
                blank(j, j + 2)
                j = code(j + 2, True)
                if j < n:
                    blank(j, j + 1); j += 1
            elif ch == "\\" and not triple:
                fill(j, j + 2); j += 2
            elif triple:
                # a triple-quoted string's lines stay blank, as the parse reads a line's indentation from its text
                blank(j, j + 1); j += 1
            else:
                fill(j, j + 1); j += 1
        return j

    code(0, False)
    return "".join(out)

class Entity:
    def __init__(self, kind, name, line, indent, parent, path):
        self.kind, self.name, self.line, self.indent, self.parent, self.path = kind, name, line, indent, parent, path
        self.end = line
        self.children = []
        self.params = set()
        self.locals = set()
        self.abstract = False
        self.arity = None
        self.touch = set()
        self.rule = ""
        self.ptypes = {}
        self.supers = []
        self.override = False
        self.contextual = False
        self.inline = False

    def owner_class(self):
        p = self.parent
        while p is not None and p.kind == "def":
            p = p.parent
        return p

    def is_member(self):
        return self.parent is not None and self.parent.kind != "def"

    def qual(self):
        parts = []
        e = self
        while e is not None:
            parts.append(e.name + ("$" if e.kind == "object" else ""))
            e = e.parent
        return ".".join(reversed(parts))

    def ident(self):
        return f"{self.qual()}@{self.line}"


def split_top(s):
    parts, depth, cur = [], 0, ""
    for c in s:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            parts.append(cur); cur = ""
        else:
            cur += c
    parts.append(cur)
    return parts


def header(stripped_lines, start):
    """A def header's parameter names, its first value clause's arity range, and whether it is abstract. The header is
    read whole: its clauses to their closing brackets (a parameter's default value is inside them), then its result
    type, to the `=` or `{` that begins a body; a line at the clauses' depth that begins another definition, or the end
    of the class body, ends a header without one (an abstract declaration)."""
    text = "\n".join(stripped_lines[start:min(start + 40, len(stripped_lines))]) + "\n"
    m = re.search(DEF_NAME, text)
    if not m:
        return set(), None, False
    i = m.end()
    names, arity, depth, clause, clauses = set(), None, 0, "", []
    abstract = True
    while i < len(text):
        c = text[i]
        if c in "([":
            clause = c if depth == 0 else clause + c
            depth += 1
        elif c in ")]":
            depth -= 1
            clause += c
            if depth == 0:
                clauses.append(clause)
        elif depth:
            clause += c
        elif c == "=" and text[i + 1:i + 2] not in (">", "=") and text[i - 1:i] not in ("=", "!", "<", ">"):
            abstract = False
            break
        elif c == "{":
            abstract = False
            break
        elif c == "\n":
            rest = text[i + 1:]
            nxt = rest.split("\n", 1)[0]
            if not rest.strip() or re.match(NEXT_MEMBER, nxt):
                break
        i += 1
    for cl in clauses:
        if cl.startswith("("):
            inner = cl[1:-1]
            for p in re.finditer(r"(?:^|,)\s*(?:using\s+|implicit\s+|erased\s+|inline\s+)?([A-Za-z_$][\w$]*)\s*:", inner):
                names.add(p.group(1))
            if arity is None and not re.match(r"\s*(?:using|implicit)\b", inner):
                parts = [p for p in split_top(inner) if p.strip()]
                defaults = sum(1 for p in parts if re.search(r"[^=<>!]=[^=>]", p))
                arity = (len(parts) - defaults, len(parts))
    return names, arity, abstract


# A class body's self type: `this: T =>` or `self: T with U =>`, its first statement.
SELF_TYPE = re.compile(r"\s*(?:this|[a-z_][\w$]*)\s*:\s*([A-Z][\w$.]*(?:\[[^\]]*\])?(?:\s+with\s+[A-Z][\w$.]*(?:\[[^\]]*\])?)*)"
                       r"\s*=>\s*$")

# A line that begins another member or ends the enclosing body: a def header without `=` before it is abstract.
NEXT_MEMBER = re.compile(r"\s*(?:$|\}|@|end\b|(?:(?:override|private|protected|final|inline|transparent|implicit|lazy|"
                         r"abstract|sealed|case|open|erased|infix)(?:\[[^\]]*\])?\s+)*(?:def|val|var|type|class|trait|"
                         r"object|enum|given|import|export)\b)")


def class_parents(stripped_lines, start):
    """The simple names of a class header's parents (after `extends`, split at `with` and top-level commas)."""
    text = ""
    for k in range(start, min(start + 8, len(stripped_lines))):
        text += " " + stripped_lines[k]
        if re.search(r"\{\s*$|:\s*$|\bextends\b.*(?:\{|:)\s*$", stripped_lines[k]) or re.search(r"^\s*$", stripped_lines[k]):
            break
    m = re.search(r"\bextends\b(.*)", text)
    if not m:
        return []
    rest = m.group(1)
    depth, cur, parts = 0, "", []
    for c in rest:
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        elif depth == 0 and c in "{:=":
            break
        if depth == 0 and c == ",":
            parts.append(cur); cur = ""
        else:
            cur += c
    parts.append(cur)
    out = []
    for part in parts:
        for q in re.split(r"\bwith\b", part):
            n = re.match(r"\s*([A-Za-z_$][\w$.]*)", q)
            if n:
                out.append(n.group(1).split(".")[-1])
    return out


def param_types(stripped_lines, start):
    """A def header's parameters with their written types: name -> type text."""
    text = ""
    for k in range(start, min(start + 14, len(stripped_lines))):
        text += stripped_lines[k] + " "
        if re.search(r"(?<![=!<>:])=(?![=>])|\{\s*$", stripped_lines[k]):
            break
    out = {}
    for m in re.finditer(r"([A-Za-z_$][\w$]*)\s*:\s*([A-Za-z_$][\w$.]*(?:\s*\|\s*[A-Za-z_$][\w$.]*)*)", text):
        out.setdefault(m.group(1), m.group(2))
    return out


def parse(path, text):
    stripped = strip(text).split("\n")
    entities, stack = [], []
    previous = ""
    for k, line in enumerate(stripped):
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        # a def whose body begins on the next line at the def's own indentation (`def f(...) =` then
        # `trace(...):` beneath it: Inferencing 713-714, ProtoTypes 86-87) keeps that line as its body
        body_here = (previous.rstrip().endswith("=") and stack and stack[-1].kind == "def"
                     and indent == stack[-1].indent and not DEF_RE.match(line))
        previous = line
        while stack:
            top = stack[-1]
            if indent > top.indent or (indent == top.indent and (CONTINUATION.match(line) or body_here)):
                break
            stack.pop()
        for top in stack:
            top.end = k + 1
        m = DEF_RE.match(line)
        ext = None if m else EXTENSION_DEF.match(line)
        if m or ext:
            if m:
                kind, name = m.group(3), m.group(4).strip("`")
            else:
                kind, name = "def", ext.group(2)
            if kind == "type":
                continue
            parent = stack[-1] if stack else None
            if kind in ("val", "var") and parent is not None and parent.kind == "def":
                parent.locals.add(name)
                continue
            e = Entity(kind, name, k + 1, indent, parent, path)
            e.override = bool(m and "override" in m.group(2))
            if kind == "def":
                e.params, e.arity, e.abstract = header(stripped, k)
                htext = " ".join(stripped[k:min(k + 6, len(stripped))])
                e.contextual = bool(re.search(r"\(\s*(?:using|implicit)\b", htext.split("=")[0]))
                e.inline = bool(m and "inline" in m.group(2))
                e.ptypes = param_types(stripped, k)
            else:
                e.supers = class_parents(stripped, k)
            if parent is not None:
                parent.children.append(e)
            entities.append(e)
            stack.append(e)
        elif stack and stack[-1].kind == "def":
            top = stack[-1]
            for v in re.finditer(r"\b(?:val|var)\s+([A-Za-z_$][\w$]*)", line):
                top.locals.add(v.group(1))
            for v in re.finditer(r"\b(?:val|var)\s*\(([^)]*)\)", line):
                for w in re.findall(r"[A-Za-z_$][\w$]*", v.group(1)):
                    top.locals.add(w)
            for v in re.finditer(r"\b([a-z_$][\w$]*)\s*(?::\s*[\w.\[\] ]+)?\s*=>", line):
                top.locals.add(v.group(1))
            for v in re.finditer(r"\bcase\s+(?:\(?\s*)?([a-z_$][\w$]*)\b", line):
                top.locals.add(v.group(1))
            for v in re.finditer(r"\bfor\s*\(?\s*([a-z_$][\w$]*)\s*<-", line):
                top.locals.add(v.group(1))
    return entities, stripped


def own_lines(e):
    skip = set()
    for c in e.children:
        skip.update(range(c.line, c.end + 1))
    return [l for l in range(e.line, e.end + 1) if l not in skip]


def type_or_pattern_position(line, pos):
    """True where an operator at pos is in a type (after `:` or inside `[...]` at its clause, or between two type
    names: `AppliedType | TypeRef`, `Type | Null`) or a case pattern."""
    head = line[:pos]
    if re.search(r"(?<![.\w])[A-Z][\w$]*(?:\[[^\]]*\])?\s*$", head) and re.match(r"[^\s]*\s*[A-Z][\w$]*(?![\w$]*\s*\()", line[pos:].lstrip("|&").lstrip()):
        return True
    if re.match(r"\s*case\b", line) and "=>" in line[pos:]:
        return True
    depth = 0
    for i in range(len(head) - 1, -1, -1):
        c = head[i]
        if c in ")]}":
            depth += 1
        elif c in "([{":
            if depth == 0:
                return c == "["
            depth -= 1
        elif depth == 0:
            if c == ":" and head[i - 1:i] != ":" and head[i + 1:i + 2] != ":":
                return True
            if c in "=,;" or head[i - 1:i + 1] == "=>":
                return False
    return False



def top_level_stop(line, start, stops):
    """The first offset at or after `start` where one of `stops` (regexes) matches at bracket depth zero, else len."""
    depth = 0
    i = start
    while i < len(line):
        c = line[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        elif depth == 0:
            for rx in stops:
                if re.match(rx, line[i:]):
                    return i
        i += 1
    return len(line)


def pattern_position(line, pos):
    """True where an identifier at `pos` stands in a pattern: a `case` clause's pattern (up to its guard's `if` or its
    `=>`; `case class` and `case object` are definitions), a `val`/`var` pattern definition's left side (up to its
    `=`), or a generator's pattern (before its `<-`). `C(...)` there is an extractor pattern: no construction runs
    (Typer.typedUnApply; a case class's synthetic unapply reads the fields)."""
    m = re.match(r"\s*case\b(?!\s+(?:class|object)\b)", line)
    if m:
        end = top_level_stop(line, m.end(), [r"\bif\b", r"=>"])
        return m.end() <= pos < end
    m = re.match(r"\s*(?:(?:private|protected|final|override|lazy|implicit|inline)\s+)*(?:val|var)\s+", line)
    if m and re.match(r"[A-Z(]", line[m.end():]):
        end = top_level_stop(line, m.end(), [r"=(?![=>])", r":(?!:)"])
        return m.end() <= pos < end
    g = top_level_stop(line, 0, [r"<-"])
    if g < len(line):
        return pos < g
    return False

def call_arity(text, pos):
    rest = text[pos:]
    m = re.match(r"\s*(\[[^\]]*\])?\s*\(", rest)
    if not m or re.match(r"\s*using\b", rest[m.end():]):
        return None
    i = m.end()
    depth, cur, parts = 1, "", []
    while i < len(rest) and depth:
        c = rest[i]
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                break
        if c == "," and depth == 1:
            parts.append(cur); cur = ""
        else:
            cur += c
        i += 1
    if depth:
        return None  # the clause runs past the line: not counted
    parts.append(cur)
    return len([p for p in parts if p.strip()])


def main():
    global SCALA3
    SCALA3, out = sys.argv[1], sys.argv[2]
    files = subprocess.run(["git", "-C", SCALA3, "ls-tree", "-r", "--name-only", TAG, BASE], check=True,
                           capture_output=True, text=True).stdout.split()
    files = sorted(f[len(BASE):] for f in files if f.endswith(".scala"))
    texts = {f: show(f) for f in files}
    parsed = {f: parse(f, texts[f]) for f in files}
    parsed_raw = {f: texts[f].split("\n") for f in files}
    alldefs = {}
    by_name = collections.defaultdict(list)
    for f, (ents, stripped) in parsed.items():
        for e in ents:
            if e.kind != "def" and not (e.kind in ("val", "var") and any(
                    f == ff and e.line <= b and e.end >= a for ff, a, b in ENTRY_RANGES)):
                continue  # a class-level val joins only inside a named entry range (rule U2: wildProto)
            alldefs[e.ident()] = e
            by_name[e.name].append(e)
            text = "\n".join(stripped[l - 1] for l in own_lines(e))
            oc = e.owner_class()
            if oc is not None and oc.name in STORE_CLASSES:
                e.touch.add("S")
            if TOUCH_STORE.search(text):
                e.touch.add("S")
            if re.search(r"(?<![.\w])constraint\b", text) and "constraint" not in e.params | e.locals:
                e.touch.add("S")
            if CH_FLAGS_RE.search(text):
                e.touch.add("H")
            if ENTER_RELATION.search(text):
                e.touch.add("E")
            if COMPARER_STATE.search(text):
                e.touch.add("C")
            e.vars = set()
            oc = e.owner_class()
            for vf, names in STATE_VARS.items():
                if oc is None or oc.name not in STATE_OWNERS[vf]:
                    continue
                for v in names:
                    if v in e.params or v in e.locals:
                        continue
                    for vm in re.finditer(r"(?<![.\w$])" + re.escape(v) + r"\b(\s*(?:[-+]?=(?![=>])))?", text):
                        e.vars.add(v + (":w" if vm.group(1) else ":r"))

    universe = {}
    for i, e in alldefs.items():
        if e.path.startswith(CUT_DIRS):
            continue
        if e.path in WHOLE:
            e.rule = "U1"
        elif any(e.path == f and e.line <= b and e.end >= a and not any(
                c.kind == "def" and c.line <= a and c.end >= b for c in e.children) for f, a, b in ENTRY_RANGES):
            e.rule = "U2"
        elif e.touch & {"S", "H"}:
            e.rule = "T"
        elif "E" in e.touch:
            e.rule = "E"
        if e.rule:
            universe[i] = e

    resolve_table = {}
    rpath = os.path.join(HERE, "resolve.tsv")
    if os.path.exists(rpath):
        with open(rpath) as fh:
            rows = csv.DictReader((l for l in fh if l.strip() and not l.startswith("#")), delimiter="\t")
            for r in rows:
                resolve_table[(r["file"], r["line"], r["name"])] = r

    supers = collections.defaultdict(set)
    for f, (ents, stripped) in parsed.items():
        for e in ents:
            if e.kind in ("class", "trait", "object", "enum"):
                supers[e.name].update(e.supers)
    for k, v in PARENTS.items():
        supers[k].update(v)
    # A class's self type (`this: ConstraintHandling =>` as its body's first statement): its members are in scope in the
    # class's body, as dotty types a bare name through the self type's members (GadtConstraint 169, 226, 265). It is no
    # parent: the class's definitions override nothing of it, so it joins the lookup of a bare name alone, never the
    # lineage that dispatch and overriding read.
    selfs = collections.defaultdict(list)
    for f, (ents, stripped) in parsed.items():
        for e in ents:
            if e.kind not in ("class", "trait", "object", "enum"):
                continue
            for j in range(e.line, min(e.line + 12, len(stripped))):
                t = stripped[j]
                sm = SELF_TYPE.match(t)
                if sm:
                    selfs[e.name].extend(re.split(r"\s+with\s+", sm.group(1).strip()))
                    break
                if t.strip() and not re.match(r"\s*$", t) and re.match(NEXT_MEMBER, t) and t.strip() not in ("", "}"):
                    break
    subs = collections.defaultdict(set)
    for k, v in supers.items():
        for p_ in v:
            subs[p_].add(k)

    def self_members(cls_name, name):
        """The members named `name` of `cls_name`'s self types and their parents, nearest first."""
        out = []
        for st in selfs.get(cls_name, ()):
            for cname in lineage(re.match(r"[\w$.]+", st).group(0).split(".")[-1]):
                ms = [c for c in by_name.get(name, []) if c.is_member() and c.parent.name == cname
                      and c.parent.kind != "object"]
                if ms:
                    out.extend(m for m in ms if m not in out)
                    break
        return out

    def class_simple(c):
        return c.name if c is not None else ""

    def lineage(cls_name):
        """The class and its parents, nearest first: the parsed class headers with PARENTS merged (one hierarchy)."""
        out, todo = [], [cls_name]
        while todo:
            c = todo.pop(0)
            if c not in out:
                out.append(c)
                todo.extend(sorted(supers.get(c, ())))
        return out

    def members_of(cls_name, name, pool):
        return [e for e in pool.get(name, []) if e.is_member() and e.parent.name == cls_name]

    def collapse(cands):
        """Of an override family, the topmost definition; the others are reached by dispatch."""
        keep = []
        for c in cands:
            oc = c.owner_class()
            above = [d for d in cands if d is not c and d.owner_class() is not None and oc is not None
                     and d.owner_class().name in lineage(oc.name)[1:]]
            if not above:
                keep.append(c)
        return keep

    def overriders(target, pool):
        oc = target.owner_class()
        if oc is None or not target.is_member():
            return []
        res = []
        for e in pool.get(target.name, []):
            eo = e.owner_class()
            if e is target or not e.is_member() or eo is None:
                continue
            if oc.name in lineage(eo.name)[1:] and (e.override or target.abstract) and same_params(e, target):
                res.append(e)
        return res

    def same_params(a, b):
        """An override keeps the parameter types; an overload of another parameter type is no override. The count of
        parameters decides, not of those without a default: an override may drop a default it inherits
        (OrderingConstraint.addLess 669 overrides Constraint.addLess 109, whose `direction` has one)."""
        ta, tb = list(a.ptypes.values()), list(b.ptypes.values())
        na = a.arity[1] if a.arity else None
        nb = b.arity[1] if b.arity else None
        return na == nb and (not ta or not tb or ta[0].split("[")[0] == tb[0].split("[")[0])

    RECEIVERS = [
        (r"(?<![.\w])(?:ctx|\w*Ctx|outer|ctx\.outer)\s*\.\s*$", ["Context"]),
        (r"\b(?:comparing|explained)\s*\(\s*_\s*\.\s*$", ["TypeComparer"]),
        (r"(?<![.\w])\w*[pP]hase\s*\.\s*$", ["Phase"]),
        (r"(?<![.\w])pool\s*\.\s*$", ["TSContextPool"]),
        (r"(?<![.\w])(?:typer|ctx\.typer|retyper)\s*\.\s*$", ["Typer"]),
        (r"(?<![.\w])state\s*\.\s*$", ["FunProtoState"], "typer/ProtoTypes.scala"),
        (r"(?:\btyperState|\bTyperState\(\)|\bts|\bstate|\bnewState|\btargetState|\bcommitTarget|\bpreviousState|"
         r"\bpassedTyperState|\bprotoTyperState|\bsavedState|\bnestedState)\s*\.\s*$", ["TyperState"]),
        (r"(?:\bconstraint|\bc|\bc1|\bc2|\bcurrent|\bthat|\bother|\bpre|\bleft|\bright|\bnewConstraint|\bmyConstraint|"
         r"\binitialConstraint|\bsavedConstraint|\bsaved|\bpreConstraint|\bpreGadt|\bleftGadt|\bthis)\s*\.\s*$",
         ["Constraint", "OrderingConstraint", "GadtConstraint"]),
        (r"(?:\bgadt|\bmyGadt)\s*\.\s*$", ["GadtConstraint"]),
        (r"(?:\bgadtState|\bctx\.gadtState)\s*\.\s*$", ["GadtState", "ProperGadtState"]),
        (r"\bTypeComparer\s*\.\s*$", ["TypeComparer$"]),
        (r"\bTyperState\s*\.\s*$", ["TyperState$"]),
        (r"\bInferencing\s*\.\s*$", ["Inferencing$"]),
        (r"\bProtoTypes\s*\.\s*$", ["ProtoTypes$"]),
        (r"\bOrderingConstraint\s*\.\s*$", ["OrderingConstraint$"]),
        (r"\bGadtConstraint\s*\.\s*$", ["GadtConstraint$"]),
        (r"(?:\bcomparing\s*\(\s*_|\bcmp|\bcomparer|\btypeComparer|\bctx\.typeComparer)\s*\.\s*$", ["TypeComparer"]),
        (r"\b(?:tvar|tv|typeVar|tvar1|tvar2)\s*\.\s*$", ["TypeVar"]),
    ]
    RECEIVERS = [(re.compile(r[0]), r[1], r[2] if len(r) > 2 else None) for r in RECEIVERS]

    imports = {}
    for f, (ents, stripped) in parsed.items():
        names = set()
        for line in stripped:
            for m in re.finditer(r"\bimport\s+([\w.]+)\.(?:\*|\{|given\b)", line):
                names.add(m.group(1).split(".")[-1])
            for m in re.finditer(r"\bimport\s+([\w.]+)\.\{([^}]*)\}", line):
                names.add(m.group(1).split(".")[-1])
        imports[f] = names

    def closure_of(start, rel):
        out, todo = set(start), list(start)
        while todo:
            v = todo.pop()
            for w in rel.get(v, ()):
                if w not in out:
                    out.add(w); todo.append(w)
        return out

    def static_type(e, l, recv):
        """The written type of a simple receiver at line l of e: a case pattern, a parameter, a typed val."""
        p = e
        while p is not None and p.kind == "def":
            ents_, stripped_ = parsed[p.path]
            for k in range(l if p is e else p.end, p.line - 1, -1):
                t = stripped_[k - 1]
                m = re.search(r"\bcase\s+" + re.escape(recv) + r"\s*:\s*([A-Za-z_$][\w$.]*(?:\[[^\]]*\])?(?:\s*\|\s*[A-Za-z_$][\w$.]*)*)", t)
                if m and k <= l:
                    return [x.strip().split("[")[0].split(".")[-1] for x in m.group(1).split("|")]
                m = re.search(r"\bcase\s+" + re.escape(recv) + r"\s*@\s*([A-Z][\w$]*)", t)
                if m and k <= l:
                    return [m.group(1)]
                m = re.search(r"\b(?:val|var)\s+" + re.escape(recv) + r"\s*:\s*([A-Za-z_$][\w$.]*)", t)
                if m and k <= l:
                    return [m.group(1).split(".")[-1]]
                if re.search(r"\b(?:val|var)\s+" + re.escape(recv) + r"\s*=", t) and k <= l:
                    return None
            if recv in p.ptypes:
                return [x.strip().split(".")[-1] for x in p.ptypes[recv].split("|")]
            p = p.parent
        return None

    def by_static_type(cands, types, e):
        """Of `cands`, the definitions a receiver of static type `types` reaches: the inherited one (static) and the
        overriders in its subclasses (dispatch)."""
        ups = closure_of(types, supers)
        downs = closure_of(types, subs)
        static, dispatch = [], []
        for c in cands:
            if c.parent.kind == "object":
                continue
            o = c.parent.name
            if o in ups:
                static.append(c)
            elif o in downs:
                dispatch.append(c)
        static = collapse(static)
        # a subclass's definition is reached by dispatch only where it overrides (an `override`, or the static
        # definition is abstract); a subclass's overload of another parameter type is not (TypeBounds.&(TypeBounds))
        abstract = any(c.abstract for c in static)
        dispatch = [c for c in dispatch if not static or ((c.override or abstract) and any(same_params(c, t) for t in static))]
        return static, dispatch

    def obj_name(c):
        return c.parent.name + ("$" if c.parent.kind == "object" else "")

    def resolve(e, l, m, line):
        """The definitions (of the whole compiler) a reference names, the edge kind and how; None for none."""
        name = m.group(0)
        before = line[:m.start()]
        if re.match(r"\s*\.\s*$", before):
            # a selection continuing the previous line: its receiver is that line's end
            stripped_ = parsed[e.path][1]
            k = l - 2
            while k >= 0 and not stripped_[k].strip():
                k -= 1
            if k >= 0:
                before = stripped_[k].rstrip() + before.strip()
        selection = bool(re.search(r"(?<!\.)\.\s*$", before))
        if re.match(r"\s*=(?![=>])", line[m.end():]) and not OPERATOR.match(name):
            # an assignment: the setter where one is defined (dotty's `constraint = c` calls `constraint_=`); a named
            # argument or a variable's assignment otherwise
            setter = name + "_="
            if selection:
                # a selected member's assignment calls its setter on the same receiver (TyperState 186,
                # `targetState.constraint = constraint`, is `constraint_=`, 65-70): resolved below as a selection of the
                # setter; a var assigned without a setter's definition writes a field and calls nothing
                name = setter
            else:
                p = e
                while p is not None:
                    if p.kind != "def":
                        for cname in lineage(p.name):
                            ms = [c for c in by_name.get(setter, []) if c.is_member() and c.parent.name == cname
                                  and c.parent.kind != "object"]
                            if ms:
                                return ms, "lexical", "an assignment: the setter"
                        break
                    p = p.parent
                return None
        infix = (not selection and bool(re.search(r"[\w)\]]\s+$", before)) and
                 not re.search(r"\b(?:new|case|val|var|def|extends|with|import|return|if|else|then|match|yield|do|"
                               r"while|throw|given|using|export|try|finally|catch|end|lazy|inline|not|assert)\s+$", before)
                 and not (re.match(r"[A-Za-z_$]", name) and re.match(r"\s*[(\[]", line[m.end():]))
                 and bool(re.match(r"\s+(?!(?:else|then|match|do|yield|catch|finally|with|if)\b)[\w(_!\"'`-]",
                                   line[m.end():])))
        if re.search(r"(?<![\w.])end\s+$", before):
            return None
        if OPERATOR.match(name):
            if name not in RELATION_OPERATORS or type_or_pattern_position(line, m.start()):
                return None
            infix, selection = True, False
        if not selection and not infix:
            if name in e.params or name in e.locals:
                return None
            p = e
            while p is not None:
                if p.kind == "def":
                    loc = [c for c in p.children if c.kind == "def" and c.name == name]
                    if loc:
                        return loc, "lexical", "local definition"
                    if p is not e and (name in p.params or name in p.locals):
                        return None
                else:
                    # The members of `this` in the body: the class's own and inherited ones, and its self type's
                    # (dotty's `this.type & SelfType`): one set, from which the arity rule below picks an overload.
                    via_self = self_members(p.name, name)
                    for cname in lineage(p.name):
                        ms = [c for c in by_name.get(name, []) if c.is_member() and c.parent.name == cname
                              and (c.parent is p if cname == p.name else c.parent.kind != "object")]
                        if ms:
                            how = "member" if cname == p.name else f"inherited from {cname}"
                            if via_self:
                                return ms + via_self, "lexical", how + "; with the self type's of the name"
                            return ms, "lexical", how
                    if via_self:
                        return via_self, "lexical", "through the self type " + ",".join(selfs[p.name])
                    if any(c.name == name and c.kind in ("val", "var") for c in p.children):
                        return None
                p = p.parent
            objs = [c for c in by_name.get(name, []) if c.is_member() and c.parent.kind == "object"
                    and c.parent.name in imports.get(e.path, ())]
            if objs:
                return objs, "lexical", "an imported object's member"
            return None
        cands = [c for c in by_name.get(name, []) if c.is_member()]
        if not cands:
            return None
        if selection:
            if re.search(r"(?<![.\w])this\s*\.\s*$", before) and e.owner_class() is not None:
                for cname in lineage(e.owner_class().name):
                    ms = [c for c in cands if c.parent.name == cname]
                    if ms:
                        return ms, "selection", "this"
                for st in selfs.get(e.owner_class().name, ()):
                    for cname in lineage(re.match(r"[\w$.]+", st).group(0).split(".")[-1]):
                        ms = [c for c in cands if c.parent.name == cname]
                        if ms:
                            return ms, "selection", f"this, through the self type {st}"
            for rx, classes, only in RECEIVERS:
                if (only is None or only == e.path) and rx.search(before):
                    within = set()
                    for k in classes:
                        within |= {x + ("$" if k.endswith("$") else "") for x in closure_of([k.rstrip("$")], supers)}
                    got = collapse([c for c in cands if obj_name(c) in within])
                    if got:
                        return got, "selection", "receiver read (" + "/".join(classes) + ")"
                    break
            om = re.search(r"(?<![.\w])([A-Z][\w$]*)\s*\.\s*$", before)
            if om:
                got = [c for c in cands if c.parent.kind == "object" and c.parent.name == om.group(1)]
                return (got, "selection", f"the object {om.group(1)}") if got else None
        if selection and re.search(r"(?<![.\w])super(?:\[\w+\])?\s*\.\s*$", before) and e.owner_class() is not None:
            oc = e.owner_class()
            ups = closure_of(supers.get(oc.name, ()), supers)
            got = collapse([c for c in cands if c.parent.name in ups and c.parent.kind != "object"])
            return (got, "selection", "super: the parents' definition") if got else None
        kind = "selection" if selection else "infix"
        if len({c.parent.qual() for c in cands}) > 1:
            rm = re.search(r"(?<![.\w)\]])([a-z_$][\w$]*)\s*\.\s*$", before) if selection else \
                re.search(r"(?<![.\w)\]])([a-z_$][\w$]*)\s+$", before)
            types = static_type(e, l, rm.group(1)) if rm else None
            if types:
                static, dispatch = by_static_type(cands, types, e)
                if static or dispatch:
                    return (static + dispatch, kind + "-typed",
                            f"receiver {rm.group(1)}: {'|'.join(types)} read at its binding; "
                            f"static {','.join(c.parent.name for c in static) or '-'}; "
                            f"dispatch {','.join(c.parent.name for c in dispatch) or '-'}")
                return None
        if name in LIBRARY:
            return None  # the receiver was not read as one of the universe's classes: a library or JDK call
        if name in TYPE_FAMILY and len({c.parent.qual() for c in cands}) > 1:
            static, dispatch = by_static_type(cands, ["Type"], e)
            if static or dispatch:
                return (static + dispatch, kind + "-typed",
                        f"receiver not read at a binding: taken as a Type (rule D); "
                        f"static {','.join(c.parent.name for c in static) or '-'}; "
                        f"dispatch {','.join(c.parent.name for c in dispatch) or '-'}")
        cands = collapse(cands)
        if len({c.parent.qual() for c in cands}) == 1:
            return cands, kind, "one class of the compiler defines the name"
        if all(c.ident() not in universe for c in cands):
            return cands, kind, "outside the universe whatever the receiver"
        return cands, kind + "-AMBIGUOUS", "several classes define the name; the receiver is not read here"

    class_index = collections.defaultdict(list)
    for f, (ents, stripped) in parsed.items():
        if f in WHOLE:
            for e in ents:
                if e.kind in ("class", "trait", "object"):
                    class_index[e.name].append(e)

    def scan(nodes, members_in):
        """References of `nodes`, each resolved: (caller, targets, file, line, kind, how)."""
        refs = []
        for ident_, e in sorted(nodes.items(), key=lambda kv: (kv[1].path, kv[1].line)):
            ents, stripped = parsed[e.path]
            for l in own_lines(e):
                line = stripped[l - 1]
                start = 0
                raw = parsed_raw[e.path][l - 1]
                if re.search(r"(?<![\w.])for\b(?!\s*\()", line) or re.search(r"(?<![\w.])for\s*\(", line):
                    form("a for comprehension: its map/flatMap/withFilter/foreach are not in the text (no edge)",
                         e.path, l, raw, "none: counted")
                if "${" in line:
                    form("a macro splice: its expansion is not in the text (no edge)", e.path, l, raw, "none: counted")
                if l == e.line:
                    hm = re.search(DEF_NAME, line) if e.kind == "def" else re.search(r"\b(?:val|var)\s+[\w$]+", line)
                    start = hm.end() if hm else 0
                for m in IDENT.finditer(line, start):
                    name = m.group(0)
                    if name in KEYWORDS:
                        continue
                    key = (e.path, str(l), name)
                    if key in resolve_table:
                        r = resolve_table[key]
                        targets = [] if r["callee"] == "-" else [alldefs[t] for t in r["callee"].split(",")]
                        refs.append((ident_, targets, e.path, l, "read", r["how"]))
                        continue
                    if name[0].isupper() and not re.search(r"\.\s*$", line[:m.start()]) and \
                            not re.search(r"\bnew\s+$", line[:m.start()]) and pattern_position(line, m.start()):
                        # Rule P1: `C(...)` in a pattern is an extractor pattern, not a construction: the call is the
                        # companion's explicit unapply/unapplySeq where the source defines one; a case class's
                        # synthetic one reads the fields and calls nothing (ProtoTypes 779, `case FunProto(...)`)
                        if re.match(r"\s*[(\[]", line[m.end():]):
                            ex = [c for u in ("unapply", "unapplySeq") for c in by_name.get(u, [])
                                  if c.is_member() and c.parent.kind == "object" and c.parent.name == name]
                            if ex:
                                refs.append((ident_, ex, e.path, l, "pattern", f"the extractor pattern {name}(...): its unapply"))
                                form("an extractor pattern with an explicit unapply: an edge to it", e.path, l, raw,
                                     ",".join(c.ident() for c in ex))
                            else:
                                pattern_counts["case class pattern: the synthetic unapply, no call"] += 1
                                form("a case class pattern: the synthetic unapply reads the fields (no edge)", e.path, l,
                                     raw, "none: counted")
                        else:
                            form("a typed pattern or a pattern's type: no call (no edge)", e.path, l, raw, "none")
                        continue
                    if pattern_position(line, m.start()) and re.match(r"\s*@", line[m.end():]):
                        form("a pattern's @ binder: a local, no call (no edge)", e.path, l, raw, "none")
                        continue
                    if name[0].isupper() and not re.search(r"\.\s*$", line[:m.start()]):
                        # Rule N2: `new C` or `C(` of a class of a universe file: its overriding members run on the
                        # instance (a TypeMap's apply, an accumulator's foldOver, a traverser's traverse)
                        if re.search(r"\bnew\s+$", line[:m.start()]) or re.match(r"\s*[(\[]", line[m.end():]):
                            cls = [c for c in class_index.get(name, []) if c.kind in ("class", "trait")]
                            for c in cls:
                                targets = [d for d in c.children if d.kind == "def" and d.override]
                                if targets:
                                    refs.append((ident_, targets, e.path, l, "instance",
                                                 f"new {name}: the overriding members run on the instance (rule N2)"))
                        continue
                    got = resolve(e, l, m, line)
                    rest = line[m.end():]
                    if got is None:
                        if OPERATOR.match(name) and not type_or_pattern_position(line, m.start()):
                            if name.endswith(":") and len(name) > 1:
                                form("a right-associative operator (the library's): no edge, counted", e.path, l, raw,
                                     "none: counted")
                            elif name not in RELATION_OPERATORS and name not in ("=", "=>", "<-", "@", ":", "|", "_"):
                                form("an operator outside the relation's set (the library's): no edge, counted",
                                     e.path, l, raw, "none: counted")
                        elif re.match(r"[a-z_$]", name) and re.match(r"\s*\(", rest) and \
                                not re.search(r"\.\s*$", line[:m.start()]) and \
                                (name in e.params or name in e.locals):
                            if re.match(r"\s*\([^()]*\)\s*=(?![=>])", rest):
                                form("update by sugar on a value (`x(i) = v`): no edge, counted", e.path, l, raw,
                                     "none: counted")
                            else:
                                form("apply by sugar on a value (`f(x)`, f a parameter or local): no edge, counted",
                                     e.path, l, raw, "none: counted")
                        continue
                    cands, kind, how = got
                    rec = ",".join(c.ident() for c in cands[:3]) + (" ..." if len(cands) > 3 else "")
                    if any(c.name.endswith("_=") for c in cands) and not name.endswith("_="):
                        form("an assignment to a member: its setter", e.path, l, raw, rec)
                    if kind.startswith("infix") and OPERATOR.match(name):
                        form("an infix operator of the relation's set: an edge to it", e.path, l, raw, rec)
                    elif kind.startswith("infix"):
                        form("an alphanumeric method written infix: an edge to it", e.path, l, raw, rec)
                    if "super:" in how:
                        form("a super call: the parents' definition", e.path, l, raw, rec)
                    if kind.endswith("AMBIGUOUS"):
                        form("a name several classes define, its receiver not read: every candidate, listed in ambiguous.tsv",
                             e.path, l, raw, rec)
                    if any(c.contextual for c in cands) and not re.match(r"\s*(?:\[[^\]]*\])?\s*\(\s*using\b", rest):
                        form("a call of a def with a using/implicit clause: its contextual arguments are not in the "
                             "text; an edge is missing only where the argument the search finds is a given def or "
                             "conversion that computes (a Context is passed as a value): an upper bound, counted",
                             e.path, l, raw, rec)
                    if any(c.inline for c in cands):
                        form("a call of an inline def: an edge to it (its body's calls are its own edges)", e.path, l,
                             raw, rec)
                    if not re.match(r"\s*[(\[]", rest) and any(c.arity is not None for c in cands) and \
                            not re.match(r"\s*=(?![=>])", rest) and not kind.startswith("infix"):
                        form("a reference to a def that takes parameters with no argument list after it on its line "
                             "(an eta-expansion, an application continued on the next line, or a name a def with "
                             "parameters shares): the edge the name rules give", e.path, l, raw, rec)
                    n = call_arity(line, m.end())
                    if n is not None and len(cands) > 1:
                        fit = [c for c in cands if c.arity is not None and c.arity[0] <= n <= c.arity[1]]
                        if fit and len(fit) < len(cands):
                            cands = fit
                            how += f"; overload by arity {n}"
                            form("an overloaded name resolved by its argument count alone", e.path, l, raw,
                                 ",".join(c.ident() for c in cands[:3]))
                            if len({c.parent.qual() for c in cands}) == 1:
                                kind = kind.replace("-AMBIGUOUS", "") + "-overload"
                    refs.append((ident_, cands, e.path, l, kind, how))
        return refs

    # Rule P: a definition of the Types layer (P_FILES) that a universe definition names, and whose own lines name a
    # definition of rules U1, T or E unambiguously, stands on a path between two: it joins; repeated until nothing
    # joins. Everything else the universe names is a boundary (RULES.md).
    rounds = 0
    while True:
        rounds += 1
        refs = scan(universe, None)
        joined = 0
        for (caller, cands, path, l, kind, how) in refs:
            if kind.endswith("-AMBIGUOUS") or len(cands) > 3:
                continue
            for c in cands:
                if c.ident() in universe or c.path not in P_FILES:
                    continue
                sub = scan({c.ident(): c}, None)
                if any(not k.endswith("-AMBIGUOUS") and any(t.ident() in universe and t.rule in ("U1", "U2", "T", "E")
                                                             for t in ts) for (_, ts, _, _, k, _) in sub):
                    c.rule = "P"
                    universe[c.ident()] = c
                    joined += 1
        if not joined:
            break

    # Rule N: a definition nested in a universe definition (a local function, or a method of a local or anonymous
    # class it makes) that no reference reaches is reached from its encloser: its instance is made and used there.
    reached = {c.ident() for (_, cands, _, _, _, _) in refs for c in cands}
    for i, e in sorted(universe.items()):
        if i in reached or e.parent is None:
            continue
        p = e.parent
        while p is not None and p.kind != "def":
            if p.parent is not None and p.parent.kind == "def":
                p = p.parent
                break
            p = None
        if p is not None and p.ident() in universe and p is not e:
            refs.append((p.ident(), [e], e.path, p.line, "nested",
                         "a nested definition no reference names, reached from its encloser (rule N)"))

    edges, ambiguous = [], []
    boundary = collections.defaultdict(list)
    for (caller, cands, path, l, kind, how) in refs:
        inside = [c for c in cands if c.ident() in universe]
        outside = [c for c in cands if c.ident() not in universe]
        if kind.endswith("-AMBIGUOUS"):
            ambiguous.append((caller, path, l, cands[0].name, [c.ident() for c in cands]))
            continue  # no edge: ambiguous.tsv holds it, and closure.py's check that it cannot change the closure
        for c in inside:
            edges.append((caller, c.ident(), path, l, kind, how))
            for o in overriders(c, by_name):
                if o.ident() in universe:
                    edges.append((caller, o.ident(), path, l,
                                  "dispatch-abstract" if c.abstract else "dispatch-override",
                                  f"{o.owner_class().name} {'implements' if c.abstract else 'overrides'} "
                                  f"{c.owner_class().name}.{c.name}"))
        if outside and not inside:
            boundary[outside[0].name].append((caller, path, l, [c.ident() for c in outside], how))
        elif outside:
            boundary[outside[0].name].append((caller, path, l, [c.ident() for c in outside], how + " (also inside)"))

    seen, uniq = set(), []
    for ed in edges:
        k = (ed[0], ed[1], ed[3])
        if k not in seen:
            seen.add(k)
            uniq.append(ed)
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "edges.tsv"), "w") as fh:
        fh.write("caller\tcallee\tcaller_file\tcaller_line\tkind\thow\n")
        for ed in sorted(uniq, key=lambda x: (x[2], x[3], x[0], x[1])):
            fh.write("\t".join(map(str, ed)) + "\n")
    with open(os.path.join(out, "nodes.tsv"), "w") as fh:
        fh.write("node\tfile\tline\tend\trule\ttouch\tabstract\tstate_vars\n")
        for i, e in sorted(universe.items(), key=lambda kv: (kv[1].path, kv[1].line)):
            fh.write(f"{i}\t{e.path}\t{e.line}\t{e.end}\t{e.rule}\t{''.join(sorted(e.touch)) or '-'}\t"
                     f"{'yes' if e.abstract else 'no'}\t{','.join(sorted(getattr(e, 'vars', ()))) or '-'}\n")
    # Every abstract declaration of the universe with its implementations, whether or not a call reaches it: the
    # relation dispatch reads (`overriders`), written whole so that a reader never infers it from the calls alone.
    # `-`: none found in the universe (the reader places such a declaration as unresolved, never ahead).
    with open(os.path.join(out, "implementations.tsv"), "w") as fh:
        fh.write("declaration\tfile\tline\timplementations\n")
        for i, e in sorted(universe.items(), key=lambda kv: (kv[1].path, kv[1].line)):
            if not e.abstract:
                continue
            impl = sorted(c.ident() for c in overriders(e, by_name))
            if not impl:
                form("an abstract declaration with no implementation among the universe's classes (an anonymous "
                     "class's member, `new C { def m = ... }`, is not read as one): written unresolved, placed at the "
                     "switch, never ahead", e.path, e.line, e.ident(), "unresolved")
            fh.write(f"{i}\t{e.path}\t{e.line}\t{','.join(impl) or '-'}\n")
    def contract_class(path):
        for prefix, label in BOUNDARY_CLASSES:
            if path.startswith(prefix):
                return label
        return "utilities and the rest"

    def reenters(c):
        """The boundary definition's own lines name a node (one level): it can come back into the universe."""
        ents, stripped = parsed[c.path]
        text = "\n".join(stripped[l - 1] for l in own_lines(c))
        hits = sorted({w for w in re.findall(r"[A-Za-z_$][\w$]*", text) if w in uni_names and w not in LIBRARY})
        return hits

    uni_names = {e.name for e in universe.values()} - {"apply", "map", "show", "toString", "unapply"}
    with open(os.path.join(out, "boundaries.tsv"), "w") as fh:
        fh.write("name\tcalls\tclass\treenters\tdefined_at\tfirst_callers\n")
        for name, sites in sorted(boundary.items(), key=lambda kv: (-len(kv[1]), kv[0])):
            cands = sorted({c for s in sites for c in s[3]})
            where = sorted({f"{alldefs[c].path}:{alldefs[c].line}" for c in cands})
            classes = sorted({contract_class(alldefs[c].path) for c in cands})
            back = sorted({h for c in cands for h in reenters(alldefs[c])})
            first = "; ".join(f"{p}:{l}" for _, p, l, _, _ in sites[:3])
            fh.write(f"{name}\t{len(sites)}\t{' | '.join(classes)}\t{','.join(back[:6]) or '-'}\t"
                     f"{', '.join(where[:4])}{' ...' if len(where) > 4 else ''}\t{first}\n")
    with open(os.path.join(out, "ambiguous.tsv"), "w") as fh:
        fh.write("caller\tfile\tline\tname\tcandidates\n")
        for u in ambiguous:
            fh.write(f"{u[0]}\t{u[1]}\t{u[2]}\t{u[3]}\t{','.join(u[4])}\n")
    # The forms the extractor reads as no call, or cannot resolve, COUNTED and named: an edge the source does not show
    # is worse than a missing one that is counted.
    with open(os.path.join(out, "forms.tsv"), "w") as fh:
        fh.write("form\tcount\tfirst place\tits line at the tag\trecorded\n")
        for fname, (n, ex) in sorted(forms.items()):
            path, line, text, recorded = ex
            fh.write(f"{fname}\t{n}\t{path}:{line}\t{text}\t{recorded}\n")
    print(f"universe {len(universe)} definitions ({rounds} rounds of rule P), {len(uniq)} edges, "
          f"{len(boundary)} boundary names, {len(ambiguous)} ambiguous references")


if __name__ == "__main__":
    main()
