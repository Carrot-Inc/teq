#!/usr/bin/env python3
"""started_locals.py [<script>...] | --self-test: no function a script starts in the background (`name ... &`) from inside
another function READS a variable a function above it declares `local` before it has given that variable a value of
its own (tests/gate-coverage.sh runs it over tests/gate.sh).

bash's locals are dynamic: a function started with `&` from inside F runs with F's locals, and with those of every
function that called F, in place of the globals of the same names. tests/gate.sh's compare_on, started from
compare_half, once read compare_half's local `ready` (its machines ready) in place of the global look command of
that name, and sent every comparison machine an empty command. This check finds that class by the text:
- each function's body, one-line and nested definitions their own functions (a nested one runs only where called);
- its commands in order (cut at ; & | && || and line ends), each command's reads before its assignments: `$x`,
  `${x...}` and `: ${x:=1}` read x (an escaped `\\$x` and a single-quoted one never do, nor a quoted heredoc's body);
  `x=`, `local x`, `declare x`, `read x`, `printf -v x`, `mapfile x`, `readarray x` and `for x in` give x a value;
  the quotes read as the shell nests them (a substitution inside double quotes a fresh context, an unquoted
  heredoc's body expanding with its quotes text), and a body the reader cannot follow failing as not read;
- the functions each starts with `&`, and every function they call, in order: a read of a name before the function
  (or the one that called it at that point) gave it a value is a read of the caller's.
A started function's such read of a name a function above it on the stack declares local fails, named with both
functions. A deliberate read is written as an argument instead. Exits 1 on a failure. --self-test plants the six
forms, each with and without the fault, an escaped dollar, the original shadow, the nested quotes and heredocs, and
two bodies it cannot read, and counts them."""
import re
import sys

NAME = r"[A-Za-z_][A-Za-z0-9_]*"
FUNC = re.compile(r"^(\s*)(?:function\s+)?(" + NAME + r")\s*\(\)\s*\{\s*$")
ONE_LINE = re.compile(r"^\s*(?:function\s+)?(" + NAME + r")\s*\(\)\s*\{(.*)\}\s*$")
READ = re.compile(r"\$\{?(" + NAME + r")")
DEFAULT = re.compile(r"\$\{(" + NAME + r"):?=")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(" + NAME + r")\1")
SPECIAL = {"0", "1", "@", "*", "#", "?", "$", "!", "-", "_"}


class Unreadable(Exception):
    """A body the reader cannot follow as the shell would: the check refuses it rather than read it wrongly."""


def literal_free(line):
    """The line with what never expands taken out: single-quoted text, escaped dollars, a comment."""
    line = line.replace("\\\\", "")
    line = line.replace("\\$", "")
    line = re.sub(r"'[^']*'", "''", line)
    return re.sub(r"(^|\s)#.*$", r"\1", line)


def parse(text):
    """{name: [body lines]}: every function, one-line and nested ones their own, a nested one's lines out of its
    parent's; a quoted heredoc's body is no line of any (it never expands)."""
    lines, skip = [], None
    for raw in text.splitlines():
        if skip is not None:
            if raw.strip() == skip:
                skip = None
            continue
        # a quoted heredoc's tag, read on the line as written (its quotes are the mark of a body that never expands)
        m = HEREDOC.search(re.sub(r"(^|\s)#.*$", r"\1", raw.replace("\\$", "")))
        if m and m.group(1):
            skip = m.group(2)
        lines.append(raw)
    funcs = {}

    def read_body(i, indent, name):
        body = []
        while i < len(lines):
            line = lines[i]
            if re.match(r"^" + re.escape(indent) + r"\}\s*$", line):
                return body, i + 1
            m = FUNC.match(line)
            o = ONE_LINE.match(line)
            if m:
                inner, i = read_body(i + 1, m.group(1), m.group(2))
                funcs[m.group(2)] = inner
                continue
            if o:
                funcs[o.group(1)] = [o.group(2)]
                i += 1
                continue
            body.append(line)
            i += 1
        raise Unreadable("%s: no line `}` at its opening line's indentation closes it" % name)

    i = 0
    while i < len(lines):
        m = FUNC.match(lines[i])
        o = ONE_LINE.match(lines[i])
        if m:
            body, i = read_body(i + 1, m.group(1), m.group(2))
            funcs[m.group(2)] = body
            continue
        if o:
            funcs[o.group(1)] = [o.group(2)]
        i += 1
    return funcs


