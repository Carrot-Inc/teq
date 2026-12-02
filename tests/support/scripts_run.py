#!/usr/bin/env python3
"""scripts_run.py [--update | --self-test]: every tests/*.sh is run by something, or says why it is a tool
(tests/gate-coverage.sh).

A script is RUN when the landing gate or the GitHub gate runs it: tests/all.sh and tests/gate.sh themselves, a
script the command of tests/all.sh's `suite` lines or of tests/gate.sh's `  "<name> <command>"` entries runs, or a
`run:` step of a workflow GitHub Actions loads (.github/workflows/*.yml and *.yaml, no deeper); or one
tests/support/script-runners.txt lists as `run-by <script> <runner>`, whose runner is itself run and runs it. A
script is run by text only at a COMMAND'S PLACE, read as bash reads it (shlex: quotes, comments, heredocs, `$( )`,
`( )`, `;`, `&&`, `|`): the command word after a shell's prefixes (assignments, exec, env, timeout, setsid, nice),
or the script bash, sh, source or `.` take, or a `bash -c` string's own command. A comment, a data argument, a
redirection's target, a heredoc's body and a workflow's metadata never run one. A runner that runs a script where
this cannot follow (shipped to a machine, or run as another command's argument) declares it in its own text,
`# scripts-run: runs <script> <how>`, and names the script's path as a word of its code.

A TOOL says so in its first thirty lines: `# A tool, run by hand: <why, and who runs it>`.

Every other script is listed in tests/support/script-runners.txt as `unrun <script>`: a test nothing runs yet,
each a booked row. The list is generated (`--update` writes it from the tree, each field quoted as the shell
quotes it, and reads it so) and held both ways: a script neither run, a tool nor listed fails; so does a listed
one that is run by a line or is a tool (it gained a line or a header and stays listed), a `run-by` whose runner
is not run (a chain whose head nothing runs, a cycle) or does not run it, and a line of no form. Exit 1 on any.
--self-test plants each, red beside its control, and counts them."""
import os
import re
import shlex
import subprocess
import sys

LIST = "tests/support/script-runners.txt"
TOOL = re.compile(r"^# A tool, run by hand: \S")
HEADER = """# The tests/*.sh no gate line runs (tests/support/scripts_run.py, from tests/gate-coverage.sh): each `run-by
# <runner>`, run by a script that is itself run, or `unrun`, a test nothing runs yet, each a booked row. Generated
# by `python3 tests/support/scripts_run.py --update`; review a run-by line by its runner's code before it lands.
"""


SKIP = {".git", "out", "target", "node_modules", ".scala-build", ".bsp"}


def tracked(*paths):
    """The files under the paths, by the file system (a gate's mirror may carry no .git), less the directories of
    outputs and dependencies."""
    found = []
    for top in paths:
        for d, dirs, files in os.walk(top):
            dirs[:] = sorted(x for x in dirs if x not in SKIP)
            found += [os.path.join(d, f) for f in sorted(files)]
    return found


def code(path):
    """The file's lines that are no comment."""
    with open(path, errors="replace") as f:
        return "\n".join(l for l in f.read().splitlines() if not l.lstrip().startswith("#"))


ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\[[^]]*\])?\+?=")
KEYWORDS = {"if", "then", "else", "elif", "fi", "do", "done", "while", "until", "for", "case", "esac", "{", "}", "!",
            "function", "select", "[[", "]]", "time"}
PREFIXES = {"exec", "nohup", "command", "builtin", "noglob"}


