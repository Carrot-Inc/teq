"""The JVMs a harness starts, each through this helper: with no performance data file and with the JVM's own logging on
stderr, so that what a harness records of a JVM's standard output is the program's alone. A JVM writes its warnings to
stdout by default: one whose pid another JVM's /tmp/hsperfdata file holds (two pid namespaces over one /tmp) prints
`[warning][perf,memops] Cannot use file ...` there before anything of the program's.
  FLAGS        the options every JVM takes: `-XX:-UsePerfData -Xlog:disable -Xlog:all=warning:stderr`.
  java(...)    the command `java <FLAGS> ...`;
  javac(...)   the command `javac -J<each of FLAGS> ...`;
  javap(...)   the command `javap -J<each of FLAGS> ...` (its standard output is a record: the descriptors);
  jar(...)     the command `jar -J<each of FLAGS> ...`;
  SCALA_CLI_RUN      `scala-cli run`'s options: SCALA_CLI_COMPILE first (`run` compiles its sources before it runs
                     them, in a compiler JVM of its own), then the program's JVM's: `--java-opt -XX:-UsePerfData` and
                     `--java-opt @tests/support/jvm-log.opts`, an argument file the program's java expands into the
                     two -Xlog options. scala-cli keeps only the first -Xlog of those `--java-opt` gives (seen on JDK
                     24.0.2 and Temurin 21.0.12 with scala-cli 1.17.1: the program's JVM held `-XX:-UsePerfData
                     -Xlog:disable` alone), and through the file it holds all three. `--java-opt` is run's option:
                     `scala-cli compile` refuses it. `--run-probe` is the cell: both JVMs of a `run` report their
                     input arguments, which must each hold all of FLAGS;
  scala_cli(verb, ...)  the command `scala-cli --power <verb> <its options> ...`: SCALA_CLI_RUN for `run`,
                     SCALA_CLI_COMPILE for `compile` and `package`, none for another verb (a Python caller's one form).
                     A caller's own `--server` (any spelling, before a `--`) is refused: the helper's `--server=false`
                     is what lets its compile options reach the compiler's JVM. `-S`, `--offline`, `--jvm` and the
                     like are the caller's: the helper gives none of them (a `--jvm` older than 9 refuses FLAGS and
                     does not start);
  SCALA_CLI_COMPILE  `scala-cli compile`'s options for the compiler's JVM: `--server=false`, then `--javac-opt
                     -J<option>` once per option, in order. Under scala-cli's default server the compiler runs in
                     Bloop's JVM, which none of them reaches, so the form carries `--server=false` itself (`-O -J...`
                     reaches the compiler too but drops the second -Xlog). `--compile-probe` is the cell: a macro
                     reports its compiler JVM's input arguments, which must hold all of FLAGS.
scala-cli also starts a `java -version` of its own that takes no option of its command line: it cannot be flagged
here, and nothing works around it.
The environment's JVM options (JAVA_TOOL_OPTIONS, _JAVA_OPTIONS, JDK_JAVA_OPTIONS) are no way to pass them: a JVM that
reads one prints it on stderr first. `cleared_env()` is the environment without them.
`bypasses(paths)` names each launch of java, javac, javap, jar or scala-cli in the files that does not go through the
helper, for a suite's self-test: `python3 jvm.py --check <the suite's directories or files>` (or `suite_self_test` in
a suite's own self-test) judges the planted launches first, then fails on any such launch; `--self-test` judges the
planted ones alone. A shell file's launch is a line whose words run a tool (`shell_tools`: a command word at the line's
start or after an operator, past assignments, keywords and wrapper commands, quoted or by a path; a shell's `-c` line,
eval's words, `$( )` and backquoted lines as lines of their own). A Python file's launch is a value that reaches a
process start (`PyScan`: the standard library's starts and the files' own wrappers of them, through names, calls,
returns, loops, vectors and shell lines), or a command vector written anywhere. What the check cannot see, and so
does not judge: a command the source does not hold (read at run time from a file, an environment variable or an
argument); a command built by a call it does not resolve (a method of an object, getattr, a function of a module the
check did not read); a process started otherwise than by subprocess, os, asyncio or pty (multiprocessing, ctypes); a
shell file's command split by a line continuation (each line is read alone)."""
import os, re, sys

FLAGS = ['-XX:-UsePerfData', '-Xlog:disable', '-Xlog:all=warning:stderr']
ENV_OPTIONS = ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS')
LOG_OPTIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jvm-log.opts')
SCALA_CLI_COMPILE = ['--server=false'] + [x for f in FLAGS for x in ('--javac-opt', f'-J{f}')]
SCALA_CLI_RUN = SCALA_CLI_COMPILE + ['--java-opt', FLAGS[0], '--java-opt', '@' + LOG_OPTIONS]


def java(*args):
    return ['java', *FLAGS, *args]


def javac(*args):
    return ['javac', *(f'-J{f}' for f in FLAGS), *args]


def javap(*args):
    return ['javap', *(f'-J{f}' for f in FLAGS), *args]


def jar(*args):
    return ['jar', *(f'-J{f}' for f in FLAGS), *args]


def own_server(args):
    """The first of `args` before a `--` that is scala-cli's `--server` option in any spelling, None if none."""
    for a in args:
        if a == '--':
            return None
        if a == '--server' or a.startswith(('--server=', '--server:')):
            return a
    return None


def scala_cli(verb, *args):
    """`scala-cli --power <verb> ...` with this helper's options for the JVMs it starts: SCALA_CLI_RUN for `run`'s
    compiler and program, SCALA_CLI_COMPILE for `compile`'s and `package`'s compiler (both carry `--server=false`). A
    caller's own `--server` is refused (ValueError)."""
    args = [str(a) for a in args]
    own = own_server(args)
    if own is not None:
        raise ValueError(f'jvm.scala_cli: the caller passes {own}: the helper gives --server=false itself, without which '
                         'its compile options miss the compiler\'s JVM')
    opts = SCALA_CLI_RUN if verb == 'run' else SCALA_CLI_COMPILE if verb in ('compile', 'package') else []
    return ['scala-cli', '--power', verb, *opts, *args]


def cleared_env(env=None):
    """`env` (the process's environment by default) without the JVM options it would read."""
    return {k: v for k, v in (os.environ if env is None else env).items() if k not in ENV_OPTIONS}


TOOLS = ('java', 'javac', 'javap', 'jar', 'scala-cli')