def literal_free_body(body):
    """The body's lines with what never expands taken out, read as the shell reads them across lines and in nesting: a
    single-quoted string spanning lines (an awk or a python program) is taken out whole; inside double quotes an
    apostrophe or a hash is text, and a command substitution `$( )` or backquotes open a fresh context whose quotes
    are its own until they close; an ANSI-C string `$'...'` is taken out, its escaped apostrophes within it; an unquoted heredoc's body expands and its quotes and hashes are text (a quoted one's
    lines are gone already, `parse`); an escaped character is no expansion; a comment runs to its line's end. A quote
    or a substitution still open at the body's end raises Unreadable."""
    text, out, i, n = "\n".join(body), [], 0, len("\n".join(body))
    # the contexts: None, code at the top; an int, code inside a substitution opened within double quotes (its
    # parentheses still open); '`', code inside backquotes; '"', double quotes
    stack, tags = [None], []
    while i < n:
        c, top = text[i], stack[-1]
        if c == "\\" and i + 1 < n:
            i += 2
            continue
        if top == '"':
            if c == '"':
                stack.pop()
            elif text.startswith("$(", i):
                stack.append(1)
                out.append("$(")
                i += 2
                continue
            elif c == "`":
                stack.append("`")
            out.append(c)
            i += 1
            continue
        if text.startswith("$'", i):
            # an ANSI-C string: no expansion, a backslash escapes its next character, an apostrophe among them
            j = i + 2
            while j < n and text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                raise Unreadable("an ANSI-C string open at its end")
            out.append("''")
            i = j + 1
            continue
        if c == "'":
            j = text.find("'", i + 1)
            if j < 0:
                raise Unreadable("a single quote open at its end")
            out.append("''")
            i = j + 1
            continue
        if c == '"':
            stack.append('"')
        elif c == "`":
            if top == "`":
                stack.pop()
            else:
                stack.append("`")
        elif c == "#" and (i == 0 or text[i - 1] in " \t\n;("):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        elif isinstance(top, int) and c == "(":
            stack[-1] += 1
        elif isinstance(top, int) and c == ")":
            stack[-1] -= 1
            if stack[-1] == 0:
                stack.pop()
        elif text.startswith("<<", i) and not text.startswith("<<<", i):
            m = re.match(r"<<(-?)\s*(['\"]?)(" + NAME + r")\2", text[i:])
            if m and not m.group(2):
                tags.append((m.group(3), m.group(1) == "-"))
        elif c == "\n" and tags:
            # the bodies of the heredocs this line opened, a line each: their expansions read, their quotes, hashes and
            # backquotes text
            out.append(c)
            i += 1
            for tag, tabs in tags:
                while True:
                    if i >= n:
                        raise Unreadable("a heredoc's body without its line " + tag)
                    j = text.find("\n", i)
                    j = n if j < 0 else j
                    line, i = text[i:j], j + 1
                    if (line.lstrip("\t") if tabs else line) == tag:
                        break
                    out.append(re.sub(r"\\.", "", line).translate(str.maketrans("", "", "'\"#`")) + "\n")
            tags = []
            continue
        out.append(c)
        i += 1
    if stack != [None]:
        raise Unreadable({'"': "a double quote open at its end", "`": "a backquote open at its end"}.get(
            stack[-1], "a substitution inside double quotes open at its end"))
    return "".join(out).split("\n")


def commands(body):
    """The body's commands in order, each (its text, whether it is started in the background)."""
    out = []
    for text in literal_free_body(body):
        parts = re.split(r"(&&|\|\||;;|[;&|])", text)
        for k in range(0, len(parts), 2):
            cmd = parts[k].strip()
            sep = parts[k + 1] if k + 1 < len(parts) else ""
            if cmd:
                out.append((cmd, sep == "&"))
    return out


