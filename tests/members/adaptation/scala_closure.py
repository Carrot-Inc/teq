"""The by-name step of the adaptation traversal in the tagged Scala sources."""
from collections import defaultdict
import re

from scope import EXTERNAL_ENTRIES, SCALA_ARMS, SCALA_ENTRIES, SCALA_RANGES

IDENT = r"[A-Za-z_$][\w$]*"
OP = r"[!#%&*+/:<=>?@\\^|~-]+"
DEF = re.compile(rf"^\s*(?:@[\w.]+\s+)*(?:(?:final|override|protected|private|inline|transparent|"
                 rf"implicit|abstract|infix)(?:\[\w+\])?\s+)*def\s+({IDENT}_{OP}|{IDENT}|{OP})")
WORD = re.compile(rf"(?<![\w$])({IDENT})(?![\w$])")
LOCAL = r"[a-z_][\w$]*"
PARAM = re.compile(rf"(?:[(,]|\busing)\s*(?:inline\s+|erased\s+|implicit\s+)*({IDENT})\s*:")
VALUE_PATTERN = re.compile(r"\b(?:val|var)\s+([^\n=]+)")
CASE_PATTERN = re.compile(r"\bcase\s+(?!class\b|object\b)([^=\n]+?)(?=\s+if\b|=>|\n|$)")
BLOCK = re.compile(r"(?:\b(?:then|else|do|try|catch|finally|match)|[{:])\s*$")
LAMBDA = re.compile(rf"(?<![\w$.])({LOCAL})\s*=>|\(([^()\n]*)\)\s*=>")
PATTERN_VAR = re.compile(rf"(?<![\w$.`])\b({LOCAL})\b(?![.(`])")
LEXEME = re.compile(r'//[^\n]*|/\*|\*/|"""[\s\S]*?"""|"(?:\\.|[^"\\\n])*"|'
                    r"'(?:\\.|[^'\\\n])'")
INTERPOLATION = re.compile(r"\$\{([^{}]*)\}|\$(" + IDENT + r")")


def code_lines(lines):
    """Mask comment and literal text, keeping line numbers, indentation and interpolated names."""
    source = "\n".join(lines)
    result = []
    pos = 0
    while match := LEXEME.search(source, pos):
        result.append(source[pos:match.start()])
        pos = match.end()
        token = match[0]
        if token == "/*":
            depth = 1
            for delimiter in re.finditer(r"/\*|\*/", source[pos:]):
                depth += 1 if delimiter[0] == "/*" else -1
                if depth == 0:
                    pos += delimiter.end()
                    break
            token = source[match.start():pos]
        masked = re.sub(r"[^\n]", " ", token)
        if token.startswith('"') and match.start() and source[match.start()-1].isalnum():
            for expr in INTERPOLATION.finditer(token):
                start, end = expr.span(1 if expr[1] is not None else 2)
                masked = masked[:start] + token[start:end] + masked[end:]
        result.append(masked)
    result.append(source[pos:])
    return "".join(result).split("\n")


def signature(text):
    match = DEF.match(text)
    if not match:
        return ""
    start = match.start(1)
    depth = 0
    for token in re.finditer(r"[\[\]()]|=>|=(?!=)", text[match.end(1):]):
        if token[0] in ("[", "("):
            depth += 1
        elif token[0] in ("]", ")"):
            depth -= 1
        elif token[0] == "=" and depth == 0:
            text = text[:match.end(1) + token.start()]
            break
    return " ".join(text[start:].split())


def bindings(text):
    local = set(PARAM.findall(signature(text)))
    patterns = VALUE_PATTERN.findall(text) + CASE_PATTERN.findall(text)
    for pattern in patterns:
        # An ascribed type or a guard does not introduce pattern variables.
        pattern = re.sub(r":\s*[\w$.]+(?:\[[^\]]*\])?", "", pattern)
        local.update(PATTERN_VAR.findall(pattern))
    lambdas = re.sub(r"\bcase\b[^\n]*?=>", "", text)
    for name, params in LAMBDA.findall(lambdas):
        if name:
            local.add(name)
        else:
            for param in params.split(","):
                if match := re.match(rf"\s*({LOCAL})\s*(?::|$)", param):
                    local.add(match[1])
    return local