# --- The check: the shell's words -------------------------------------------------------------------------------
# A shell line's tools, by its words (shlex's POSIX words, quotes removed): a command word at the line's start or after
# an operator, past assignments, keywords and wrapper commands with their options; a shell's `-c` line, `eval`'s
# words and each `$( )` and backquoted line judged as lines of their own. A command given the helper's options
# (`"${JVM_JAVA[@]}"`, a jvm_ function, scala-cli with JVM_SCALA_CLI_RUN or _COMPILE and no `--server` of its own) is
# none: its command word is no tool's name, or it is the helper's form.
SHELLS = {'bash', 'sh', 'zsh', 'dash', 'ksh'}
SH_OPERATORS = {';', '&&', '||', '|', '&', '(', ')', '|&', ';;', '{', '}', '!'}
SH_REDIRECTS = {'<', '>', '>>', '<<', '<<<', '>&', '<&', '&>', '>|'}
SH_KEYWORDS = {'if', 'then', 'else', 'elif', 'do', 'while', 'until', 'time', 'exec', 'nohup', 'builtin', 'setsid',
               'sudo', 'nice', 'stdbuf', 'ionice', 'env', 'xargs', 'strace', 'valgrind', 'unbuffer'}
# wrappers that take one word of their own before the command: timeout's duration, flock's file, chrt's priority,
# taskset's mask (where no -c gives it)
SH_POSITIONAL = {'timeout': 1, 'flock': 1, 'chrt': 1, 'taskset': 1}
SH_VALUED = {'-k', '-s', '-n', '-c', '-u', '-a', '-I', '-o', '-e', '-P', '-L', '-g', '-p', '-C', '-E', '-d'}
SH_SUBST = re.compile(r'\$\(([^()]*)\)|`([^`]*)`')
SH_ASSIGN = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*(?:\[[^]]*\])?\+?=')


def tool_base(s):
    return s.rstrip('/').rsplit('/', 1)[-1]


def sh_words(line):
    import shlex
    lex = shlex.shlex(line, posix=True, punctuation_chars=';&|()<>')
    lex.whitespace_split = True
    return list(lex)


def shell_tools(line, depth=0):
    """The tools the shell line `line` runs, a name each time one runs."""
    if depth > 6:
        return []
    out = []
    for a, b in SH_SUBST.findall(line):
        out += shell_tools(a or b, depth + 1)
    try:
        toks = sh_words(line)
    except ValueError:
        toks = line.split()  # unbalanced quotes: the words as they stand
    at, i = True, 0
    while i < len(toks):
        t = toks[i]
        if t in SH_OPERATORS or (t and set(t) <= set(';&|()')):
            at, i = True, i + 1
            continue
        if t in SH_REDIRECTS or (t and set(t) <= set('<>&')):
            i += 2
            continue
        if SH_ASSIGN.match(t) and t.endswith('=') and i + 1 < len(toks) and toks[i + 1] == '(':
            # an array's assignment (`missing+=("javac")`): its words are data
            close = next((j for j in range(i + 2, len(toks)) if toks[j] == ')'), len(toks) - 1)
            i = close + 1
            continue
        if not at or SH_ASSIGN.match(t):
            i += 1
            continue
        name = tool_base(t)
        end = next((j for j in range(i + 1, len(toks)) if toks[j] in SH_OPERATORS), len(toks))
        if name in ('command', 'type', 'which', 'hash'):
            # `command -v java` names it; `command java` runs it
            if name == 'command' and not (i + 1 < len(toks) and toks[i + 1].startswith('-')):
                i += 1
                continue
            at, i = False, i + 1
            continue
        if name in SH_KEYWORDS or name in SH_POSITIONAL:
            i += 1
            while i < len(toks) and toks[i].startswith('-') and toks[i] not in SH_OPERATORS:
                i += 2 if toks[i] in SH_VALUED else 1
            if name == 'env':
                while i < len(toks) and SH_ASSIGN.match(toks[i]):
                    i += 1
            if name in SH_POSITIONAL and not (name == 'taskset' and '-c' in toks[max(0, i - 2):i]):
                i += SH_POSITIONAL[name]
            continue
        if name == 'eval':
            out += shell_tools(' '.join(toks[i + 1:end]), depth + 1)
        elif name == 'scala-cli':
            words = toks[i + 1:end]
            before = words[:words.index('--')] if '--' in words else words
            helper = any('JVM_SCALA_CLI_RUN' in w or 'JVM_SCALA_CLI_COMPILE' in w for w in words)
            if not helper or own_server(before) is not None:
                out.append(name)
        elif name in TOOLS:
            out.append(name)
        elif name in SHELLS:
            for j in range(i + 1, end):
                if not toks[j].startswith('-'):
                    break
                if 'c' in toks[j].lstrip('-') and not toks[j].startswith('--'):
                    if j + 1 < end:
                        out += shell_tools(toks[j + 1], depth + 1)
                    break
        at, i = False, end
    return out


def sh_launches(code):
    """The JVM tools the shell line `code` runs outside the helper (`shell_tools`)."""
    return shell_tools(code)


# --- The check: Python's values ---------------------------------------------------------------------------------
# A launch is a value that reaches a process start. The starts are the standard library's (subprocess's run, Popen,
# call, check_call, check_output, getoutput, getstatusoutput; os's system, popen, exec*, spawn*, posix_spawn*;
# asyncio's create_subprocess_exec and _shell; pty.spawn), called through the module, an alias of it or a name
# imported from it, and every function of the files read (and of tests/support's, this helper's aside) one of whose
# parameters reaches a start's command: a wrapper (`sh(cmd, cwd, t)`), to a fixpoint. A call is resolved as Python
# resolves its name: the module's own function, the function imported by that name, an imported module's function;
# an attribute of this helper's module (`jvm.java(...)`) is the way through the helper; any other call is unknown.
# A command reaches a start as a start's command argument (its positional arguments, `args=`, `executable=`) or a
# wrapper's wrapped one, directly or through a name bound to it (in the function, the module, the module it is
# imported from), a call of a function returning it, a list or tuple holding it first, `+`, `%`, `*`, shlex.split,
# list, tuple, str.join or str.format. It runs a tool when it is a tool's name or a path to one, a constant expression
# making one (`'ja' + 'va'`), a vector whose first word is one (past a wrapper command's words), a shell line whose
# words run one, or a name bound to one (a loop over tools' names too). Besides, a list or tuple written anywhere
# whose first word is a tool, other than a collection of tools' names alone (`("java", "jar")` is data, as
# `["java", "javac"]` is), is a launch, as is a call of the builder with a `--server` of its own.
PY_STARTS = {
    'subprocess': {'run', 'Popen', 'call', 'check_call', 'check_output', 'getoutput', 'getstatusoutput'},
    'os': {'system', 'popen', 'execv', 'execve', 'execvp', 'execvpe', 'execl', 'execle', 'execlp', 'execlpe',
           'spawnv', 'spawnve', 'spawnvp', 'spawnvpe', 'spawnl', 'spawnle', 'spawnlp', 'spawnlpe', 'posix_spawn',
           'posix_spawnp'},
    'asyncio': {'create_subprocess_exec', 'create_subprocess_shell'},
    'pty': {'spawn'},
}
VECTOR_WRAPPERS = {'timeout', 'env', 'nice', 'taskset', 'nohup', 'sudo', 'xargs', 'stdbuf', 'setsid', 'ionice', 'chrt',
                   'time', 'flock', 'exec', 'command', 'strace', 'valgrind'}