def assigned(cmd):
    """The names a command gives a value."""
    words = cmd.replace("(", " ( ").replace(")", " ) ").split()
    names = set()
    i = 0
    while i < len(words) and re.match(r"^" + NAME + r"\+?=", words[i]):
        names.add(re.match(NAME, words[i]).group(0))
        i += 1
    if i >= len(words):
        return names
    w, rest = words[i], words[i + 1:]
    if w in ("local", "declare", "typeset", "export", "readonly"):
        names |= {re.match(NAME, x).group(0) for x in rest if re.match(NAME, x) and not x.startswith("-")}
    elif w == "read":
        j = 0
        while j < len(rest) and rest[j].startswith("-"):
            j += 2 if rest[j] in ("-p", "-d", "-n", "-N", "-t", "-u", "-i") else 1
        names |= {x for x in rest[j:] if re.fullmatch(NAME, x)}
        if "-a" in rest:
            k = rest.index("-a")
            if k + 1 < len(rest) and re.fullmatch(NAME, rest[k + 1]):
                names.add(rest[k + 1])
    elif w == "printf" and len(rest) > 1 and rest[0] == "-v" and re.fullmatch(NAME, rest[1]):
        names.add(rest[1])
    elif w in ("mapfile", "readarray"):
        j = 0
        while j < len(rest) and rest[j].startswith("-"):
            j += 2 if rest[j] in ("-d", "-n", "-O", "-s", "-u", "-C", "-c") else 1
        names.add(rest[j] if j < len(rest) and re.fullmatch(NAME, rest[j]) else "MAPFILE")
    elif w == "for" and rest and re.fullmatch(NAME, rest[0]):
        names.add(rest[0])
    return names


def reads(cmd):
    """The names a command reads: its expansions, a `${x:=...}` default among them."""
    return {n for n in READ.findall(cmd) if n not in SPECIAL} | set(DEFAULT.findall(cmd))


def check(path, text=None):
    try:
        funcs = parse(text if text is not None else open(path).read())
    except Unreadable as e:
        return ["%s: %s: the check refuses what it cannot follow" % (path, e)], 0, 0
    unread = []
    for f in sorted(funcs):
        try:
            commands(funcs[f])
        except Unreadable as e:
            unread.append("%s: %s: its body is not read (%s): the check refuses what it cannot follow" % (path, f, e))
            funcs[f] = []
    names = set(funcs)
    local = {}
    for f, body in funcs.items():
        local[f] = set()
        for cmd, _ in commands(body):
            words = cmd.split()
            if words and words[0] == "local":
                local[f] |= assigned(cmd)

    def called(cmd):
        return {n for n in names if re.search(r"(?:^|[\s({]|\$\()" + re.escape(n) + r"(?![A-Za-z0-9_-])", cmd)
                and not re.match(r"^\s*" + re.escape(n) + r"\s*\(\)", cmd)}

    memo = {}

    def outside(f, stack=()):
        """The names f reads before giving them a value, its callees' at their call."""
        if f in memo:
            return memo[f]
        if f in stack:
            return set()
        given, found = set(), set()
        for cmd, _ in commands(funcs[f]):
            for n in reads(cmd) - given:
                found.add(n)
            for g in sorted(called(cmd) - {f}):
                found |= outside(g, stack + (f,)) - given
            given |= assigned(cmd)
        memo[f] = found
        return found

    callers = {f: set() for f in funcs}
    for f in funcs:
        for cmd, _ in commands(funcs[f]):
            for g in called(cmd) - {f}:
                callers[g].add(f)

    def above(f):
        seen, todo = set(), [f]
        while todo:
            g = todo.pop()
            if g not in seen:
                seen.add(g)
                todo += callers[g]
        return seen

    fails, pairs = [], 0
    for f in sorted(funcs):
        for cmd, background in commands(funcs[f]):
            if not background:
                continue
            for g in sorted(called(cmd)):
                pairs += 1
                shadowing = {}
                for h in above(f):
                    for n in local[h]:
                        shadowing.setdefault(n, h)
                for n in sorted(outside(g) & set(shadowing)):
                    fails.append("%s: %s, started by %s, reads `%s` before giving it a value, which %s declares local" % (path, g, f, n, shadowing[n]))
    fails = sorted(set(fails)) + unread
    return fails, len(funcs), pairs


def run(paths):
    status = 0
    for p in paths:
        fails, n, pairs = check(p)
        for x in fails:
            print("FAIL " + x)
        print("started-locals: %s: %d functions, %d started from inside another; %d failed" % (p, n, pairs, len(fails)))
        status = status or (1 if fails else 0)
    return status