def names(lines, inherited=frozenset()):
    """Filter lexical bindings in each block, preserving selected member names."""
    own = []
    nested = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if i and (DEF.match(line) or re.match(r"\s*case\b", line) or LAMBDA.search(line) or BLOCK.search(line)):
            end = body_end(lines, i)
            nested.append(lines[i:end])
            # A val whose RHS is a lambda still binds its name in the enclosing block.
            own.append(line.split("=", 1)[0] if re.match(r"\s*(?:lazy\s+)?(?:val|var)\b", line) else "")
            i = end
        else:
            own.append(line)
            i += 1

    text = "\n".join(own)
    locals_ = inherited | bindings(text)
    selected = set(re.findall(rf"\.\s*({IDENT})", text))
    result = selected | (set(WORD.findall(text)) - locals_)
    for child in nested:
        result.update(names(child, locals_))
    return result


def body_end(lines, start):
    line = lines[start]
    indent = len(line) - len(line.lstrip())
    end = start + 1
    while end < len(lines):
        line = lines[end]
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        end += 1
    return end


SCALA_FILES = set(SCALA_ENTRIES) | {file for file, _, _ in SCALA_RANGES}


class ScalaScope:
    def __init__(self, sources):
        self.sources = sources
        self.code = {file: code_lines(lines) for file, lines in sources.items()}
        self.by_name = defaultdict(set)
        self.positions = {}
        self.roots = set()
        self.range_names = set()
        for file, lines in self.code.items():
            for number, line in enumerate(lines, 1):
                if match := DEF.match(line):
                    key = (f"{file}:{number}", match[1])
                    self.positions[key] = (file, number - 1)
                    if file in SCALA_FILES and re.fullmatch(IDENT, match[1]):
                        self.by_name[match[1]].add(key)

        for file, entries in (SCALA_ENTRIES | EXTERNAL_ENTRIES).items():
            for number, name in entries:
                key = (f"{file}:{number}", name)
                if key not in self.positions:
                    raise ValueError(f"missing Scala source anchor {key[0]} def {name}")
                self.roots.add(key)
        for file, number, anchor, entry in SCALA_ARMS:
            if not re.search(r"(?<![\w$])" + re.escape(anchor) + r"(?![\w$])", sources[file][number-1]):
                raise ValueError(f"missing Scala source anchor {file}:{number} {anchor}")
            self.roots.add((f"{file}:{number}", entry))

        for file, start, end in SCALA_RANGES:
            self.range_names.update(names(["", *self.code[file][start-1:end]]))
            for i in range(start-1, end):
                if match := DEF.match(self.code[file][i]):
                    self.roots.add((f"{file}:{i+1}", match[1]))

    def body(self, key):
        file, number = key[0].rsplit(":", 1)
        i = int(number) - 1
        return self.code[file][i:body_end(self.sources[file], i)]

    def closure(self, ports):
        reached = set()
        by_name = set()
        pending = set(self.roots)
        called = self.range_names.copy()
        while called or pending:
            for name in called & self.by_name.keys():
                by_name.add(name)
                pending.update(self.by_name[name] - reached)
            reached.update(pending)
            called = set()
            for key in pending & ports:
                called.update(names(self.body(key)))
            pending.clear()
        return reached, by_name

    def check_exclusions(self, exclusions, expected):
        for key, argument in exclusions.items():
            loc, name = key
            if key not in self.positions:
                raise ValueError(f"{loc}: not-reached requires a def")
            why, _, detail = argument.partition(" ")
            if why == "other-overload":
                candidates = (k for k in expected if k[1] == name and k not in exclusions)
                if not any(signature("\n".join(self.body(k))) == detail for k in candidates):
                    raise ValueError(f"{loc}: no reached overload with signature {detail}")
            if why == "other-class":
                file, i = self.positions[key]
                if not in_class(self.code[file], i, detail):
                    raise ValueError(f"{loc}: def {name} outside declared class {detail}")


def in_class(lines, i, name):
    declaration = re.compile(rf"\b(?:class|trait|object|enum)\s+{re.escape(name)}\b")
    for j in range(i - 1, -1, -1):
        if declaration.search(lines[j]):
            indent = len(lines[j]) - len(lines[j].lstrip())
            if all(not line.strip() or len(line) - len(line.lstrip()) > indent
                   or line.lstrip().startswith(("extends ", "with ", ")")) for line in lines[j+1:i+1]):
                return True
    return False