THROUGH = {'split', 'list', 'tuple', 'join', 'format', 'strip', 'which', 'fspath', 'str', 'Path', 'realpath',
           'abspath', 'expanduser'}
HELPER = 'jvm'


def py_fold(e):
    """The string a constant expression makes (`'ja' + 'va'`, an f-string of constants alone), None otherwise."""
    import ast
    if isinstance(e, ast.Constant) and isinstance(e.value, str):
        return e.value
    if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
        a, b = py_fold(e.left), py_fold(e.right)
        return a + b if a is not None and b is not None else None
    if isinstance(e, ast.JoinedStr) and all(isinstance(v, ast.Constant) for v in e.values):
        return ''.join(v.value for v in e.values)
    return None


def py_assigns(st):
    """(name, value) of an assignment statement's plain-name targets (a tuple target pairs element by element)."""
    import ast

    def pair(t, v):
        if isinstance(t, ast.Name):
            return [(t.id, v)]
        if isinstance(t, (ast.Tuple, ast.List)) and isinstance(v, (ast.Tuple, ast.List)) and len(t.elts) == len(v.elts):
            return [x for a, b in zip(t.elts, v.elts) for x in pair(a, b)]
        if isinstance(t, (ast.Tuple, ast.List)):
            return [(e.id, v) for e in t.elts if isinstance(e, ast.Name)]
        return []
    if isinstance(st, ast.Assign):
        return [x for t in st.targets for x in pair(t, st.value)]
    if isinstance(st, (ast.AnnAssign, ast.AugAssign)) and st.value is not None:
        return pair(st.target, st.value)
    return []


class PyModule:
    """One Python file's facts for the check: its imports, its functions, its module-level bindings."""

    def __init__(self, path, text):
        import ast
        self.path, self.tree = path, ast.parse(text)
        self.stem = os.path.splitext(os.path.basename(path))[0]
        self.mod_alias, self.from_names, self.funcs, self.binds = {}, {}, {}, {}
        for n in ast.walk(self.tree):
            if isinstance(n, ast.Import):
                for a in n.names:
                    self.mod_alias[a.asname or a.name.split('.')[0]] = a.name.rsplit('.', 1)[-1] if a.asname else a.name.split('.')[0]
            elif isinstance(n, ast.ImportFrom) and n.module:
                for a in n.names:
                    if a.name == HELPER or a.name in PY_STARTS:  # `from program_observation import jvm`: a module
                        self.mod_alias[a.asname or a.name] = a.name
                    else:
                        self.from_names[a.asname or a.name] = (n.module.rsplit('.', 1)[-1], a.name)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcs.setdefault(n.name, []).append(n)
        for st in self.tree.body:
            for t, v in py_assigns(st):
                self.binds.setdefault(t, []).append(v)