def shell_tokens(line):
    """A line's words and its operators, one character an operator (a redirection's `>&`, `<&` and `&>` kept whole):
    quotes and comments as the shell reads them (shlex)."""
    lex = shlex.shlex(line, posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    lex.commenters = "#"
    out = []
    for tok in lex:
        if tok and set(tok) <= set(";&|()<>"):
            for part in re.findall(r">&|<&|&>|.", tok):
                out.append(("op", part))
        else:
            out.append(("word", tok))
    return out


def parse_commands(tokens, i=0, nested=False):
    """Commands from tokens, (their word lists, the index after them): cut at ; & |, a subshell `( ... )` its own
    commands, a substitution `$( ... )` inner commands whose word continues the outer command's, and an arithmetic
    `$(( ... ))` no command. A redirection's operator and target are no word of a command."""
    commands, cur = [], []
    while i < len(tokens):
        kind, tok = tokens[i]
        if kind == "word":
            cur.append(tok)
            i += 1
            continue
        if tok == ")":
            if cur:
                commands.append(cur)
            return commands, i + 1
        if tok == "(":
            if cur and cur[-1].endswith("$"):
                if i + 1 < len(tokens) and tokens[i + 1] == ("op", "("):
                    depth, i = 1, i + 2
                    while i < len(tokens) and depth:
                        depth += {("op", "("): 1, ("op", ")"): -1}.get(tokens[i], 0)
                        i += 1
                    i += 1 if i < len(tokens) and tokens[i] == ("op", ")") else 0
                    cur[-1] = cur[-1][:-1] + "@ARITH@"
                    continue
                inner, i = parse_commands(tokens, i + 1, True)
                commands += inner
                cur[-1] = cur[-1][:-1] + "@SUB@"
                continue
            if cur and len(cur) == 1 and i + 1 < len(tokens) and tokens[i + 1] == ("op", ")"):
                cur, i = [], i + 2  # a function's definition, `name()`
                continue
            if cur:
                commands.append(cur)
                cur = []
            inner, i = parse_commands(tokens, i + 1, True)
            commands += inner
            continue
        if tok in (">", "<", ">&", "<&", "&>"):
            if cur and re.fullmatch(r"\d+", cur[-1]):
                cur.pop()
            i += 2 if i + 1 < len(tokens) and tokens[i + 1][0] == "word" else 1
            continue
        if cur:
            commands.append(cur)
        cur = []
        i += 1
    if cur:
        commands.append(cur)
    return commands, i


def shell_commands(text):
    """The commands of shell text (shell_parse)."""
    return shell_parse(text)[0]


def shell_words(text):
    """Every word of shell text, a redirection's target among them, a heredoc's body and comments not (shell_parse)."""
    return shell_parse(text)[1]


def shell_parse(text):
    """Shell text as its commands, each the list of its words, by bash's own rules where they decide what runs: quotes
    and comments honoured, a backslash at a line's end continuing it and a quote left open joining the next line, a
    heredoc's body skipped (data; its tag read from the words, never from inside a quote), commands cut at ; & | and
    line ends (parse_commands). `$(dirname "$0")` reads as @HERE@ (the runner's directory)."""
    text = re.sub(r'\$\(\s*dirname\s+"?\$(?:0|\{BASH_SOURCE(?:\[0\])?\})"?\s*\)', "@HERE@", text)
    raw = text.splitlines()
    commands, words = [], []
    i = 0
    while i < len(raw):
        line = raw[i]
        first = i
        i += 1
        tokens = None
        while tokens is None:
            if line.endswith("\\") and i < len(raw):
                line = line[:-1] + " " + raw[i]
                i += 1
                continue
            try:
                tokens = shell_tokens(line)
            except ValueError:
                if i >= len(raw):
                    break
                line = line + "\n" + raw[i]
                i += 1
        if tokens is None:
            # a quote that never closes: its own line skipped, the next read again
            i = first + 1
            continue
        for k in range(len(tokens) - 2):
            if tokens[k] == tokens[k + 1] == ("op", "<") and tokens[k + 2][0] == "word" and (k == 0 or tokens[k - 1] != ("op", "<")):
                tag = tokens[k + 2][1].lstrip("-")
                while i < len(raw) and raw[i].strip() != tag:
                    i += 1
                i += 1
        commands += parse_commands(tokens)[0]
        words += [w for kind, w in tokens if kind == "word"]
    return commands, words


def as_script(word, here):
    """A command's word as a path of the repository: `./` and a root variable dropped, @HERE@ and $dir/$here the
    directory `here`; nothing for a word that is no path."""
    w = word
    if w.startswith("@HERE@/"):
        w = os.path.join(here, w[len("@HERE@/"):])
    w = re.sub(r"^\$\{?(?:dir|here)\}?/", here + "/", w)
    w = re.sub(r"^\$\{?(?:root|repo|ROOT|REPO|PWD)\}?/", "", w)
    if "$" in w or "`" in w or not w.endswith(".sh"):
        return None
    w = os.path.normpath(w)
    return None if w.startswith("..") or os.path.isabs(w) else w


def command_runs(words, here):
    """The scripts one command runs: its command word after a shell's prefixes (assignments, keywords, exec, env, timeout,
    setsid, nice and the like), or the script bash, sh, source or `.` take; a `bash -c` string's own commands."""
    out = set()
    i, n = 0, len(words)
    while i < n:
        w = words[i]
        if w in KEYWORDS or w in PREFIXES or ASSIGN.match(w):
            i += 1
        elif w == "env":
            i += 1
            while i < n and (ASSIGN.match(words[i]) or words[i].startswith("-")):
                i += 1
        elif w == "timeout":
            i += 1
            while i < n and words[i].startswith("-"):
                i += 2 if words[i] in ("-k", "-s", "--kill-after", "--signal") else 1
            i += 1
        elif w == "setsid" or w == "stdbuf":
            i += 1
            while i < n and words[i].startswith("-"):
                i += 1
        elif w == "nice":
            i += 1
            while i < n and words[i].startswith("-"):
                i += 2 if words[i] == "-n" else 1
        elif w in ("bash", "sh"):
            i += 1
            while i < n and words[i].startswith("-"):
                if words[i] == "-c" and i + 1 < n:
                    for c in shell_commands(words[i + 1]):
                        out |= command_runs(c, here)
                    return out
                i += 1
            if i < n:
                s = as_script(words[i], here)
                if s:
                    out.add(s)
            return out
        elif w in ("source", "."):
            if i + 1 < n:
                s = as_script(words[i + 1], here)
                if s:
                    out.add(s)
            return out
        else:
            s = as_script(w, here)
            if s:
                out.add(s)
            return out
    return out


def runs_in(text, here):
    """The scripts shell text runs at its commands' places."""
    out = set()
    for c in shell_commands(text):
        out |= command_runs(c, here)
    return out


_runs_of = {}


def runs_of(path):
    """The scripts a file of shell runs, read once."""
    if path not in _runs_of:
        try:
            text = open(path, errors="replace").read()
        except OSError:
            text = ""
        _runs_of[path] = runs_in(text, os.path.dirname(path))
    return _runs_of[path]


SHIPS = re.compile(r"^#\s*scripts-run:\s*runs\s+(.*)$")


def ships(runner, script):
    """Whether a runner declares, in its own text, that it runs the script where this check cannot follow (shipped to a
    machine, or run as another command's argument): `# scripts-run: runs <script> <how>`, and names the script's path
    as a whole word of its code."""
    try:
        text = open(runner, errors="replace").read()
    except OSError:
        return False
    declared = False
    for line in text.splitlines():
        m = SHIPS.match(line.strip())
        if m:
            # the declaration's first word alone, the script (quoted where its name needs it); its prose is free text
            lex = shlex.shlex(m.group(1), posix=True)
            lex.whitespace_split = True
            try:
                first = lex.get_token()
            except ValueError:
                first = None
            declared = declared or first == script
    if not declared:
        return False
    here = os.path.dirname(runner)
    return any(as_script(w, here) == script for w in shell_words(text))


def edge(script, runner):
    """Whether the runner runs the script: at a command's place in its code, or by its declaration of shipping it."""
    return script in runs_of(runner) or ships(runner, script)


def gate_entries(path):
    """The commands of a gate's entries: tests/all.sh's `suite <name> <command>` lines and tests/gate.sh's
    `  "<name> <command>"` array lines, read as the shell reads them (a trailing comment no part of them)."""
    out = []
    for line in open(path, errors="replace"):
        try:
            words = shlex.split(line, comments=True)
        except ValueError:
            continue
        if path.endswith("all.sh") and len(words) > 2 and words[0] == "suite":
            out.append(" ".join(shlex.quote(w) for w in words[2:]))
        elif path.endswith("gate.sh") and line.startswith('  "') and len(words) == 1 and re.match(r"^[A-Za-z0-9._-]+ \S", words[0]):
            out.append(words[0].split(" ", 1)[1])
    return out


def workflow_runs(path):
    """The shell of a workflow's `run:` steps, inline or a block: no name, title or other metadata of it."""
    out, lines = [], open(path, errors="replace").read().splitlines()
    i = 0
    while i < len(lines):
        m = re.match(r"^(\s*)(?:-\s+)?run:\s*(.*)$", lines[i])
        i += 1
        if not m:
            continue
        indent, value = len(m.group(1)), m.group(2).strip()
        if value[:1] in ("|", ">"):
            block = []
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > indent):
                block.append(lines[i])
                i += 1
            out.append("\n".join(block))
        else:
            if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            out.append(value)
    return out


