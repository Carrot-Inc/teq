#!/usr/bin/env python3
"""tests/support/compiler_inputs.py: the compiler's inputs, every file a release binary of teq is built from, defined
once for the tree. The gate (tests/gate.sh's `sources`), its build manifests (tests/support/build-manifest.sh), the
timing lines (bench/pairs.py), the ship (bench/ship.sh, bench/ship-manifest.sh, integrations/sbt/binary/stage.sh),
tests/jvm-assertions.sh and tests/support/identity-across.sh read them here and nowhere else.

INPUTS: the directories and files of the crate and its build (src, std, tools, runtime, build.rs, the Cargo files,
.cargo, rust-toolchain.toml), the plugins' version files build.rs reads, and the files outside them the sources embed
(include!, include_str!, include_bytes!). A file anywhere under one of them is an input.

THE KEY IS OF THE BYTES A BUILD READS. A build reads a checked-out tree: the landing's worktree, mirrored to the
machines file by file; the comparison's clones, checked out; the pre-check's `git archive`. So a file is read as the
checkout writes it (tools/launcher/teq.cmd with CRLF, as .gitattributes asks), and that is what both keys hash: `key`
the files of `git archive <revision>`'s own stream (the checkout's conversions, the same as a worktree's), `key-tree`
the files on disk, raw, with no normalisation of their own. A symbolic link under an input is refused by both, by name:
its referent would be read by the build and not by the key.

  compiler_inputs.py key <revision>      the inputs' key at a commit: the first 12 hex digits of the SHA-1 of their
                                         listing (each file's mode, its bytes' git blob hash, its path), the files as
                                         `git archive` writes them, from the current directory's repository; exit 2,
                                         saying why, where the key cannot be read
  compiler_inputs.py key-tree <dir>      the same key from the files of a tree on disk (no repository needed); for a
                                         checkout of a commit with no input edited, the commit's key; any byte edited,
                                         another key; exit 2 where it cannot be read
  compiler_inputs.py diff <a> <b>        whether two commits build from the same inputs: exit 0 when their keys are
                                         equal, 1 when not (the inputs git sees differ printed, a line each), 2 when a
                                         key cannot be read
  compiler_inputs.py paths               the inputs, a line each
  compiler_inputs.py --check             every path the sources embed (an include!, include_str! or include_bytes! of
                                         src, tools or build.rs, read by its tokens: whitespace and comments between
                                         them, any of ( [ {, plain and raw string literals) and every file build.rs
                                         reads lies under an input; an embed whose path is not a literal (but the
                                         build's own OUT_DIR), an alias of one of the macros, and a symbolic link
                                         under an input each fail by name; exit 1
  compiler_inputs.py --self-test         the check and the keys on planted trees, the checks that ran counted; git
                                         absent fails it
"""
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile

INPUTS = (
    "src", "std", "tools", "runtime", "build.rs", "Cargo.toml", "Cargo.lock", ".cargo", "rust-toolchain.toml",
    # the plugins' versions, which build.rs reads and bakes in
    "integrations/sbt/plugin-version.txt", "integrations/mill/plugin-version.txt",
    # the files outside the crate the sources embed (include_str!, include_bytes!)
    "bench/zig.sh",
    "tests/cases/anonymous_subclass_jdk_generic.scala",
    "tests/classpath/library/layouts.txt",
    "tests/lsp/libs/lib/liba-1.0-sources.jar",
    "tests/lsp/libs/lib/libb-1.0-sources.jar",
    "tests/native-build/descriptor-features.txt",
    "tests/native-build/descriptors.expected",
    "tests/native-build/library-options.expected",
    "tests/native-link/entries.txt",
    "tests/native-link/scala-collections.txt",
    "tests/support/coursier-files.txt",
    "tests/support/java-numbers.txt",
)
MACROS = ("include", "include_str", "include_bytes")
MAY_EMBED = re.compile(r"include_str|include_bytes|\binclude\s*(?:!|/[*/]|as\b)")
# what build.rs reads: its rerun-if-changed paths and the literal paths it opens
BUILD_READS = re.compile(r'(?:rerun-if-changed=([^"{}\s]+)"|read_to_string\(\s*"([^"]+)"|read_dir\(\s*"([^"]+)")')