class PyScan:
    """The launches of a set of Python modules, the wrappers found over all of them."""

    def __init__(self, modules):
        import ast
        self.by_stem, self.owner, self.wrapped = {}, {}, {}
        for m in modules:
            self.by_stem.setdefault(m.stem, []).append(m)
            for fs in m.funcs.values():
                for f in fs:
                    self.owner[id(f)] = m
        changed = True
        while changed:
            changed = False
            for m in modules:
                for fs in m.funcs.values():
                    for f in fs:
                        params = [a.arg for a in f.args.args]
                        for call in [c for c in ast.walk(f) if isinstance(c, ast.Call)]:
                            for e in self.command_args(m, call):
                                names = self.names_in(e, f)
                                for k, p in enumerate(params):
                                    if p in names and k not in self.wrapped.get(id(f), set()):
                                        self.wrapped.setdefault(id(f), set()).add(k)
                                        changed = True

    def is_start(self, m, call):
        import ast
        f = call.func
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and m.mod_alias.get(f.value.id) in PY_STARTS:
            return f.attr in PY_STARTS[m.mod_alias[f.value.id]]
        if isinstance(f, ast.Name) and f.id in m.from_names:
            mod, name = m.from_names[f.id]
            return name in PY_STARTS.get(mod, ())
        return False

    def resolve(self, m, call):
        """The functions `call` calls, as Python resolves its name; none for the helper's and for unknown ones."""
        import ast
        f = call.func
        if isinstance(f, ast.Name):
            if f.id in m.funcs:
                return m.funcs[f.id]
            if f.id in m.from_names:
                mod, name = m.from_names[f.id]
                return [g for mm in self.by_stem.get(mod, []) for g in mm.funcs.get(name, [])]
            return []
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in m.mod_alias:
            mod = m.mod_alias[f.value.id]
            return [] if mod == HELPER else [g for mm in self.by_stem.get(mod, []) for g in mm.funcs.get(f.attr, [])]
        return []

    def command_args(self, m, call):
        """What of `call` a process runs: a start's positional arguments, `args=` and `executable=`; a wrapper's
        wrapped positions and the keywords of those parameters."""
        if self.is_start(m, call):
            return list(call.args) + [k.value for k in call.keywords if k.arg in ('args', 'executable')]
        out = []
        for g in self.resolve(m, call):
            pos = self.wrapped.get(id(g), set())
            params = [a.arg for a in g.args.args]
            out += [a for k, a in enumerate(call.args) if k in pos]
            out += [k.value for k in call.keywords if k.arg in params and params.index(k.arg) in pos]
        return out

    def names_in(self, e, f, depth=0):
        """The names `e` reads, and through the function's own bindings of them, theirs."""
        import ast
        names = {n.id for n in ast.walk(e) if isinstance(n, ast.Name)}
        if depth < 3:
            local = {}
            for st in ast.walk(f):
                for t, v in py_assigns(st):
                    local.setdefault(t, []).append(v)
            for n in list(names):
                for v in local.get(n, []):
                    names |= self.names_in(v, f, depth + 1)
        return names

    def bindings(self, name, scope, m):
        """What `name` is bound to: the enclosing function's assignments (and the iterables of its loops, apart), the
        module's, the module's it is imported from."""
        import ast
        vals, loops = [], []
        if scope is not None:
            for st in ast.walk(scope):
                vals += [v for t, v in py_assigns(st) if t == name]
                if isinstance(st, (ast.For, ast.comprehension)) and isinstance(st.target, ast.Name) and st.target.id == name:
                    loops.append(st.iter)
        vals += m.binds.get(name, [])
        if name in m.from_names:
            mod, orig = m.from_names[name]
            vals += [v for mm in self.by_stem.get(mod, []) for v in mm.binds.get(orig, [])]
        return vals, loops

    def helper_call(self, e, m):
        import ast
        return isinstance(e.func, ast.Attribute) and isinstance(e.func.value, ast.Name) and m.mod_alias.get(e.func.value.id) == HELPER

    def callee_name(self, e):
        import ast
        return e.func.id if isinstance(e.func, ast.Name) else e.func.attr if isinstance(e.func, ast.Attribute) else None

    def returns(self, g, seen, judge):
        import ast
        if id(g) in seen:
            return False
        seen = seen | {id(g)}
        return any(isinstance(r, ast.Return) and r.value is not None and judge(r.value, g, self.owner[id(g)], seen) for r in ast.walk(g))

    def launches(self, e, scope, m, seen):
        """Whether the command `e` runs a tool."""
        import ast
        if id(e) in seen:
            return False
        seen = seen | {id(e)}
        s = py_fold(e)
        if s is not None:
            return tool_base(s) in TOOLS or bool(shell_tools(s))
        if isinstance(e, ast.JoinedStr):
            text = ''.join(v.value if isinstance(v, ast.Constant) else ' X ' for v in e.values)
            return bool(shell_tools(text)) or self.argv0(e, scope, m, seen)
        if isinstance(e, (ast.List, ast.Tuple)):
            return self.vector(e.elts, scope, m, seen)
        if isinstance(e, ast.Starred):
            return self.launches(e.value, scope, m, seen)
        if isinstance(e, ast.BinOp) and isinstance(e.op, (ast.Add, ast.Mod)):
            return self.launches(e.left, scope, m, seen) or self.launches(e.right, scope, m, seen)
        if isinstance(e, ast.IfExp):
            return self.launches(e.body, scope, m, seen) or self.launches(e.orelse, scope, m, seen)
        if isinstance(e, ast.Name):
            vals, loops = self.bindings(e.id, scope, m)
            return any(self.launches(v, scope, m, seen) for v in vals) or any(self.holds_tool(it, scope, m, seen) for it in loops)
        if isinstance(e, ast.Call):
            if self.helper_call(e, m):
                return False
            if self.callee_name(e) in THROUGH:
                parts = list(e.args) + ([e.func.value] if isinstance(e.func, ast.Attribute) else [])
                if any(self.launches(a, scope, m, seen) for a in parts):
                    return True
            return any(self.returns(g, seen, self.launches) for g in self.resolve(m, e))
        return False

    def holds_tool(self, it, scope, m, seen):
        """Whether iterating `it` gives a tool's name (`for t in ("java", "javac")`)."""
        import ast
        if isinstance(it, (ast.List, ast.Tuple, ast.Set)):
            return any(self.argv0(x, scope, m, seen) for x in it.elts)
        if isinstance(it, ast.Name) and id(it) not in seen:
            vals, _ = self.bindings(it.id, scope, m)
            return any(self.holds_tool(v, scope, m, seen | {id(it)}) for v in vals)
        return False

    def argv0(self, e, scope, m, seen):
        """Whether `e`, as a command's first word, is a tool: its name, a path to it, a path or lookup ending in one
        (os.path.join(home, 'bin', 'java'), shutil.which('java'), f'{home}/bin/java'), or a name bound to one."""
        import ast
        s = py_fold(e)
        if s is not None:
            return tool_base(s) in TOOLS
        if isinstance(e, ast.JoinedStr):
            last = e.values[-1] if e.values else None
            return isinstance(last, ast.Constant) and isinstance(last.value, str) and tool_base(last.value) in TOOLS
        if isinstance(e, ast.Call):
            if self.helper_call(e, m):
                return False
            if self.callee_name(e) in THROUGH:
                return bool(e.args) and self.argv0(e.args[-1], scope, m, seen)
            return any(self.returns(g, seen, self.argv0) for g in self.resolve(m, e))
        if isinstance(e, ast.BinOp) and isinstance(e.op, (ast.Add, ast.Div)):
            return self.argv0(e.right, scope, m, seen)
        if isinstance(e, ast.Name) and id(e) not in seen:
            vals, loops = self.bindings(e.id, scope, m)
            seen = seen | {id(e)}
            return any(self.argv0(v, scope, m, seen) for v in vals) or any(self.holds_tool(it, scope, m, seen) for it in loops)
        return False

    def vector(self, elts, scope, m, seen):
        """Whether the command vector `elts` runs a tool: its first word one; a shell's `-c` line that runs one; a
        wrapper command's vector whose words, read as the shell reads them, run one."""
        import ast, shlex
        if not elts:
            return False
        first = elts[0]
        if isinstance(first, ast.Starred):
            return self.launches(first.value, scope, m, seen)
        if self.argv0(first, scope, m, seen):
            return True
        head = py_fold(first)
        if head is None:
            return False
        if tool_base(head) in SHELLS:
            for k, x in enumerate(elts[1:-1], 1):
                o = py_fold(x)
                if o is not None and o.startswith('-') and not o.startswith('--') and 'c' in o:
                    line = py_fold(elts[k + 1])
                    return bool(shell_tools(line)) if line is not None else self.launches(elts[k + 1], scope, m, seen)
            return False
        if tool_base(head) in VECTOR_WRAPPERS:
            words = [shlex.quote(py_fold(x)) if py_fold(x) is not None else 'X' for x in elts if not isinstance(x, ast.Starred)]
            return bool(shell_tools(' '.join(words))) or \
                any(self.argv0(x, scope, m, seen) for x in elts[1:] if py_fold(x) is None and not isinstance(x, ast.Starred)) or \
                any(self.launches(x.value, scope, m, seen) for x in elts[1:] if isinstance(x, ast.Starred))
        return False

    def scan(self, m):
        """[line] of `m`'s launches outside the helper."""
        import ast
        parents = {}
        for n in ast.walk(m.tree):
            for c in ast.iter_child_nodes(n):
                parents[id(c)] = n

        def scope_of(n):
            p = parents.get(id(n))
            while p is not None and not isinstance(p, (ast.FunctionDef, ast.AsyncFunctionDef)):
                p = parents.get(id(p))
            return p
        out, sink_args = set(), set()
        adds = {id(n.left) for n in ast.walk(m.tree) if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add)}
        for call in [c for c in ast.walk(m.tree) if isinstance(c, ast.Call)]:
            for e in self.command_args(m, call):
                sink_args.add(id(e))
                if self.launches(e, scope_of(call), m, frozenset()):
                    out.add(call.lineno)
            # the builder with a `--server` of its own (before a `--`), which it refuses when it runs
            if self.callee_name(call) == 'scala_cli':
                consts = [py_fold(a) for a in call.args if py_fold(a) is not None]
                if own_server(consts[1:]) is not None:
                    out.add(call.lineno)
        for n in ast.walk(m.tree):
            if isinstance(n, (ast.List, ast.Tuple)) and n.elts and id(n) not in sink_args:
                first = py_fold(n.elts[0])
                if first is None:
                    continue
                if tool_base(first) in TOOLS:
                    names_only = all(py_fold(x) is not None and tool_base(py_fold(x)) in TOOLS for x in n.elts)
                    if not names_only or (len(n.elts) == 1 and id(n) in adds):
                        out.add(n.lineno)
                elif tool_base(first) in SHELLS | VECTOR_WRAPPERS and self.vector(n.elts, scope_of(n), m, frozenset()):
                    out.add(n.lineno)
        return sorted(out)