def workflows():
    """The workflows GitHub Actions loads: .github/workflows/*.yml and *.yaml, no deeper."""
    d = ".github/workflows"
    return sorted(os.path.join(d, f) for f in (os.listdir(d) if os.path.isdir(d) else [])
                  if f.endswith((".yml", ".yaml")) and os.path.isfile(os.path.join(d, f)))


def roots(scripts):
    """The scripts the gates run by name: all.sh and gate.sh, and those their entries' commands and the workflows'
    `run:` steps run at a command's place (a bench script among them, which then runs others)."""
    found = {"tests/all.sh", "tests/gate.sh"}
    for gate in ("tests/all.sh", "tests/gate.sh"):
        for command in gate_entries(gate):
            found |= runs_in(command, ".")
    for w in workflows():
        for step in workflow_runs(w):
            found |= runs_in(step, ".")
    return found & set(scripts)


def tool(script):
    with open(script, errors="replace") as f:
        return any(TOOL.match(l) for l in f.read().splitlines()[:30])


def classify():
    """The tests/*.sh; the shell scripts the gates run, those tests/*.sh among them and the bench scripts the runs
    reach by their commands; the tools."""
    scripts = sorted(s for s in tracked("tests") if re.fullmatch(r"tests/[^/]+\.sh", s))
    shells = sorted(s for s in tracked("tests", "bench") if s.endswith(".sh"))
    reached = roots(shells)
    frontier = sorted(reached)
    while frontier:
        ran = runs_of(frontier.pop())
        for b in shells:
            if b.startswith("bench/") and b not in reached and b in ran:
                reached.add(b)
                frontier.append(b)
    run = set(s for s in scripts if s in reached)
    tools = set(s for s in scripts if s not in run and tool(s))
    return scripts, run, tools, reached


