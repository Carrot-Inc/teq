#!/usr/bin/env python3
"""tests/extension-members/special.py <teq> [<label>] [--write-expected] [--redo-stale]: the table's cells that need
legs of their own.

- JavaScript export cells (special/sjs/<id>/Main.scala): the oracle is Scala.js's own run (scala-cli 3.8.4 `--js
  --js-mode dev --js-no-opt`, run by node); teq's legs are its development build and its release build, run by node.
- Two-module cells (special/mod/<id>/lib/*.scala, use/*.scala, entry in `entry.txt`): the oracle is scalac building
  the library and the use (JVM run). teq's legs run its interpreter, JavaScript and JVM over a library scalac built
  (`sclib.*`) and over one teq built (`teqlib.*`); `teqlib.scalac` is scalac's own use over teq's library.

As run.py: every record carries the sha256 of its cell's sources and, for teq's legs, of the binary (`src`, `teq`); a
record of other bytes is VOID unless --redo-stale; every verdict is held to expected-special.tsv (a wrong value
with a digest of what it printed); any VOID or deviation fails the run."""
import hashlib, json, os, re, subprocess, sys, time
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent.parent / "support"))
from jvm import java, javac, javap, scala_cli, LOG_OPTIONS  # noqa: E402  every JVM the runner starts: tests/support/jvm.py
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "out" / "extension-members"
teq = sys.argv[1]
label = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "tree"
REDO = "--redo-stale" in sys.argv
# scala-cli resolves offline from the coursier cache; a hosted job without the cache warm sets
# EXTENSION_MEMBERS_ONLINE=1 so that it fetches scala3-compiler and Scala.js's linker once.
OFFLINE = [] if os.environ.get("EXTENSION_MEMBERS_ONLINE") else ["--offline"]
SL = os.path.join(os.environ.get("COURSIER_CACHE", os.path.expanduser("~/.cache/coursier/v1")), "https/repo1.maven.org/maven2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar")
# The wait file: while a file the environment variable TEQ_WAIT_FILE names exists (several separated by `:`), the
# runner waits before a scalac batch; unset, it does not wait.
WAIT_FILES = tuple(f for f in os.environ.get("TEQ_WAIT_FILE", "").split(os.pathsep) if f)
TEQ_ID = hashlib.sha256(Path(teq).read_bytes()).hexdigest()[:20]
work = OUT / f"work-special-{label}"
work.mkdir(parents=True, exist_ok=True)
stale, void, not_run = [], 0, set()


def gate():
    for i in range(40):
        if not any(os.path.exists(f) for f in WAIT_FILES):
            return
        time.sleep(60)
    print("special.py: STOPPED: a wait file stayed forty minutes", flush=True)
    os._exit(3)


def sh(cmd, cwd, timeout):
    try:
        p = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, timeout=timeout, errors="replace")
        return {"rc": p.returncode, "out": p.stdout, "err": p.stderr[-2000:]}
    except subprocess.TimeoutExpired:
        return {"rc": "timeout", "out": "", "err": "timeout"}


# Every special record's key holds what made it besides its cell's sources: the oracle's identity (scalac/Multi.scala,
# which fixes scalac's version and options for the diagnostics cells; tests/support/jvm.py and its argument file, how every JVM is started; the scala-library
# jar) and this runner's own bytes,
# which hold every scala-cli and teq command line of its legs. A changed runner or oracle makes every record stale.
SPECIAL_ID = hashlib.sha256((HERE / "scalac" / "Multi.scala").read_bytes() + b"\0" + (HERE.parent / "support" / "jvm.py").read_bytes() + b"\0" + Path(LOG_OPTIONS).read_bytes() + b"\0" + SL.encode() + b"\0"
                            + (Path(SL).read_bytes() if Path(SL).exists() else b"missing") + b"\0"
                            + Path(__file__).read_bytes()).hexdigest()[:20]