def py_modules(paths):
    """The Python files `paths` read for the check, with tests/support's (this helper's own file aside), whose
    wrappers and bindings the files' calls reach."""
    here = os.path.dirname(os.path.abspath(__file__))
    own = {os.path.abspath(p) for p in paths}
    support = [os.path.join(here, f) for f in sorted(os.listdir(here)) if f.endswith('.py') and f != 'jvm.py']
    mods = {}
    for p in list(paths) + [s for s in support if os.path.abspath(s) not in own]:
        with open(p, encoding='utf-8', errors='surrogateescape') as fh:
            text = fh.read()
        try:
            mods[p] = PyModule(p, text)
        except SyntaxError as e:
            if os.path.abspath(p) in own:
                raise SystemExit(f'jvm: {p}: not Python the checker can read: {e}')
    return mods


def py_launches(text):
    """[line] of the launches outside the helper in the Python source `text`, read alone."""
    m = PyModule('a.py', text)
    return PyScan([m]).scan(m)


def bypasses_in(name, text):
    """[(name, line number, line)] of the launches in `text` (a file named `name`, read alone) that do not go
    through the helper. A Python source that does not parse is refused (a fault, not a pass)."""
    lines = text.split('\n')
    if not is_shell(name, text):
        try:
            found = py_launches(text)
        except SyntaxError as e:
            raise SystemExit(f'jvm: {name}: not Python the checker can read: {e}')
        return [(name, k, lines[k - 1].strip()) for k in found]
    return sh_file_launches(name, lines)


# A here-document's opening (`<<PY`, `<<'PY'`, `<<-EOF`; not a here-string `<<<`), and the command reading it.
SH_HEREDOC = re.compile(r"(?<!<)<<(-?)\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2")
SH_READER = re.compile(r"(?:^|[;&|(]\s*|\s)(?:\S*/)?(python3?|bash|sh|zsh|dash|ksh)(?=\s|$)")


def sh_file_launches(name, lines):
    """[(name, line number, line)] of a shell file's launches: each line by its words; a here-document's body as what
    reads it: Python's (`python3 - <<'PY'`) by the Python check, a shell's line by line, any other command's (`cat >
    f <<EOF`) data. A Python body that does not parse is refused, as a Python file is."""
    out, i = [], 0
    while i < len(lines):
        line = lines[i]
        code = line.split('#', 1)[0]
        if code.strip() and sh_launches(code):
            out.append((name, i + 1, line.strip()))
        doc = SH_HEREDOC.search(code)
        if not doc:
            i += 1
            continue
        strip_tabs, word = doc.group(1) == '-', doc.group(3)
        body, j = [], i + 1
        while j < len(lines) and (lines[j].lstrip('\t') if strip_tabs else lines[j]) != word:
            body.append(lines[j])
            j += 1
        reader = SH_READER.findall(code[:doc.start()])
        reader = reader[-1] if reader else None
        if reader and reader.startswith('python'):
            try:
                found = py_launches('\n'.join(body))
            except SyntaxError as e:
                raise SystemExit(f'jvm: {name}:{i + 1}: a here-document Python reads that the checker cannot read: {e}')
            out += [(name, i + 1 + k, body[k - 1].strip()) for k in found]
        elif reader:
            out += [(name, i + 2 + k, b.strip()) for k, b in enumerate(body) if b.split('#', 1)[0].strip() and sh_launches(b.split('#', 1)[0])]
        i = j + 1
    return out


def is_shell(name, text):
    return name.endswith('.sh') or text.startswith('#!/usr/bin/env bash') or text.startswith('#!/bin/bash')


def bypasses(paths):
    """The launches that do not go through the helper in the files `paths` (this helper itself and jvm.sh excepted):
    the Python files read together (a wrapper or a binding of one reaches the others'), with tests/support's."""
    out = []
    paths = [p for p in paths if os.path.basename(p) not in ('jvm.py', 'jvm.sh')]
    texts = {}
    for p in paths:
        with open(p, encoding='utf-8', errors='surrogateescape') as fh:
            texts[p] = fh.read()
    py = [p for p in paths if not is_shell(p, texts[p])]
    mods = py_modules(py)
    scan = PyScan(list(mods.values()))
    for p in paths:
        if p in py:
            lines = texts[p].split('\n')
            out += [(p, k, lines[k - 1].strip()) for k in scan.scan(mods[p])]
        else:
            out += bypasses_in(p, texts[p])
    return out