def list_lines():
    """The list's lines as fields, read as the shell would (quotes and comments), each with its raw text."""
    out = []
    if os.path.exists(LIST):
        for raw in open(LIST):
            try:
                fields = shlex.split(raw, comments=True)
            except ValueError:
                fields = [raw.strip()]
            if fields:
                out.append((fields, raw.strip()))
    return out


def kept_runners():
    """The run-by lines of the list as it stands whose edge still holds (a runner that ships the script by its own
    declaration among them, as tests/gate.sh ships tests/gate-shard.sh to the machines): --update keeps them."""
    return {f[1]: f[2] for f, _ in list_lines() if len(f) == 3 and f[0] == "run-by" and os.path.isfile(f[2]) and edge(f[1], f[2])}


def generate():
    scripts, run, tools, reached = classify()
    rest = [s for s in scripts if s not in run and s not in tools]
    kept = kept_runners()
    runners = dict((s, kept.get(s)) for s in rest)
    reached = set(reached) | set(s for s in rest if runners[s]) | set(b for b in kept if b.startswith("bench/"))
    changed = True
    while changed:
        changed = False
        for s in rest:
            if runners[s] is not None:
                continue
            for r in sorted(reached):
                if r != s and s in runs_of(r):
                    runners[s] = r
                    reached.add(s)
                    changed = True
                    break
    q = shlex.quote
    bench = ["run-by %s %s" % (q(b), q(r)) for b, r in sorted(kept.items()) if b.startswith("bench/")]
    lines = bench + ["run-by %s %s" % (q(s), q(runners[s])) if runners[s] else "unrun %s" % q(s) for s in rest]
    return HEADER + "\n".join(lines) + "\n"