class Unreadable(Exception):
    """A key or an embed this module cannot read as the build would: refused, never guessed."""


def under(path, inputs=INPUTS):
    p = os.path.normpath(path)
    return any(p == i or p.startswith(i + "/") for i in inputs)


def entry(path, mode, data):
    digest = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    return f"{mode} blob {digest}\t{path}\n"


def listing_key(lines):
    return hashlib.sha1("".join(sorted(lines)).encode("utf-8", "surrogateescape")).hexdigest()[:12]


def key(rev, root="."):
    """The key of the inputs as `git archive <rev>` writes them, raises Unreadable."""
    try:
        names = subprocess.run(["git", "-C", root, "ls-tree", "-z", "--name-only", rev, "--", *INPUTS],
                               capture_output=True, check=True).stdout.decode("utf-8", "surrogateescape").split("\0")
        names = [n for n in names if n]
        data = subprocess.run(["git", "-C", root, "archive", "--format=tar", rev, "--", *names],
                              capture_output=True, check=True).stdout if names else b""
    except (subprocess.CalledProcessError, OSError) as e:
        raise Unreadable(f"git cannot read {rev}'s inputs: {getattr(e, 'stderr', b'') or e}".rstrip())
    lines = []
    if data:
        with tarfile.open(fileobj=io.BytesIO(data)) as tf:
            for m in tf.getmembers():
                if m.issym() or m.islnk():
                    raise Unreadable(f"{m.name} is a link at {rev}, whose referent the key does not read")
                if m.isfile():
                    lines.append(entry(m.name, "100755" if m.mode & 0o111 else "100644", tf.extractfile(m).read()))
    return listing_key(lines)


def files_of(root):
    """The inputs' files of a tree on disk, raises Unreadable on a link."""
    out = []
    for i in INPUTS:
        p = os.path.join(root, i)
        if os.path.islink(p):
            raise Unreadable(f"{i} is a link, whose referent the key does not read")
        if os.path.isfile(p):
            out.append(i)
        elif os.path.isdir(p):
            for top, dirs, names in os.walk(p):
                rel = os.path.relpath(top, root).replace(os.sep, "/")
                for n in dirs + names:
                    if os.path.islink(os.path.join(top, n)):
                        raise Unreadable(f"{rel}/{n} is a link, whose referent the key does not read")
                dirs.sort()
                out += [f"{rel}/{n}" for n in names]
    return out


def key_tree(root):
    """The key of the inputs' files on disk, their raw bytes, raises Unreadable."""
    lines = []
    for f in files_of(root):
        p = os.path.join(root, f)
        lines.append(entry(f, "100755" if os.stat(p).st_mode & 0o111 else "100644", open(p, "rb").read()))
    return listing_key(lines)


def tokens(text):
    """Rust source as (kind, value, line) tokens, whitespace and comments dropped: 'ident', 'str' (a plain string
    literal's value), 'other-str' (a byte or C string), 'punct' (one character), 'other' (a number, a char literal, a
    lifetime). Raises Unreadable for a literal open at the end."""
    i, n, line = 0, len(text), 1
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
        if c.isspace():
            i += 1
            continue
        if text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if text.startswith("/*", i):
            depth, i = 1, i + 2
            while i < n and depth:
                if text.startswith("/*", i):
                    depth, i = depth + 1, i + 2
                elif text.startswith("*/", i):
                    depth, i = depth - 1, i + 2
                else:
                    line += text[i] == "\n"
                    i += 1
            continue
        m = re.compile(r'([bc]?)r(#*)"').match(text, i)
        if m:
            end = text.find('"' + m.group(2), m.end())
            if end < 0:
                raise Unreadable(f"line {line}: a raw string open at its end")
            yield ("other-str" if m.group(1) else "str", text[m.end():end], line)
            line += text.count("\n", i, end)
            i = end + 1 + len(m.group(2))
            continue
        m = re.compile(r'([bc]?)"').match(text, i)
        if m:
            j, raw = m.end(), []
            while j < n and text[j] != '"':
                raw.append(text[j:j + 2] if text[j] == "\\" else text[j])
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                raise Unreadable(f"line {line}: a string open at its end")
            value = "".join(raw)
            yield ("other-str" if m.group(1) or "\\" in value else "str", value, line)
            line += text.count("\n", i, j)
            i = j + 1
            continue
        m = re.compile(r"'(?:\\.[^']*|[^\\'])'|'[A-Za-z_][A-Za-z0-9_]*").match(text, i)
        if m:
            yield ("other", m.group(0), line)
            i = m.end()
            continue
        m = re.compile(r"[A-Za-z_][A-Za-z0-9_]*").match(text, i)
        if m:
            yield ("ident", m.group(0), line)
            i = m.end()
            continue
        m = re.compile(r"[0-9][0-9A-Za-z_.]*").match(text, i)
        if m:
            yield ("other", m.group(0), line)
            i = m.end()
            continue
        yield ("punct", c, line)
        i += 1