def suite_files(*dirs):
    """The .py and .sh files under `dirs`, sorted."""
    out = []
    for d in dirs:
        if os.path.isfile(d):
            out.append(d)
            continue
        for root, _, files in os.walk(d):
            out += [os.path.join(root, f) for f in files if f.endswith(('.py', '.sh'))]
    return sorted(out)


def suite_self_test(*dirs):
    """For a suite's self-test: the planted launches judged (`self_test`), then the suite's files under `dirs` held
    to the helper, an AssertionError naming each launch outside it. The count of what was judged."""
    n = self_test()
    assert dirs and all(os.path.exists(d) for d in dirs), f'jvm: no such input among {dirs}'
    files = suite_files(*dirs)
    assert files, f'jvm: no .py or .sh file under {dirs}: a check that looked at nothing is no pass'
    outside = bypasses(files)
    assert not outside, 'JVM launches outside tests/support/jvm.py: ' + '; '.join(f'{f}:{k}' for f, k, _ in outside)
    return n + 1


def self_test():
    """Planted launches judged as planted, each beside its control. The count of them."""
    assert java('-cp', 'x', 'M')[:4] == ['java', '-XX:-UsePerfData', '-Xlog:disable', '-Xlog:all=warning:stderr']
    assert javac('-d', 'o')[:4] == ['javac', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert javap('-s')[:4] == ['javap', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert jar('cf')[:4] == ['jar', '-J-XX:-UsePerfData', '-J-Xlog:disable', '-J-Xlog:all=warning:stderr']
    assert SCALA_CLI_COMPILE == ['--server=false', '--javac-opt', '-J-XX:-UsePerfData', '--javac-opt', '-J-Xlog:disable', '--javac-opt', '-J-Xlog:all=warning:stderr']
    assert SCALA_CLI_RUN == SCALA_CLI_COMPILE + ['--java-opt', '-XX:-UsePerfData', '--java-opt', '@' + LOG_OPTIONS]
    assert scala_cli('run', 'x')[:3 + len(SCALA_CLI_RUN)] == ['scala-cli', '--power', 'run', *SCALA_CLI_RUN]
    assert scala_cli('compile', 'x')[:3 + len(SCALA_CLI_COMPILE)] == ['scala-cli', '--power', 'compile', *SCALA_CLI_COMPILE]
    assert scala_cli('package', 'x')[3:3 + len(SCALA_CLI_COMPILE)] == SCALA_CLI_COMPILE
    # a caller's own --server is refused in each spelling; a program's argument after `--` is the program's
    for own in (['--server=false'], ['--server=true'], ['--server'], ['--server:false']):
        for verb in ('run', 'compile', 'package', 'test'):
            try:
                scala_cli(verb, 'x.scala', *own)
                raise AssertionError(('not refused', verb, own))
            except ValueError:
                pass
    assert scala_cli('run', 'x.scala', '--', '--server=true')[-1] == '--server=true'
    assert scala_cli('compile', '-S', '3.8.4', '--offline', '--jvm', '21', 'x')[-6:] == ['-S', '3.8.4', '--offline', '--jvm', '21', 'x']
    assert open(LOG_OPTIONS).read().split() == FLAGS[1:], 'jvm-log.opts holds the two -Xlog options of FLAGS'
    assert 'JAVA_TOOL_OPTIONS' not in cleared_env({'JAVA_TOOL_OPTIONS': '-Xlog:gc', 'PATH': '/bin'})
    red = [
        ('a.py', "r = subprocess.run(['java', '-cp', cp, 'Main'])"),
        ('a.py', 'cmd = ["javac", "-d", out] + files'),
        ('a.py', "bounded(['java'] + RUN_JAVA + ['-cp', cp, RUN_CLASS], work, 60)"),
        ('a.sh', 'timeout 300 java -cp "$SC" dotty.tools.dotc.Main'),
        ('a.sh', 'java -cp "$d/sc:$SL" run > "$d/run.out"'),
        ('a.sh', 'if javac -d out J.java; then'),
        ('a.sh', 'out=$(scala-cli run x.scala)'),
        ('a.sh', 'scala-cli compile --server=false x.scala'),
        ('a.py', "subprocess.run(['jar', 'cf', 'x.jar', '-C', 'out', '.'])"),
        ('a.sh', 'timeout -k 10 60 java -version'),
        ('a.py', "subprocess.run(['/usr/lib/jvm/bin/java', '-version'])"),
        ('a.sh', '"$JAVA_HOME"/bin/java -cp x Main'),
        ('a.sh', '/usr/bin/javac -d out J.java'),
        ('a.py', "bounded(['javap', '-s', '-p'] + classes, 120)"),
        ('a.sh', 'find . -name "*.class" -print0 | xargs -0 -r javap -s -p > out.txt'),
        # an exemption covers its own command alone: the launch beside a `command -v` check is one
        ('a.sh', 'command -v java >/dev/null && java -version'),
        ('a.sh', 'which javac > /dev/null; javac -d out J.java'),
        ('a.sh', 'scala-cli run "${JVM_SCALA_CLI_RUN[@]}" x.scala && scala-cli compile y.scala'),
        ('a.py', "cmd = ['java', '-version']"),
        ('a.py', "run(['scala-cli'] + args)"),
        ('a.py', 'sh(["bash", "-c", "scala-cli --power compile Main.scala"], HERE, 60)'),
        # the builder's own `--server` (refused when it runs; the check names it where it is written)
        ('a.py', "r = sh(jvm.scala_cli('compile', '--server=true', 'x.scala'), here, 60)"),
        ('a.py', "sh(scala_cli('run', HERE / 'scalac', '--server=false', '--', out), HERE, 60)"),
        ('a.sh', 'scala-cli compile "${JVM_SCALA_CLI_COMPILE[@]}" --server=true x.scala'),
        ('a.sh', 'scala-cli run "${JVM_SCALA_CLI_RUN[@]}" --server x.scala'),
    ]
    green = [
        ('a.py', "r = subprocess.run(jvm.java('-cp', cp, 'Main'))"),
        ('a.py', "r = sh(jvm.scala_cli('compile', '-S', '3.8.4', '-d', out, *files), here, 600)"),
        ('a.py', "# ['java', '-cp'] in a comment"),
        ('a.py', "JAVA_HOME = os.path.dirname(shutil.which('java'))"),
        ('a.sh', 'timeout 300 "${JVM_JAVA[@]}" -cp "$SC" dotty.tools.dotc.Main'),
        ('a.sh', 'if timeout 300 "${JVM_JAVAC[@]}" -d out J.java; then'),
        ('a.sh', 'jvm_java -version'),
        ('a.sh', 'find . -print0 | xargs -0 -r "${JVM_JAVAP[@]}" -s -p > out.txt'),
        ('a.sh', 'command -v javac > /dev/null || missing+=("javac")'),
        ('a.sh', 'echo "java-reader: missing java"'),
        ('a.sh', '# java -cp in a comment'),
        ('a.sh', 'scala-cli run "${JVM_SCALA_CLI_RUN[@]}" x.scala'),
        ('a.sh', 'scala-cli compile "${JVM_SCALA_CLI_COMPILE[@]}" x.scala'),
        # data is no launch: a list of the tools' names, a name in a string
        ('a.py', 'SUPPORTED = ["java", "javac"]'),
        ('a.py', 'TOOLS = ("java", "jar")'),
        ('a.py', "print('run java -cp to see it')"),
        ('a.sh', 'command -v java >/dev/null && jvm_java -version'),
        # a program's argument after `--` is the program's
        ('a.py', "sh(scala_cli('run', HERE / 'scalac', '-q', '--', '--server=true'), HERE, 60)"),
        ('a.sh', 'scala-cli run "${JVM_SCALA_CLI_RUN[@]}" x.scala -- --server=true'),
    ]
    for name, line in red:
        assert bypasses_in(name, line), ('not found', line)
    for name, line in green:
        assert not bypasses_in(name, line), ('found', line)
    # The review of the table's move (2 Dec 2026): the 69 launch inputs it executed; the 32 the deleted table checker
    # found and the list-only check lost, and the 4 neither found, each planted with the probes' import line (a
    # start is known by its import) beside a green neighbour of its shape.
    imports = 'import subprocess, os, shutil, shlex\n'
    lost = [
        "subprocess.run(['bash', '-ec', 'java -version'], check=True)",
        "subprocess.run(['bash', '-lc', 'java -version'], check=True)",
        "subprocess.run(['bash', '-xc', 'java -version'], check=True)",
        "subprocess.run(['sh', '-ec', 'java -version'], check=True)",
        "subprocess.run(['sh', '-lc', 'java -version'], check=True)",
        "subprocess.run(['sh', '-xc', 'java -version'], check=True)",
        "subprocess.run(['/bin/bash', '-ec', 'java -version'], check=True)",
        "subprocess.run(['/bin/bash', '-lc', 'java -version'], check=True)",
        "subprocess.run(['/bin/bash', '-xc', 'java -version'], check=True)",
        "subprocess.run(['/bin/sh', '-ec', 'java -version'], check=True)",
        "subprocess.run(['/bin/sh', '-lc', 'java -version'], check=True)",
        "subprocess.run(['/bin/sh', '-xc', 'java -version'], check=True)",
        'subprocess.run(["bash", "-c", \'{ java -version; }\'], check=True)',
        "subprocess.run(('java', '-version'))",
        "subprocess.run(list(('java', '-version')))",
        "subprocess.run('java -version'.split())",
        "subprocess.run([f'java', '-version'])",
        "subprocess.run(['java'])",
        "JAVA='java'\nsubprocess.run([JAVA,'-version'])",
        "JAVA=shutil.which('java')\nsubprocess.run([JAVA,'-version'])",
        "cmd=('java','-version')\nsubprocess.run(cmd)",
        "cmd='java -version'\nsubprocess.run(['bash','-c',cmd])",
        'subprocess.run(["bash","-c",f\'java -version\'])',
        'subprocess.run(["bash","-c",\'java \' + \'-version\'])',
        'subprocess.run([\'timeout\', \'10\', \'java\', \'-version\'], input=b"")',
        'subprocess.run([\'env\', \'X=1\', \'java\', \'-version\'], input=b"")',
        'subprocess.run([\'nice\', \'java\', \'-version\'], input=b"")',
        'subprocess.run([\'xargs\', \'java\', \'-version\'], input=b"")',
        'subprocess.run([\'bash\', \'--noprofile\', \'-c\', \'java -version\'], input=b"")',
        'subprocess.run("java -version", shell=True)',
        'os.system("java -version")',
        'subprocess.run(("bash","-c","java -version"))',
        'subprocess.run(["bash", "-c", \'"java" -version\'], check=True)',
        'subprocess.run(["bash", "-c", "\'java\' -version"], check=True)',
        "subprocess.run(['ja' + 'va', '-version'])",
        'subprocess.run(["bash","-c", "sh -c \'java -version\'"])',
    ]
    near = [
        "subprocess.run(['bash', '-ec', 'echo java -version'], check=True)",
        "subprocess.run(['/bin/sh', '-lc', 'echo java -version'], check=True)",
        'subprocess.run(["bash", "-c", \'{ echo java; }\'], check=True)',
        "subprocess.run(('echo', 'java'))",
        "NAMES = ('java', 'javac')",
        "subprocess.run(list(('echo', 'java')))",
        "subprocess.run('echo java'.split())",
        "subprocess.run([f'echo', 'java'])",
        "NEEDED = ['java']",
        "JAVA='java'\nprint(JAVA)",
        "JAVA=shutil.which('java')\nprint(JAVA)",
        "cmd=('echo','java')\nsubprocess.run(cmd)",
        "cmd='echo java'\nsubprocess.run(['bash','-c',cmd])",
        'subprocess.run(["bash","-c",f\'echo java\'])',
        'subprocess.run(["bash","-c",\'echo \' + \'java\'])',
        'subprocess.run([\'timeout\', \'10\', \'echo\', \'java\'], input=b"")',
        'subprocess.run([\'env\', \'X=1\', \'echo\', \'java\'], input=b"")',
        'subprocess.run([\'nice\', \'echo\', \'java\'], input=b"")',
        'subprocess.run([\'bash\', \'--noprofile\', \'-c\', \'echo java\'], input=b"")',
        'subprocess.run("echo java", shell=True)',
        'os.system("echo java")',
        'subprocess.run(("bash","-c","echo java"))',
        'subprocess.run(["bash", "-c", \'echo "java" -version\'], check=True)',
        "print('ja' + 'va')",
        'subprocess.run(["bash","-c", "sh -c \'echo java\'"])',
    ]
    sh_lost = [
        '"java" -version',
        "sh -c 'java -version'",
        'echo $(java -version)',
        'nohup java -cp x M &',
        '{ java -version; }',
        "bash -lc 'javac -d out J.java'",
        'command java -version',
        'sudo -u bob javap -s X',
    ]
    sh_near = [
        'echo "java -version"',
        "sh -c 'echo java'",
        'command -v javap > /dev/null',
        'echo $(which java)',
        'type java',
    ]
    for code in lost:
        assert bypasses_in('a.py', imports + code), ('not found', code)
    for code in near:
        assert not bypasses_in('a.py', imports + code), ('found', code)
    # here-documents: Python's body judged as Python, a shell's as lines, another command's as data
    heredocs_red = [
        "python3 - <<'PY'\nimport subprocess\nsubprocess.run(['java', '-version'])\nPY",
        "python3 - x <<PY || echo no\nimport os\nos.system('javac -d o J.java')\nPY",
        "bash <<'EOF'\nscala-cli run x.scala\nEOF",
    ]
    heredocs_green = [
        "python3 - \"$jar\" <<'PY' || echo no\nimport sys, zipfile\nwith zipfile.ZipFile(sys.argv[1]) as z:\n    print(z.namelist())\nPY",
        "cat > run.sh <<'EOF'\njava -version\nEOF",
        "grep -q x <<< \"java -version\"",
    ]
    for code in heredocs_red:
        assert bypasses_in('a.sh', code), ('not found', code)
    for code in heredocs_green:
        assert not bypasses_in('a.sh', code), ('found', code)
    for line in sh_lost:
        assert bypasses_in('a.sh', line), ('not found', line)
    for line in sh_near:
        assert not bypasses_in('a.sh', line), ('found', line)
    return 9 + len(red) + len(green) + len(lost) + len(near) + len(sh_lost) + len(sh_near) + len(heredocs_red) + len(heredocs_green)


if __name__ == '__main__':
    if sys.argv[1:] == ['--self-test']:
        n = self_test()
        print(f'jvm: self-test: {n} of {n} planted launches and helpers judged as planted')
    elif sys.argv[1:] == ['--compile-probe']:
        # The cell that SCALA_CLI_COMPILE reaches the compiler's JVM: a macro reports that JVM's input arguments.
        import shutil, subprocess, tempfile
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, 'Probe.scala'), 'w') as f:
                f.write('import scala.quoted.*\nobject Probe {\n  inline def args: String = ${ impl }\n'
                        '  def impl(using Quotes): Expr[String] = {\n'
                        '    val s = java.lang.management.ManagementFactory.getRuntimeMXBean.getInputArguments.toString\n'
                        '    quotes.reflect.report.warning("COMPILER_ARGS=" + s)\n    Expr(s)\n  }\n}\n')
            with open(os.path.join(d, 'Main.scala'), 'w') as f:
                f.write('object Main { val args = Probe.args }\n')
            r = subprocess.run(['scala-cli', 'compile', '-S', '3.8.4', *SCALA_CLI_COMPILE, d], capture_output=True, text=True,
                               timeout=600, env=cleared_env())
            seen = re.search(r'COMPILER_ARGS=\[([^\]]*)\]', r.stdout + r.stderr)
            if not seen:
                sys.exit(f'jvm: --compile-probe: no COMPILER_ARGS in scala-cli\'s output (exit {r.returncode}): {(r.stdout + r.stderr)[-400:]}')
            args = [a.strip() for a in seen.group(1).split(',')]
            lacking = [f for f in FLAGS if f not in args]
            print(f'jvm: --compile-probe: the compiler JVM holds {args}')
            sys.exit(f'jvm: --compile-probe: the compiler JVM lacks {lacking}' if lacking else 0)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    elif sys.argv[1:] == ['--run-probe']:
        # The cell that SCALA_CLI_RUN reaches both JVMs of a `run`: the compiler's (a macro reports its input arguments
        # while the sources compile) and the program's (it prints its own).
        import shutil, subprocess, tempfile
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, 'Probe.scala'), 'w') as f:
                f.write('import scala.quoted.*\nobject Probe {\n  inline def args: String = ${ impl }\n'
                        '  def impl(using Quotes): Expr[String] = {\n'
                        '    val s = java.lang.management.ManagementFactory.getRuntimeMXBean.getInputArguments.toString\n'
                        '    quotes.reflect.report.warning("COMPILER_ARGS=" + s)\n    Expr(s)\n  }\n}\n')
            with open(os.path.join(d, 'Main.scala'), 'w') as f:
                f.write('object Main {\n  val compiled = Probe.args\n  def main(a: Array[String]): Unit =\n'
                        '    println("RUN_ARGS=" + java.lang.management.ManagementFactory.getRuntimeMXBean.getInputArguments)\n}\n')
            r = subprocess.run(scala_cli('run', '-S', '3.8.4', d), capture_output=True, text=True, timeout=600,
                               env=cleared_env())
            text = r.stdout + r.stderr
            lacking = []
            for key in ('COMPILER_ARGS', 'RUN_ARGS'):
                seen = re.search(key + r'=\[([^\]]*)\]', text)
                if not seen:
                    sys.exit(f'jvm: --run-probe: no {key} in scala-cli\'s output (exit {r.returncode}): {text[-400:]}')
                args = [a.strip() for a in seen.group(1).split(',')]
                print(f'jvm: --run-probe: the {"compiler" if key == "COMPILER_ARGS" else "program"} JVM holds {args}')
                lacking += [f'{key}: {f}' for f in FLAGS if f not in args]
            sys.exit(f'jvm: --run-probe: lacking {lacking}' if lacking else 0)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    elif sys.argv[1:2] == ['--check']:
        # the planted launches first: a scanner that finds none passes nothing
        self_test()
        if len(sys.argv) < 3:
            sys.exit('jvm: --check needs the suite\'s directories or files')
        missing = [p for p in sys.argv[2:] if not os.path.exists(p)]
        if missing:
            sys.exit('jvm: --check: no such input: ' + ' '.join(missing))
        files = suite_files(*sys.argv[2:])
        if not files:
            sys.exit('jvm: --check read no .py or .sh file under ' + ' '.join(sys.argv[2:]) + ': a check that looked at nothing is no pass')
        found = bypasses(files)
        for name, n, line in found:
            print(f'jvm: {name}:{n}: a launch that does not go through tests/support/jvm.py: {line[:120]}')
        print(f'jvm: {len(found)} launches outside the helper')
        sys.exit(1 if found else 0)
    else:
        sys.exit('usage: jvm.py --self-test | --check <dir or file>... | --compile-probe | --run-probe')