def check():
    scripts, run, tools, reached_all = classify()
    fails = []
    listed = {}
    if not os.path.exists(LIST):
        fails.append("%s: no list (python3 tests/support/scripts_run.py --update writes it)" % LIST)
    else:
        for line, raw in list_lines():
            if (line[0] == "run-by" and len(line) == 3) or (line[0] == "unrun" and len(line) == 2):
                if line[1] in listed:
                    fails.append("%s: %s listed twice" % (LIST, line[1]))
                listed[line[1]] = line
            else:
                fails.append("%s: %s: neither `run-by <script> <runner>` nor `unrun <script>`" % (LIST, raw))
    reached = set(reached_all)
    pending = dict((s, l) for s, l in listed.items() if l[0] == "run-by")
    progress = True
    while progress:
        progress = False
        for s, l in list(pending.items()):
            if l[2] in reached:
                reached.add(s)
                del pending[s]
                progress = True
    for s, l in sorted(listed.items()):
        if s.startswith("bench/") and s.endswith(".sh") and l[0] == "run-by":
            # a bench script that runs a test, run itself by a runner the commands do not show (declared by hand)
            if s in pending:
                fails.append("%s: %s's runner %s is not run itself" % (LIST, s, l[2]))
            elif not os.path.isfile(s) or not os.path.isfile(l[2]) or not edge(s, l[2]):
                fails.append("%s: %s's runner %s does not run it (no command of it runs the script, and it declares no `# scripts-run: runs` of it)" % (LIST, s, l[2]))
            continue
        if s not in scripts:
            fails.append("%s: %s is no tests/*.sh" % (LIST, s))
        elif s in run:
            fails.append("%s: %s is run by a gate's line now: its list line goes (--update)" % (LIST, s))
        elif s in tools:
            fails.append("%s: %s says it is a tool now: its list line goes (--update)" % (LIST, s))
        elif l[0] == "run-by":
            if s in pending:
                fails.append("%s: %s's runner %s is not run itself" % (LIST, s, l[2]))
            elif not os.path.isfile(l[2]) or not edge(s, l[2]):
                fails.append("%s: %s's runner %s does not run it (no command of it runs the script, and it declares no `# scripts-run: runs` of it)" % (LIST, s, l[2]))
    for s in scripts:
        if s not in run and s not in tools and s not in listed:
            fails.append("%s: run by no gate's line, no tool line, not listed (`# A tool, run by hand: ...` in its "
                         "header, a line of a gate, or --update)" % s)
    unrun = sorted(s for s, l in listed.items() if l[0] == "unrun")
    for f in fails:
        print("FAIL " + f)
    print("scripts-run: %d tests/*.sh, %d run by a gate, %d through another, %d tools, %d unrun (%s); %d failed" % (
        len(scripts), len(run), sum(1 for s, l in listed.items() if l[0] == "run-by" and s.startswith("tests/")), len(tools), len(unrun),
        " ".join(os.path.basename(s)[:-3] for s in unrun) or "none", len(fails)))
    return 1 if fails else 0