CLOSE = {"(": ")", "[": "]", "{": "}"}


def embeds_of(text):
    """The calls of include!, include_str! and include_bytes! in Rust source: ([(line, path)], [why unread]). A path is
    a plain string literal, the whole argument; the build's own OUT_DIR (concat!(env!("OUT_DIR"), "...")) names no
    input and is passed; an alias of a macro, or any other argument, is unread."""
    try:
        toks = list(tokens(text))
    except Unreadable as e:
        return [], [str(e)]
    paths, unread = [], []
    for k, (kind, value, line) in enumerate(toks):
        if kind != "ident" or value not in MACROS:
            continue
        after = toks[k + 1:k + 8]
        if after and after[0][:2] == ("ident", "as"):
            unread.append(f"line {line}: an alias of {value} ({value} as {after[1][1] if len(after) > 1 else '?'}), whose calls this check cannot follow")
            continue
        if not after or after[0][:2] != ("punct", "!"):
            continue
        if len(after) < 2 or after[1][0] != "punct" or after[1][1] not in CLOSE:
            unread.append(f"line {line}: {value}! not followed by a delimiter")
            continue
        close = CLOSE[after[1][1]]
        if len(after) >= 4 and after[2][0] == "str" and after[3][:2] == ("punct", close):
            paths.append((line, after[2][1]))
            continue
        out_dir = [t[:2] for t in toks[k + 3:k + 12]]
        if out_dir[:7] == [("ident", "concat"), ("punct", "!"), ("punct", "("), ("ident", "env"), ("punct", "!"),
                           ("punct", "("), ("str", "OUT_DIR")]:
            continue
        unread.append(f"line {line}: {value}! with an argument that is not a plain string literal")
    return paths, unread


def embedded(root="."):
    """({path: the file naming it}, [`<file>: <why unread>`]): every path an include macro of src, tools or build.rs
    names (relative to its file, as the macros read them), and every file build.rs reads."""
    out, unread = {}, []
    files = sorted(os.path.join(top, n) for base in ("src", "tools") for top, _, names in os.walk(os.path.join(root, base))
                   for n in names if n.endswith(".rs"))
    if os.path.exists(os.path.join(root, "build.rs")):
        files.append(os.path.join(root, "build.rs"))
    for f in files:
        rel_f = os.path.relpath(f, root).replace(os.sep, "/")
        text = open(f, encoding="utf-8", errors="replace").read()
        # a file where neither name of the two appears, nor `include` before a `!`, a comment or `as`, holds no call of
        # the macros and no alias of them
        paths, why = embeds_of(text) if MAY_EMBED.search(text) else ([], [])
        unread += [f"{rel_f}: {w}" for w in why]
        for _, p in paths:
            rel = os.path.relpath(os.path.normpath(os.path.join(os.path.dirname(f), p)), root)
            out[rel.replace(os.sep, "/")] = rel_f
        if rel_f == "build.rs":
            for m in BUILD_READS.finditer(text):
                out[os.path.normpath(next(g for g in m.groups() if g))] = "build.rs"
    return out, unread