def self_test():
    parent = "parent() {\n  local x=20\n  child &\n  wait\n}\n"
    plants = [
        ("the original shadow: a read of the caller's local", "child() {\n  echo \"$x\"\n}\n", True),
        ("an escaped dollar is no read", "child() {\n  printf \"%s\\n\" \"\\$x\"\n}\n", False),
        ("a single-quoted dollar is no read", "child() {\n  echo '$x'\n}\n", False),
        ("a dollar in a single-quoted program over lines is no read",
         "child() {\n  echo a | awk '\n    { print $x }'\n}\n", False),
        ("a dollar after an apostrophe inside double quotes is a read", "child() {\n  echo \"it's $x\"\n}\n", True),
        ("read gives a value first", "child() {\n  read -r x <<< \"7\"\n  echo \"$x\"\n}\n", False),
        ("read after the read of the caller's", "child() {\n  echo \"$x\"\n  read -r x <<< \"7\"\n}\n", True),
        ("printf -v gives a value first", "child() {\n  printf -v x '%s' 7\n  echo \"$x\"\n}\n", False),
        ("printf -v after the read", "child() {\n  echo \"$x\"\n  printf -v x '%s' 7\n}\n", True),
        ("mapfile gives a value first", "child() {\n  mapfile -t x < /dev/null\n  echo \"${x[@]}\"\n}\n", False),
        ("mapfile after the read", "child() {\n  echo \"${x[@]}\"\n  mapfile -t x < /dev/null\n}\n", True),
        ("a default reads the caller's where it is set", "child() {\n  : ${x:=1}\n  echo \"$x\"\n}\n", True),
        ("a default of a name given a value first", "child() {\n  local x=\n  : ${x:=1}\n}\n", False),
        ("a nested function called after the value", "child() {\n  inner() {\n    echo \"$x\"\n  }\n  x=3\n  inner\n}\n", False),
        ("a nested function called before the value", "child() {\n  inner() {\n    echo \"$x\"\n  }\n  inner\n  x=3\n}\n", True),
        ("a nested function never called", "child() {\n  inner() {\n    echo \"$x\"\n  }\n  x=3\n}\n", False),
        ("local before the read", "child() {\n  local x=30\n  echo \"$x\"\n}\n", False),
        ("local after the first read", "child() {\n  echo \"$x\"\n  local x=30\n}\n", True),
        ("a one-line function's read", "child() { echo \"$x\"; }\n", True),
        ("a quoted heredoc's dollar is no read", "child() {\n  cat <<'EOF'\n$x\nEOF\n}\n", False),
        # a substitution inside double quotes is a fresh context: its quotes are its own
        ("a read after a quoted apostrophe in a substitution inside double quotes",
         "child() {\n  y=\"$(printf \"%s\" \"'\")\"\n  echo \"$x\"\n}\n", True),
        ("a single-quoted dollar in a substitution inside double quotes is no read", "child() {\n  y=\"$(echo '$x')\"\n}\n", False),
        ("a read in a substitution inside double quotes", "child() {\n  y=\"$(echo \"$x\")\"\n}\n", True),
        # an unquoted heredoc's body expands, its apostrophes text
        ("a read after an unquoted heredoc whose body holds an apostrophe",
         "child() {\n  cat <<EOF\nit's\nEOF\n  echo \"$x\"\n}\n", True),
        ("a read in an unquoted heredoc's body", "child() {\n  cat <<-EOF\n\t$x\n\tEOF\n}\n", True),
    ]
    # what the reader cannot follow is refused, named
    refused = [
        ("a substitution inside double quotes open at the body's end", "child() {\n  y=\"$(printf x\n}\n"),
        ("a heredoc whose body has no end line", "child() {\n  cat <<EOF\n$y\n}\n"),
    ]
    wrong = []
    red = green = 0
    for what, child, faulty in plants:
        fails, _, pairs = check("<plant>", child + parent)
        if faulty:
            red += 1
            if not any("child, started by parent, reads `x`" in f for f in fails):
                wrong.append("%s: not found (%s)" % (what, fails))
        else:
            green += 1
            if fails:
                wrong.append("%s: found %s" % (what, fails))
    for what, child in refused:
        red += 1
        fails, _, _ = check("<plant>", child + parent)
        if not any(f.startswith("<plant>: child: its body is not read (") for f in fails):
            wrong.append("%s: not refused (%s)" % (what, fails))
    for w in wrong:
        print("FAIL started-locals self-test: " + w)
    print("started-locals self-test: %d failed, %d of the red refused as unread; plants: red %d, green %d" % (len(wrong), len(refused), red, green))
    return 1 if wrong else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    sys.exit(run(sys.argv[1:] or ["tests/gate.sh"]))