def self_test():
    """Plants over a made-up tree, each red one held to its own failure line; the last line counts each kind."""
    import shutil
    import tempfile
    kinds = {"red": 0, "green": 0}
    failed = []
    base = {
        "tests/all.sh": "# a comment naming tests/commented.sh runs nothing\nsuite one ./tests/one.sh\n",
        "tests/gate.sh": 'machine=(\n  "two ./tests/two.sh"\n)\n',
        ".github/workflows/w.yml": "jobs:\n  j:\n    steps:\n      - run: tests/three.sh\n",
        "tests/one.sh": "#!/usr/bin/env bash\nbash tests/child.sh\n",
        "tests/two.sh": "#!/usr/bin/env bash\n",
        "tests/three.sh": "#!/usr/bin/env bash\n",
        "tests/child.sh": "#!/usr/bin/env bash\n",
        "tests/handy.sh": "#!/usr/bin/env bash\n# A tool, run by hand: a planted tool.\n",
        "tests/later.sh": "#!/usr/bin/env bash\n",
        "tests/commented.sh": "#!/usr/bin/env bash\n",
        LIST: "run-by tests/child.sh tests/one.sh\nunrun tests/later.sh\nunrun tests/commented.sh\n",
    }

    def run(kind, what, change, says, update=False):
        d = tempfile.mkdtemp(prefix="scripts-run.")
        try:
            files = dict(base)
            if change:
                change(files)
            os.makedirs(os.path.join(d, os.path.dirname(LIST)), exist_ok=True)
            for path, text in files.items():
                os.makedirs(os.path.join(d, os.path.dirname(path)), exist_ok=True)
                with open(os.path.join(d, path), "w") as f:
                    f.write(text)
            args = [sys.executable, os.path.abspath(__file__)] + (["--update"] if update else [])
            r = subprocess.run(args, capture_output=True, text=True, timeout=60, env=dict(os.environ, SCRIPTS_RUN_ROOT=d))
            right = r.returncode == 0 if kind == "green" else r.returncode == 1 and re.search(says, r.stdout, re.M) is not None
            if right and update and says:
                right = re.search(says, open(os.path.join(d, LIST)).read(), re.M) is not None
            if right:
                kinds[kind] += 1
            else:
                failed.append("%s plant: %s: exit %d\n%s" % (kind, what, r.returncode, r.stdout))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def add(path, text):
        return lambda files: files.__setitem__(path, text)

    def edit(path, old, new):
        def change(files):
            assert old in files[path], (path, old)
            files[path] = files[path].replace(old, new)
        return change

    run("green", "the tree as made", None, None)
    run("green", "--update writes the list the check then passes", lambda f: f.pop(LIST), r"^unrun tests/later\.sh$", update=True)
    def shipped(files):
        # tests/two.sh ships tests/later.sh rather than running it, as tests/gate.sh ships its runners: declared by hand
        files["tests/two.sh"] = "#!/usr/bin/env bash\n# scripts-run: runs tests/later.sh shipped elsewhere\nx=$(base64 < tests/later.sh)\n"
        files[LIST] = "run-by tests/child.sh tests/one.sh\nrun-by tests/later.sh tests/two.sh\nunrun tests/commented.sh\n"

    run("green", "--update keeps a runner declared by hand", shipped, r"^run-by tests/later\.sh tests/two\.sh$", update=True)
    run("red", "a script run by nothing, unlisted", add("tests/new.sh", "#!/usr/bin/env bash\n"),
        r"^FAIL tests/new\.sh: run by no gate's line, no tool line, not listed")
    run("red", "a script a comment of tests/all.sh names, unlisted", edit(LIST, "unrun tests/commented.sh\n", ""),
        r"^FAIL tests/commented\.sh: run by no gate's line")
    run("red", "a listed script that gained a gate's line", edit("tests/all.sh", "suite one", "suite later ./tests/later.sh\nsuite one"),
        r"^FAIL .*: tests/later\.sh is run by a gate's line now")
    run("red", "a listed script that gained a tool line", add("tests/later.sh", "#!/usr/bin/env bash\n# A tool, run by hand: now.\n"),
        r"^FAIL .*: tests/later\.sh says it is a tool now")
    run("red", "a runner that no longer names its script",
        edit(LIST, "unrun tests/later.sh", "run-by tests/later.sh tests/two.sh"),
        r"^FAIL .*: tests/later\.sh's runner tests/two\.sh does not run it")
    run("red", "a runner that is not run itself",
        lambda f: (f.__setitem__("tests/commented.sh", "#!/usr/bin/env bash\nbash tests/later.sh\n"),
                   edit(LIST, "unrun tests/later.sh", "run-by tests/later.sh tests/commented.sh")(f)),
        r"^FAIL .*: tests/later\.sh's runner tests/commented\.sh is not run itself")
    run("red", "a list line of no form", edit(LIST, "unrun tests/later.sh", "unrun tests/later.sh extra"),
        r"^FAIL .*: unrun tests/later\.sh extra: neither")
    run("red", "a listed script that does not exist", edit(LIST, "unrun tests/later.sh", "unrun tests/later.sh\nunrun tests/gone.sh"),
        r"^FAIL .*: tests/gone\.sh is no tests/\*\.sh")
    # The outside pass's three cases (2 Dec), each red beside its control, and the shapes it did not reach.
    run("red", "a script a trailing comment of a suite line names", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        edit("tests/all.sh", "suite one ./tests/one.sh\n", "suite one ./tests/one.sh # tests/new.sh\n")(f)),
        r"^FAIL tests/new\.sh: run by no gate's line")
    run("green", "the control: a script a suite line's command runs", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        edit("tests/all.sh", "suite one ./tests/one.sh\n", "suite one ./tests/one.sh\nsuite new ./tests/new.sh\n")(f)), None)
    run("red", "a script a trailing comment of a gate's entry names", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        add("tests/gate.sh", 'machine=(\n  "two ./tests/two.sh" # tests/new.sh\n)\n')(f)),
        r"^FAIL tests/new\.sh: run by no gate's line")
    run("red", "a script a workflow's title names", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        add(".github/workflows/w.yml", "name: tests/new.sh\njobs:\n  j:\n    steps:\n      - run: tests/three.sh\n")(f)),
        r"^FAIL tests/new\.sh: run by no gate's line")
    run("green", "the control: a script a workflow's run step runs", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        add(".github/workflows/w.yml", "name: t\njobs:\n  j:\n    steps:\n      - run: |\n          tests/three.sh\n          bash tests/new.sh\n")(f)), None)
    run("red", "a script a workflow Actions does not load runs", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        add(".github/workflows/old/w.yml", "jobs:\n  j:\n    steps:\n      - run: tests/new.sh\n")(f)),
        r"^FAIL tests/new\.sh: run by no gate's line")
    run("red", "a script a data argument names", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        edit("tests/all.sh", "suite one ./tests/one.sh\n", "suite one ./tests/one.sh tests/new.sh\n")(f)),
        r"^FAIL tests/new\.sh: run by no gate's line")
    run("red", "a run-by whose runner names the script but does not run it", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        add("tests/one.sh", "#!/usr/bin/env bash\nbash tests/child.sh\ndescription=new.sh\n")(f),
        edit(LIST, "unrun tests/later.sh\n", "unrun tests/later.sh\nrun-by tests/new.sh tests/one.sh\n")(f)),
        r"^FAIL .*: tests/new\.sh's runner tests/one\.sh does not run it")
    run("green", "the control: a run-by whose runner runs the script", lambda f: (add("tests/new.sh", "#!/usr/bin/env bash\n")(f),
        add("tests/one.sh", "#!/usr/bin/env bash\nbash tests/child.sh\nTEQ=x timeout 60 bash tests/new.sh || exit 1\n")(f),
        edit(LIST, "unrun tests/later.sh\n", "unrun tests/later.sh\nrun-by tests/new.sh tests/one.sh\n")(f)), None)
    spaced = lambda f: (add("tests/two words.sh", "#!/usr/bin/env bash\n")(f),
                        edit("tests/all.sh", "suite one ./tests/one.sh\n", 'suite one ./tests/one.sh\nsuite spaced bash "tests/two words.sh"\n')(f),
                        add("tests/gate.sh", 'machine=(\n  "two ./tests/two.sh"\n  "spaced bash \'tests/two words.sh\'"\n)\n')(f))
    run("green", "a script whose quoted name holds a space, run by both gates", spaced, None)
    run("red", "the same script run by nothing", lambda f: add("tests/two words.sh", "#!/usr/bin/env bash\n")(f),
        r"^FAIL tests/two words\.sh: run by no gate's line")
    run("green", "--update writes a quoted name its reader takes", lambda f: (add("tests/two words.sh", "#!/usr/bin/env bash\n")(f), f.pop(LIST)),
        r"^unrun 'tests/two words\.sh'$", update=True)
    run("green", "a script whose quoted name holds a #, run by a gate", lambda f: (add("tests/a#b.sh", "#!/usr/bin/env bash\n")(f),
        edit("tests/all.sh", "suite one ./tests/one.sh\n", "suite one ./tests/one.sh\nsuite hash 'tests/a#b.sh'\n")(f)), None)
    chain = lambda f: (add("tests/b.sh", "#!/usr/bin/env bash\nbash tests/later.sh\n")(f), add("tests/c.sh", "#!/usr/bin/env bash\nbash tests/b.sh\n")(f),
                       edit(LIST, "unrun tests/later.sh\n", "run-by tests/later.sh tests/b.sh\nrun-by tests/b.sh tests/c.sh\nunrun tests/c.sh\n")(f))
    run("red", "a runner chain whose head nothing runs (later by b, b by c, c by nothing)", chain,
        r"^FAIL .*: tests/later\.sh's runner tests/b\.sh is not run itself")
    run("red", "a runner chain whose head nothing runs: its middle", chain, r"^FAIL .*: tests/b\.sh's runner tests/c\.sh is not run itself")
    run("red", "a runner cycle (later by b, b by later)", lambda f: (add("tests/b.sh", "#!/usr/bin/env bash\nbash tests/later.sh\n")(f),
        add("tests/later.sh", "#!/usr/bin/env bash\nbash tests/b.sh\n")(f),
        edit(LIST, "unrun tests/later.sh\n", "run-by tests/later.sh tests/b.sh\nrun-by tests/b.sh tests/later.sh\n")(f)),
        r"^FAIL .*: tests/(later|b)\.sh's runner tests/(b|later)\.sh is not run itself")
    run("red", "a runner that names its script without declaring that it runs it", lambda f: (add("tests/two.sh", "#!/usr/bin/env bash\nx=$(base64 < tests/later.sh)\n")(f),
        edit(LIST, "unrun tests/later.sh\n", "run-by tests/later.sh tests/two.sh\n")(f)),
        r"^FAIL .*: tests/later\.sh's runner tests/two\.sh does not run it")
    run("red", "a runner that declares running a script its code never names", lambda f: (add("tests/two.sh", "#!/usr/bin/env bash\n# scripts-run: runs tests/later.sh shipped\nx=1\n")(f),
        edit(LIST, "unrun tests/later.sh\n", "run-by tests/later.sh tests/two.sh\n")(f)),
        r"^FAIL .*: tests/later\.sh's runner tests/two\.sh does not run it")
    for f in failed:
        print("FAIL " + f)
    print("scripts-run self-test: %d failed; plants: red %d, green %d" % (len(failed), kinds["red"], kinds["green"]))
    return 1 if failed else 0


if __name__ == "__main__":
    os.chdir(os.environ.get("SCRIPTS_RUN_ROOT") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    if sys.argv[1:] == ["--update"]:
        text = generate()  # before the file is opened: the hand-declared runners are read from it
        with open(LIST, "w") as f:
            f.write(text)
        print("scripts-run: %s written" % LIST)
        sys.exit(check())
    if sys.argv[1:]:
        print("usage: scripts_run.py [--update | --self-test]", file=sys.stderr)
        sys.exit(2)
    sys.exit(check())