def check(root=".", quiet=False):
    """(outside, unread): the embeds and reads outside the inputs, and the forms unread (links under an input among
    them). Printed unless quiet; exit status 1 when either holds one."""
    found, unread = embedded(root)
    outside = sorted((p, by) for p, by in found.items() if not under(p))
    try:
        files_of(root)
    except Unreadable as e:
        unread.append(str(e))
    if not quiet:
        for p, by in outside:
            print(f"FAIL compiler-inputs: {by} embeds or reads {p}, which no input of tests/support/compiler_inputs.py holds")
        for u in unread:
            print(f"FAIL compiler-inputs: {u}: not read, so not held to the inputs")
        print(f"compiler-inputs: {len(INPUTS)} inputs; {len(found)} paths the sources embed or build.rs reads; "
              f"{len(outside)} outside; {len(unread)} not read")
    return outside, unread


def self_test():
    import shutil
    import tempfile
    wrong, red, green = [], 0, 0

    def judge(what, ok, is_red):
        nonlocal red, green
        red, green = red + is_red, green + (not is_red)
        if not ok:
            wrong.append(what)

    git = shutil.which("git")
    if not git:
        print("FAIL compiler-inputs self-test: git is not on PATH, so the keys' plants cannot run")
        print("compiler-inputs self-test: 1 failed; plants: red 0, green 0")
        return 1
    # no machine's own git configuration (core.autocrlf and the like) in the plants: the key's git calls inherit this
    os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    env = dict(os.environ)
    cfg = ["-c", "user.name=ci", "-c", "user.email=ci@localhost", "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false"]

    def plant(d, files):
        for f, t in files.items():
            os.makedirs(os.path.dirname(os.path.join(d, f)) or d, exist_ok=True)
            with open(os.path.join(d, f), "wb") as fh:
                fh.write(t if isinstance(t, bytes) else t.encode())

    def git_in(d, *args):
        subprocess.run([git, *cfg, *args], cwd=d, check=True, env=env, capture_output=True)

    # THE EMBED FORMS: each names a file outside the inputs, so the check finds it outside or refuses the form
    forms = [
        ('const A: &[u8] = include_bytes!("../tests/other/a.bin");', "outside"),
        ('const A: &[u8] = include_bytes! ("../tests/other/a.bin");', "outside"),
        ('const A: &[u8] = include_bytes!["../tests/other/a.bin"];', "outside"),
        ('const A: &[u8] = include_bytes!{"../tests/other/a.bin"};', "outside"),
        ('const A: &[u8] = include_bytes /* a comment */ ! ( // and another\n "../tests/other/a.bin" );', "outside"),
        ('const A: &str = std::include_str!(r#"../tests/other/a.bin"#);', "outside"),
        ('const A: &str = include_str!(concat!(env!("CARGO_MANIFEST_DIR"), "/tests/x.txt"));', "unread"),
        ('use std::include_bytes as ib;\nconst A: &[u8] = ib!("../tests/other/a.bin");', "unread"),
        ('const A: &str = include_str!("../tests/other/\\x61.bin");', "unread"),
    ]
    greens = [
        'include!(concat!(env!("OUT_DIR"), "/index.rs"));',
        'const A: &str = include_str!("../tests/support/java-numbers.txt");',
        '// include_bytes!("../tests/other/a.bin")\nconst S: &str = "include_bytes!(\\"../tests/other/a.bin\\")";',
        "fn include(x: u8) -> u8 { x }\nconst L: &'static str = \"x\";",
    ]
    for i, (form, want) in enumerate(forms + [(g, "green") for g in greens]):
        with tempfile.TemporaryDirectory() as d:
            plant(d, {"src/a.rs": form + "\n", "tests/support/java-numbers.txt": "1\n"})
            outside, unread = check(d, quiet=True)
            if want == "outside":
                judge(f"the form `{form}`: {outside} {unread}", [p for p, _ in outside] == ["tests/other/a.bin"] and not unread, True)
            elif want == "unread":
                judge(f"the form `{form}` not refused: {outside} {unread}", bool(unread), True)
            else:
                judge(f"the green form `{form}`: {outside} {unread}", not outside and not unread, False)
    # THE KEYS: a repository holding every declared input; a clean checkout's two keys equal (a CRLF file among them);
    # one byte edited under each declared input moves both keys; the edits a normalisation would hide move them too;
    # a link under an input refused by both and by the check
    with tempfile.TemporaryDirectory() as d:
        files = {}
        for i in INPUTS:
            name = f"{i}/f{len(files)}.txt" if "." not in os.path.basename(i) or i in (".cargo",) else i
            files[name] = f"{i}\n"
        files[".gitattributes"] = "*.cmd text eol=crlf\nauto/* text=auto\n"
        files["tools/x.cmd"] = "@echo off\necho x\n"
        files["src/plain.txt"] = "a\n"
        files["src/auto/nul.bin"] = b"a\0b\n"
        plant(d, files)
        git_in(d, "init", "-q")
        git_in(d, "add", "-A")
        git_in(d, "commit", "-q", "-m", "t")
        for f in files:
            os.remove(os.path.join(d, f))
        git_in(d, "checkout", "-q", "--", ".")
        k0 = key("HEAD", d)
        judge(f"a clean checkout's keys differ (a CRLF file among them): tree {key_tree(d)}, commit {k0}", key_tree(d) == k0, False)
        judge("tools/x.cmd not checked out with CRLF", open(os.path.join(d, "tools/x.cmd"), "rb").read() == b"@echo off\r\necho x\r\n", False)
        last_tree, last = k0, k0
        edits = [(f, files[f] if isinstance(files[f], bytes) else files[f].encode()) for f in files if under(f) and f != "tools/x.cmd"]
        edits = [(f, b + b"!") for f, b in edits] + [("src/plain.txt", b"a\r\n"), ("src/auto/nul.bin", b"a\0b\r\n"),
                                                    ("tools/x.cmd", b"@echo off\r\necho y\r\n")]
        for f, data in edits:
            plant(d, {f: data})
            kt = key_tree(d)
            git_in(d, "add", "-A")
            git_in(d, "commit", "-q", "-m", f)
            kc = key("HEAD", d)
            judge(f"an edit of {f} kept the tree's key", kt != last_tree, True)
            judge(f"an edit of {f} kept the commit's key", kc != last, True)
            last_tree, last = kt, kc
        declared = {f.split("/f")[0] if "/f" in f else f for f in files if under(f)}
        judge(f"a declared input with no plant: {sorted(set(INPUTS) - declared)}", set(INPUTS) <= declared, False)
        os.symlink("../tests/other/a.bin", os.path.join(d, "src/link.bin"))
        for what, call in (("key-tree", lambda: key_tree(d)), ("the check", lambda: check(d, quiet=True))):
            try:
                r = call()
                judge(f"{what} took a link under an input", what == "the check" and bool(r[1]), True)
            except Unreadable:
                judge(f"{what} took a link under an input", what == "key-tree", True)
        git_in(d, "add", "-A")
        git_in(d, "commit", "-q", "-m", "link")
        try:
            key("HEAD", d)
            judge("the commit's key took a link under an input", False, True)
        except Unreadable:
            judge("the commit's key took a link under an input", True, True)
    for w in wrong:
        print("FAIL compiler-inputs self-test: " + w)
    print(f"compiler-inputs self-test: {len(wrong)} failed; plants: red {red}, green {green}")
    return 1 if wrong else 0


def main(argv):
    try:
        if argv[:1] == ["--self-test"]:
            return self_test()
        if argv[:1] == ["--check"]:
            outside, unread = check()
            return 1 if outside or unread else 0
        if argv[:1] == ["paths"]:
            print("\n".join(INPUTS))
            return 0
        if argv[:1] == ["key"] and len(argv) == 2:
            print(key(argv[1]))
            return 0
        if argv[:1] == ["key-tree"] and len(argv) == 2:
            print(key_tree(argv[1]))
            return 0
        if argv[:1] == ["diff"] and len(argv) == 3:
            same = key(argv[1]) == key(argv[2])
            r = subprocess.run(["git", "diff", "--name-only", argv[1], argv[2], "--", *INPUTS], capture_output=True, text=True)
            names = r.stdout.splitlines() if r.returncode == 0 else []
            if not same:
                print("\n".join(names) if names else "(the files as checked out differ: their conversions)")
            return 0 if same else 1
    except Unreadable as e:
        print(f"compiler-inputs: {e}", file=sys.stderr)
        return 2
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