def digest(d):
    h = hashlib.sha256(SPECIAL_ID.encode() + b"\0")
    # A watch cell's edit (b.after) is a source of its record too.
    for f in sorted(d.rglob("*.scala")) + sorted(d.glob("entry.txt")) + sorted(d.glob("*.after")) + sorted(d.rglob("*.java")):
        h.update(str(f.relative_to(d)).encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()[:20]


def record(cid, name, src, binary, make):
    """A leg's record, made by `make` unless a record of these bytes is kept; None when kept of other bytes."""
    w = work / cid
    w.mkdir(parents=True, exist_ok=True)
    f = w / f"{name}.json"
    if f.exists():
        r = json.loads(f.read_text())
        if r.get("src") == src and r.get("teq") == (TEQ_ID if binary else None):
            return r
        if not REDO:
            stale.append(f"{cid} {name}")
            return None
    gate()
    r = make(w)
    r["src"], r["teq"] = src, (TEQ_ID if binary else None)
    f.write_text(json.dumps(r))
    return r


ERRORS_FOUND = re.compile(r"^\d+ errors? found$", re.M)
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def failure_kind(r):
    """What a failed compiler says: `refused` (it reported errors: exit 1 and its `N errors found` line, teq's and
    scalac's alike), `crashed` (teq panicked: exit 101), or None: it could not start, was killed or timed out, or failed
    otherwise (a dependency it could not fetch), which is no verdict: VOID."""
    text = ANSI.sub("", (r.get("err") or "") + "\n" + (r.get("out") or ""))
    if r.get("rc") == 1 and ERRORS_FOUND.search(text):
        return "refused"
    if r.get("rc") == 101 and "panicked" in text:
        return "crashed"
    return None


def ran(r):
    """Whether a run ran: it timed out (the program did not end) or exited by itself; a command that could not start
    (126, 127) or was killed by a signal did not."""
    return r.get("rc") == "timeout" or (isinstance(r.get("rc"), int) and r["rc"] >= 0 and r["rc"] not in (126, 127))


def stable(out):
    out = re.sub(r"\$\$Lambda[^@\s]*@[0-9a-f]+", "$$Lambda@<hash>", out)
    return re.sub(r"@[0-9a-f]{5,}\b", "@<hash>", out)


def judge(oracle, r):
    if oracle is None or r is None:
        return "VOID"
    if oracle.get("build_failed"):
        # scalac refused only where it reported errors; an oracle that could not build otherwise is NOT RUN: VOID
        if failure_kind(oracle) != "refused":
            last = [l for l in ANSI.sub("", (oracle.get("err") or "") + "\n" + (oracle.get("out") or "")).splitlines() if l.strip()]
            not_run.add(f"the oracle could not build (exit {oracle.get('rc')}): {last[-1][:160] if last else 'no output'}")
            return "VOID"
        if not r.get("build_failed") and not (r.get("rc") != 0 and failure_kind(r)):
            return "wrong acceptance" if ran(r) else "VOID"
        k = failure_kind(r)
        return "refused as scalac" if k == "refused" else (k or "VOID")
    if r.get("build_failed"):
        return failure_kind(r) or "VOID"
    if r.get("rc") != 0 and failure_kind(r):
        # the interpreter's leg compiles and runs in one: its compilation refused
        return failure_kind(r)
    if not ran(r) or not ran(oracle):
        return "VOID"
    same = (r["rc"] == 0) == (oracle["rc"] == 0) and stable(r["out"]) == stable(oracle["out"])
    if same:
        return "right"
    return "wrong value " + hashlib.sha256(f"{r['rc'] == 0}\0{stable(r['out'])}".encode()).hexdigest()[:12]


def built_then_run(build, run, cwd):
    b = sh(build, cwd, 300)
    if b["rc"] != 0:
        return {"build_failed": True, "rc": b["rc"], "out": "", "err": b["err"]}
    r = sh(run, cwd, 60)
    r["build"] = b["rc"]
    return r


got = {}
for d in sorted((HERE / "special" / "sjs").iterdir()):
    cid, src = "sjs_" + d.name, digest(d)
    main = d / "Main.scala"
    oracle = record(cid, "scalajs", src, False, lambda w: built_then_run(
        scala_cli("package", "--js", "--js-mode", "dev", "--js-no-opt", "-S", "3.8.4", *OFFLINE,
         "-q", main, "-o", w / "oracle.js", "-f"), ["node", w / "oracle.js"], w))
    for name, extra in (("js-dev", []), ("js-release", ["--release"])):
        r = record(cid, name, src, True, lambda w, extra=extra, name=name: built_then_run(
            [teq, "compiler", "build", main, *extra, "-o", w / f"{name}.js"], ["node", w / f"{name}.js"], w))
        got[(cid, name)] = judge(oracle, r)
for d in sorted((HERE / "special" / "mod").iterdir()):
    cid, src = "mod_" + d.name, digest(d)
    entry = (d / "entry.txt").read_text().strip()
    libs, uses = sorted((d / "lib").glob("*.scala")), sorted((d / "use").glob("*.scala"))
    sclib = record(cid, "scalac-lib", src, False, lambda w: sh(scala_cli("compile", "-S", "3.8.4", *OFFLINE,
                                                                 "-q", "-d", w / "sclib", *libs), w, 300))
    oracle = None
    if sclib is not None and sclib["rc"] != 0:
        # scalac refused the library (its errors), or it could not build it: VOID
        oracle = {"build_failed": True, "rc": sclib["rc"], "out": sclib.get("out", ""), "err": sclib.get("err", "")} if failure_kind(sclib) == "refused" else None
    elif sclib is not None:
        cp = work / cid / "sclib"
        oracle = record(cid, "scalac-use", src, False, lambda w: built_then_run(
            scala_cli("compile", "-S", "3.8.4", *OFFLINE, "-q", "-d", w / "scuse", "--classpath", cp, *uses),
            java("-cp", f"{w / 'scuse'}:{cp}:{SL}", entry), w))
    teqlib = record(cid, "teq-lib", src, True, lambda w: sh([teq, "compiler", "build", *libs, "--target", "jvm", "--classpath", SL,
                                                             "--products", w / "teqlib"], w, 300))
    for side, cp in (("sclib", work / cid / "sclib"), ("teqlib", work / cid / "teqlib")):
        for name in ("interp", "js", "jvm"):
            leg = f"{side}.{name}"
            if name == "interp":
                mk = lambda w, cp=cp: built_then_run(["true"], [teq, "interp", "--classpath", f"{cp}:{SL}", *uses], w)
            elif name == "js":
                mk = lambda w, cp=cp, leg=leg: built_then_run([teq, "compiler", "build", *uses, "--classpath", cp, "-o", w / f"{leg}.js"],
                                                              ["node", w / f"{leg}.js"], w)
            else:
                mk = lambda w, cp=cp, leg=leg: built_then_run([teq, "compiler", "build", *uses, "--target", "jvm", "--classpath", f"{cp}:{SL}",
                                                               "-o", w / f"{leg}.jar"], java("-cp", f"{w / (leg + '.jar')}:{cp}:{SL}", entry), w)
            if side == "teqlib" and teqlib is not None and teqlib["rc"] != 0:
                # teq's library build failed: its legs are its verdict (refused, crashed) or VOID, not builds over a
                # missing class path
                r = {"build_failed": True, "rc": teqlib["rc"], "out": teqlib.get("out", ""), "err": teqlib.get("err", "")}
            else:
                r = record(cid, leg, src, True, mk)
            got[(cid, leg)] = judge(oracle, r)
    if teqlib is not None and teqlib["rc"] != 0:
        # scalac's use over a library teq could not build is no verdict on scalac: teq's failure decides it, or VOID
        r = {"build_failed": True, "rc": teqlib["rc"], "out": teqlib.get("out", ""), "err": teqlib.get("err", "")}
    else:
        r = None if teqlib is None else record(cid, "teqlib.scalac", src, True, lambda w: built_then_run(
            scala_cli("compile", "-S", "3.8.4", *OFFLINE, "-q", "-d", w / "scteq", "--classpath", w / "teqlib", *uses),
            java("-cp", f"{w / 'scteq'}:{w / 'teqlib'}:{SL}", entry), w))
    got[(cid, "teqlib.scalac")] = judge(oracle, r)

# Java-library cells (special/javalib/<id>/lib/*.java, use/*.scala, entry in `entry.txt`): a Scala program over a Java
# library (the overriding relation's: a Java parent, its varargs, arrays, raw types, a field beside a method). javac
# builds the library; the oracle is scalac's use over it, run on the JVM. teq's legs over the same classes: the JVM, and
# the interpreter. JavaScript cannot read a Java library: no leg.
for d in sorted((HERE / "special" / "javalib").iterdir()) if (HERE / "special" / "javalib").is_dir() else []:
    cid, src = "javalib_" + d.name, digest(d)
    entry = (d / "entry.txt").read_text().strip()
    javas, uses = sorted((d / "lib").glob("*.java")), sorted((d / "use").glob("*.scala"))
    jlib = record(cid, "javac-lib", src, False, lambda w: sh(javac("-d", w / "jlib", *javas), w, 300))
    cp = work / cid / "jlib"
    if jlib is None:
        oracle = None
    elif jlib["rc"] != 0:
        # the Java compiler could not build the library: no oracle, NOT RUN
        oracle = None
        not_run.add(f"{cid}: the Java compiler could not build the library (exit {jlib['rc']})")
    else:
        oracle = record(cid, "scalac-use", src, False, lambda w: built_then_run(
            scala_cli("compile", "-S", "3.8.4", *OFFLINE, "-q", "-d", w / "scuse", "--classpath", cp, *uses),
            java("-cp", f"{w / 'scuse'}:{cp}:{SL}", entry), w))
    for name in ("interp", "jvm"):
        if name == "interp":
            mk = lambda w: built_then_run(["true"], [teq, "interp", "--classpath", f"{cp}:{SL}", *uses], w)
        else:
            mk = lambda w: built_then_run([teq, "compiler", "build", *uses, "--target", "jvm", "--classpath", f"{cp}:{SL}", "-o", w / "jvm.jar"],
                                          java("-cp", f"{w / 'jvm.jar'}:{cp}:{SL}", entry), w)
        r = None if jlib is None or jlib["rc"] != 0 else record(cid, name, src, True, mk)
        got[(cid, name)] = judge(oracle, r)

# Class-file cells (special/classfile/<id>/Main.scala, probes.txt: `<class> <TAB> <method as javap -p prints it>`): for
# each probe, whether teq's JVM product declares that method, against whether scalac's classes do.
def declares(classpath, cls, method, w):
    r = sh(javap("-p", "-cp", classpath, cls), w, 60)
    if r["rc"] == 1 and "class not found" in (r["out"] + r["err"]):
        return False
    if r["rc"] != 0:
        return None  # javap could not start or failed otherwise: no answer
    return any(re.search(r"\s" + re.escape(method) + r"(\s|;|$)", l) for l in r["out"].splitlines())


for d in sorted((HERE / "special" / "classfile").iterdir()) if (HERE / "special" / "classfile").is_dir() else []:
    cid, src = "classfile_" + d.name, digest(d)
    main = d / "Main.scala"
    probes = [l.split("\t") for l in (d / "probes.txt").read_text().splitlines() if l.strip()]
    sc = record(cid, "scalac-classes", src, False, lambda w: sh(scala_cli("compile", "-S", "3.8.4", *OFFLINE,
                                                                  "-q", "-d", w / "sc", main), w, 300))
    tq = record(cid, "teq-classes", src, True, lambda w: sh([teq, "compiler", "build", main, "--target", "jvm", "--classpath", SL, "-o", w / "teq.jar"], w, 300))
    for cls, method in probes:
        leg = f"declares {cls}.{method}"
        if sc is None or tq is None:
            got[(cid, leg)] = "VOID"
            continue
        w = work / cid
        if sc["rc"] != 0:
            k = failure_kind(tq) if tq["rc"] != 0 else "accepted"
            got[(cid, leg)] = ("VOID" if failure_kind(sc) != "refused" else
                               {"accepted": "wrong acceptance", "refused": "refused as scalac", "crashed": "crashed"}.get(k, "VOID"))
        elif tq["rc"] != 0:
            got[(cid, leg)] = failure_kind(tq) or "VOID"
        else:
            want, have = declares(w / "sc", cls, method, w), declares(w / "teq.jar", cls, method, w)
            if want is None or have is None:
                got[(cid, leg)] = "VOID"
            else:
                got[(cid, leg)] = "right" if want == have else f"wrong value {'declared' if have else 'absent'}"

# Diagnostics cells (special/diag/<id>/Main.scala): the ORDERED list of (line, column, level, the WHOLE message, its
# lines joined by " | " and its spaces collapsed) teq's check reports, against scalac's (dotty-multi, one JVM for all of
# them, every line of each message; both columns 1-based), as the leg `diagnostics`. teq's message is its header line and
# the continuation lines under it; the source line it quotes and the caret line under it are the position, not the
# message, and are left out. The continuation is what says which error was chosen (a final member's before an
# incompatible type's: RefChecks 533-534 before 604-620). Beside it the leg `pair`: the same order of (line, column, level, the members the message names, as
# "<kind> <name> in <owner kind> <owner>"), the place and the pair's identity whatever the wording. A compiler that
# reports only the first of three diagnostics, or reports them in another order, is wrong on both. Rows 7 and 8 of the
# page's ledger: the rule-1.3 message both ways, E208 (a receiver's default) and E194 (an extension a member hides); the
# overriding relation's cells (diag/ov_*, diag/ovr_*).
def norm(msg):
    return re.sub(r"\s+", " ", msg.strip())


MEMBER = re.compile(r"\b(method|value|variable|lazy value|getter|setter|type|class|trait|object)\s+(`[^`]+`|[\w$]+)\s+in\s+(class|trait|object|package)\s+([\w$.]+)")


def pair_of(diags):
    """The pair's identity of each diagnostic, in order: its place, level and the members its message names."""
    return [[d[0], d[1], d[2], sorted(" ".join(m) for m in MEMBER.findall(d[3]))] for d in diags]


diag_dirs = sorted((HERE / "special" / "diag").iterdir()) if (HERE / "special" / "diag").is_dir() else []
if diag_dirs:
    batch_dir = work / "diag-scalac"
    pending = [d for d in diag_dirs if not (work / ("diag_" + d.name) / "scalac-diags.json").exists()
               or json.loads((work / ("diag_" + d.name) / "scalac-diags.json").read_text()).get("src") != digest(d)]
    if pending and (REDO or not any((work / ("diag_" + d.name) / "scalac-diags.json").exists() for d in pending)):
        gate()
        batch_dir.mkdir(parents=True, exist_ok=True)
        (batch_dir / "cells.tsv").write_text("".join(f"diag_{d.name}\t{d}\tMain.scala\t\n" for d in pending))
        sh(scala_cli("run", str(HERE / "scalac"), *OFFLINE, "-q", "--",
            batch_dir / "cells.tsv", batch_dir, SL), HERE, 1200)
        rows = {l.split("\t")[0]: l.split("\t") for l in (batch_dir / "scalac.tsv").read_text().splitlines() if l}
        for d in pending:
            row = rows.get("diag_" + d.name)
            diags = []
            if row and len(row) > 4 and row[4]:
                for item in row[4].split(" || "):
                    m = re.match(r"(\d+):(\d+):(error|warning|info):E-?\d+:(.*)", item)
                    if m and m.group(3) != "info" and not re.match(r"\d+ (errors?|warnings?) found", m.group(4)):
                        diags.append([int(m.group(1)), int(m.group(2)), m.group(3), norm(m.group(4))])
            (work / ("diag_" + d.name)).mkdir(parents=True, exist_ok=True)
            (work / ("diag_" + d.name) / "scalac-diags.json").write_text(json.dumps({"src": digest(d), "diags": diags if row else None}))
    for d in diag_dirs:
        cid, src = "diag_" + d.name, digest(d)
        sc = json.loads((work / cid / "scalac-diags.json").read_text()) if (work / cid / "scalac-diags.json").exists() else None
        if sc is None or sc.get("src") != src or sc.get("diags") is None:
            stale.append(f"{cid} scalac diagnostics")
            got[(cid, "diagnostics")] = got[(cid, "pair")] = "VOID"
            continue

        def check(w, d=d):
            r = sh([teq, "compiler", "check", d / "Main.scala"], w, 120)
            source = (d / "Main.scala").read_text().splitlines()
            diags, lines = [], None
            for l in (r["out"] + "\n" + r["err"]).splitlines():
                m = re.match(r"^.*?:(\d+):(\d+): (error|warning): (.*)$", l)
                if m:
                    lines = [m.group(4)]
                    diags.append([int(m.group(1)), int(m.group(2)), m.group(3), lines])
                elif lines is not None and re.match(r"^\d+ (errors?|warnings?) found", l):
                    lines = None
                elif lines is not None:
                    at = diags[-1][0]
                    quoted = 0 < at <= len(source) and l.strip() == source[at - 1].strip() and l.strip() != ""
                    if not quoted and not re.match(r"^\s*\^+\s*$", l):
                        lines.append(l)
            for x in diags:
                while len(x[3]) > 1 and not x[3][-1].strip():
                    x[3].pop()
                x[3] = norm(" | ".join(x[3]))
            return {"rc": r["rc"], "out": json.dumps(diags), "err": r["err"][-2000:]}
        r = record(cid, "teq-diags", src, True, check)
        if r is None:
            got[(cid, "diagnostics")] = got[(cid, "pair")] = "VOID"
            continue
        if r["rc"] not in (0, 1) or (r["rc"] == 1 and not ERRORS_FOUND.search(r.get("err", ""))):
            got[(cid, "diagnostics")] = got[(cid, "pair")] = failure_kind(r) or "VOID"
            continue
        mine, theirs = json.loads(r["out"]), sc["diags"]
        got[(cid, "diagnostics")] = "right" if mine == theirs else "wrong value " + hashlib.sha256(r["out"].encode()).hexdigest()[:12]
        mp, tp = pair_of(mine), pair_of(theirs)
        got[(cid, "pair")] = "right" if mp == tp else "wrong value " + hashlib.sha256(json.dumps(mp).encode()).hexdigest()[:12]

# Watch cells (special/watch/<id>/a.scala, b.scala and b.after): a kept JavaScript session (`compiler watch -o`) over
# a.scala and b.scala; b.scala replaced by b.after and `build` sent; the session's output then against a fresh build of
# the same two files: the bytes equal, and node's run of each the same. An export added in another file than the method
# it would rename, and one removed (the page's condition 1 (iii)).
def watch_cell(d, w):
    import shutil
    src = w / "src"
    if src.exists():
        shutil.rmtree(src)
    src.mkdir(parents=True)
    shutil.copy(d / "a.scala", src / "a.scala")
    shutil.copy(d / "b.scala", src / "b.scala")
    # The session driven by a shell pipeline, as tests/split-watch.sh drives one: its commands from a subshell, its
    # answers to a file. The first build answered within its three seconds; then b.scala replaced and `build <path>`
    # sent with the empty line that ends a build's paths (src/watch.rs `read_command`); the build's answer awaited
    # (`answered` marks it) before `quit`. A session that has not answered the build by then is a timeout, not a
    # verdict: an answer that comes only at the end of the input is not the build's.
    answered = w / "answered"
    if answered.exists():
        answered.unlink()
    build = f'echo "build {src / "b.scala"}"; echo; '
    script = (f'( sleep 3; cp "{d / "b.after"}" "{src / "b.scala"}"; {build}'
              f'for i in $(seq 120); do [ "$(grep -c . "{w / "answers"}" 2>/dev/null)" -ge 2 ] && {{ touch "{answered}"; break; }}; sleep 0.25; done; '
              f'echo quit ) | '
              f'timeout 120 "{teq}" compiler watch "{src / "a.scala"}" "{src / "b.scala"}" -o "{w / "session.js"}" > "{w / "answers"}" 2> "{w / "session.err"}"')
    subprocess.run(["bash", "-c", script], cwd=w, timeout=180)
    answers = [l for l in (w / "answers").read_text(errors="replace").splitlines() if l.strip()] if (w / "answers").exists() else []
    if not answers:
        # the session never answered its first build: it could not start, or crashed
        err = (w / "session.err").read_text(errors="replace") if (w / "session.err").exists() else ""
        return {"rc": "crashed" if "panicked" in err else "no session", "out": "", "err": err[-2000:]}
    if len(answers) < 2 or not answered.exists():
        when = "before" if answered.exists() else "not before"
        return {"rc": "timeout", "out": "", "err": f"the session answered {len(answers)} of 2 builds, the build {when} quit"}
    fresh = sh([teq, "compiler", "build", src / "a.scala", src / "b.scala", "-o", w / "fresh.js"], w, 240)
    if fresh["rc"] != 0:
        return {"rc": failure_kind(fresh) or "no fresh build", "out": "", "err": fresh["err"]}
    same = (w / "session.js").read_bytes() == (w / "fresh.js").read_bytes()
    run_s, run_f = sh(["node", w / "session.js"], w, 60), sh(["node", w / "fresh.js"], w, 60)
    return {"rc": 0, "out": json.dumps({"bytes equal": same, "session": [run_s["rc"], run_s["out"]], "fresh": [run_f["rc"], run_f["out"]],
                                        "answers": [a[:200] for a in answers[:2]]}), "err": ""}


for d in sorted((HERE / "special" / "watch").iterdir()) if (HERE / "special" / "watch").is_dir() else []:
    # The leg's version is part of its records' key: the records an earlier leg made are stale.
    cid, src = "watch_" + d.name, digest(d) + "/watch-leg-2"
    r = record(cid, "session-vs-fresh", src, True, lambda w, d=d: watch_cell(d, w))
    if r is None:
        got[(cid, "session-vs-fresh")] = "VOID"
    elif r["rc"] in ("refused", "crashed"):
        got[(cid, "session-vs-fresh")] = r["rc"]
    elif r["rc"] in ("no session", "no fresh build"):
        got[(cid, "session-vs-fresh")] = "VOID"
    elif r["rc"] != 0:
        got[(cid, "session-vs-fresh")] = "wrong value " + str(r["rc"])
    else:
        o = json.loads(r["out"])
        # A wrong value's digest is of what the cell judges, not of the session's answers (their times, the paths).
        judged = json.dumps({k: o[k] for k in ("bytes equal", "session", "fresh")})
        got[(cid, "session-vs-fresh")] = "right" if o["bytes equal"] and o["session"] == o["fresh"] else "wrong value " + hashlib.sha256(judged.encode()).hexdigest()[:12]

void = sum(v == "VOID" for v in got.values()) + len(stale)
exp_path = HERE / "expected-special.tsv"
dev = []
if "--write-expected" in sys.argv:
    exp_path.write_text("".join(f"{c}\t{l}\t{v}\n" for (c, l), v in sorted(got.items())))
elif not exp_path.exists():
    dev.append(f"no expected list {exp_path.name}")
else:
    exp = {tuple(l.split("\t")[:2]): l.split("\t")[2] for l in exp_path.read_text().splitlines() if l.strip()}
    dev += [f"{c} {l}: {v}, the list says {exp.get((c, l), 'nothing')}" for (c, l), v in sorted(got.items()) if exp.get((c, l)) != v]
    dev += [f"{c} {l}: listed {v}, not given by this run" for (c, l), v in sorted(exp.items()) if (c, l) not in got]
for (c, l), v in sorted(got.items()):
    print(f"{c}\t{l}\t{v}")
print(f"special {label}: {len(got)} legs; VOID {void}; stale {len(stale)}; deviations {len(dev)}")
for d in dev[:20]:
    print("  " + d)
for n in sorted(not_run):
    print("  NOT RUN: " + n)
sys.exit(1 if void or dev else 0)
