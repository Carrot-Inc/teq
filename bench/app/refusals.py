#!/usr/bin/env python3
"""bench/app/refusals.py: a build's refusals against an expected-refusals list, for the gate's app-export line
(bench/app/export-identity.sh, APP_EXPECTED_REFUSALS). The list is not in the tree: it names what an application's
build reaches, and is written from that build's own account by `write`.

  refusals.py count <list>                              the number of refusals the list holds (0: an empty list)
  refusals.py check <list> <diagnostics> <exit> [--root <dir>]
                                                        a build's account, which ended with <exit>, against the list
  refusals.py write <diagnostics> <note> [--root <dir>]  the list of an account's refusals, each with the note
  refusals.py --self-test

THE ACCOUNT is the compiler's own, never its printed text: the file `teq ... --diagnostics <file>` writes, one JSON
record a line: each diagnostic shown (`severity`, `file`, `line`, `col`, the whole `message`), then the run's outcome
(`{"severity": "outcome", "errors": <n>, ...}`). A REFUSAL is an error record: its place `<file>:<line>:<col>` (the file
as teq names it, whole: a space, a tab or any character in it; `-` for an error of no place), its member the message's
suffix `(in the body of <member>)` or `(needed by <member>)` (`-` for none), its message the rest. The checkout's root
(--root) and the home directory read as `<root>` and `<home>`, so a list written on one machine reads on another.

THE LIST: a line per refusal, four fields separated by tabs: `<place>`, `<member>`, `<message>`, `<note>`, each field's
backslashes, tabs and line ends written `\\\\`, `\\t` and `\\n`; `#` comments and blank lines aside. A line given twice,
a field missing or empty refuses the list whole (exit 2), by line.

`check` accounts for the WHOLE account or fails, by name: the build ended with teq's exit for an error (1); every line
is a record; there is exactly one outcome record, the last, and its count of errors is the number of error records,
neither more nor fewer; a record of another severity than error, warning, info or outcome is named. Then the
refusals must be the list's, each once, no more and no fewer: exit 0 and one line, `<k> members, <n> errors: <member>
(<n>), ...; <note>` (each note once). Anything else exits 1, naming it. An account that is missing or empty (the
compiler never started, or wrote nothing: export-build.mjs removes the file before it starts teq) is never a refusal."""
import json
import os
import re
import sys

SUFFIX = re.compile(r"^(.*?) ?\((in the body of|needed by) ([^()]+)\)$", re.S)
KNOWN = {"error", "warning", "info", "outcome"}


def normal(text, root):
    if root:
        text = text.replace(root.rstrip("/") + "/", "<root>/")
    home = os.path.expanduser("~")
    if home and home != "/":
        text = text.replace(home.rstrip("/") + "/", "<home>/")
    return text


def account(text, root=None):
    """(refusals [(place, member, message)], outcome errors or None, problems [why]): the account read whole."""
    out, problems, outcome = [], [], None
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if not lines:
        problems.append("the account is empty: the compiler wrote no record")
    for n, line in enumerate(lines, 1):
        try:
            r = json.loads(line)
        except ValueError:
            problems.append(f"line {n} of the account is no record: {line[:80]!r}")
            continue
        if not isinstance(r, dict) or r.get("severity") not in KNOWN:
            problems.append(f"line {n} of the account is a record of no known severity: {line[:80]!r}")
            continue
        if outcome is not None:
            problems.append(f"line {n} of the account follows the outcome record")
        if r["severity"] == "outcome":
            if not isinstance(r.get("errors"), int):
                problems.append(f"the outcome record (line {n}) holds no count of errors")
            outcome = r.get("errors") if isinstance(r.get("errors"), int) else -1
            continue
        if r["severity"] != "error":
            continue
        message = r.get("message")
        if not isinstance(message, str) or not message:
            problems.append(f"the error record of line {n} holds no message")
            continue
        file, line_no, col = r.get("file"), r.get("line"), r.get("col")
        place = f"{file}:{line_no}:{col}" if isinstance(file, str) and isinstance(line_no, int) and isinstance(col, int) else "-"
        member = "-"
        m = SUFFIX.match(message)
        if m:
            message, member = m.group(1), f"{m.group(2)} {m.group(3)}"
        out.append((normal(place, root), member, normal(message, root)))
    if outcome is None and lines:
        problems.append("the account holds no outcome record: the compiler's own count of its errors is missing")
    elif outcome is not None and outcome >= 0 and outcome != len(out):
        problems.append(f"the compiler counts {outcome} errors and its account holds {len(out)} error records")
    return out, outcome, problems


def escape(field):
    return field.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def unescape(field):
    return re.sub(r"\\(\\|n|t)", lambda m: {"\\": "\\", "n": "\n", "t": "\t"}[m.group(1)], field)


def read_list(path):
    """{(place, member, message): note}, or (None, why)."""
    listed, seen = {}, {}
    try:
        text = open(path, encoding="utf-8").read()
    except OSError as e:
        return None, f"{path}: cannot be read ({e.strerror})"
    for n, raw in enumerate(text.splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        fields = raw.split("\t")
        if len(fields) != 4 or not all(f.strip() for f in fields):
            return None, f"{path}:{n}: not `<place>\\t<member>\\t<message>\\t<note>`, each field given: the list refused whole"
        place, member, message, note = (unescape(f) for f in fields)
        key = (place, member, message)
        if key in seen:
            return None, f"{path}:{n}: the refusal of line {seen[key]} again: the list refused whole"
        seen[key] = n
        listed[key] = note
    return listed, None


def label(member):
    """The member's name alone: `in the body of a.B.f` and `needed by a.B.f` are a.B.f."""
    if member == "-":
        return "(no member)"
    for kind in ("in the body of ", "needed by "):
        if member.startswith(kind):
            return member[len(kind):]
    return member


def check(listed, text, code, root):
    if code != 1:
        return False, f"the build ended with {code}, not teq's exit for an error (1): no reading of refusals"
    got, outcome, problems = account(text, root)
    if problems:
        return False, "the account cannot be read whole: " + "; ".join(problems)
    if not got:
        return False, "the build failed (exit 1) and its account holds no error"
    seen, twice = set(), []
    for r in got:
        if r in seen:
            twice.append(r)
        seen.add(r)
    show = lambda r: f"{r[0]}: {r[2].splitlines()[0] if r[2] else ''}" + (f" ({r[1]})" if r[1] != "-" else "")
    extra = [r for r in got if r not in listed]
    missing = [r for r in listed if r not in seen]
    if extra or missing or twice:
        why = [f"not listed: {show(r)}" for r in extra] + [f"listed, not refused: {show(r)}" for r in missing] + \
              [f"refused twice: {show(r)}" for r in twice]
        return False, "; ".join(why)
    members = {}
    for r in got:
        members[label(r[1])] = members.get(label(r[1]), 0) + 1
    notes = []
    for r in got:
        if listed[r] not in notes:
            notes.append(listed[r])
    each = ", ".join(f"{m} ({n})" for m, n in sorted(members.items()))
    return True, f"{len(members)} members, {len(got)} errors: {each}; {'; '.join(notes)}"


def write(text, note, root):
    got, outcome, problems = account(text, root)
    if problems:
        return None, "the account cannot be read whole: " + "; ".join(problems)
    out = ["# Written by bench/app/refusals.py write from a build's own account (--diagnostics): one refusal a line,",
           "# <place>\\t<member>\\t<message>\\t<note>, each field's backslashes, tabs and line ends escaped."]
    seen = set()
    for r in got:
        if r in seen:
            continue
        seen.add(r)
        out.append("\t".join(escape(f) for f in (r[0], r[1], r[2], note)))
    return "\n".join(out) + "\n", None


def records(*errors, count=None, extra=()):
    """A planted account: the error records given as (file, line, col, message), then an outcome."""
    lines = [json.dumps({"severity": "error", "file": f, "line": l, "col": c, "message": m, "shown": ""}) for f, l, c, m in errors]
    lines += list(extra)
    lines.append(json.dumps({"severity": "outcome", "ok": False, "errors": len(errors) if count is None else count}))
    return "\n".join(lines) + "\n"


def self_test():
    import tempfile
    base = [("lib-a_3-1.0.jar!a/src/A.scala", 10, 5, "Found:    (x : X)\nRequired: Y (in the body of a.A.f)"),
            ("lib-b_3-2.0.jar!b/src/B.scala", 20, 3, "there is no parameter named n (in the body of b.B.g)"),
            ("lib-b_3-2.0.jar!b/src/B.scala", 24, 7, "there is no parameter named n (in the body of b.B.g)"),
            ("lib-b_3-2.0.jar!b/src/B.scala", 30, 1, "not supported yet: value V of W (needed by b.B.h)")]
    warning = json.dumps({"severity": "warning", "file": "A.scala", "line": 1, "col": 1, "message": "unused"})
    wrong, red, green = [], 0, 0
    with tempfile.TemporaryDirectory() as d:
        lst = os.path.join(d, "list")
        written, why = write(records(*base, extra=[warning]), "ends with the plant's R2", None)
        if written is None:
            wrong.append(f"write: {why}")
            written = ""
        open(lst, "w").write(written)
        listed, why = read_list(lst)
        listed = listed or {}
        cases = []
        def case(what, text, code, ok_wanted, says):
            ok, said = check(listed, text, code, None)
            cases.append((what, ok == ok_wanted and says in said, ok_wanted, said))
        case("an account refused exactly as listed", records(*base, extra=[warning]), 1, True,
             "3 members, 4 errors: a.A.f (1), b.B.g (2), b.B.h (1); ends with the plant's R2")
        for name in ("Bad Name.scala", "Bad\tName.scala", "Bad\u00a0Name.scala"):
            case(f"an error in {name!r} beside the listed ones", records(*base, (name, 1, 1, "Not found: x")), 1, False,
                 f"not listed: {name}:1:1: Not found: x")
        case("one refusal more", records(*base, ("lib-c_3-1.0.jar!c/C.scala", 1, 1, "too many type arguments (in the body of c.C.k)")), 1, False,
             "not listed: lib-c_3-1.0.jar!c/C.scala:1:1: too many type arguments (in the body of c.C.k)")
        case("one refusal less", records(*base[:3]), 1, False, "listed, not refused: lib-b_3-2.0.jar!b/src/B.scala:30:1")
        case("another message at a listed place", records(base[0][:3] + ("Found:    (x : X)\nRequired: Z (in the body of a.A.f)",), *base[1:]), 1, False,
             "not listed: lib-a_3-1.0.jar!a/src/A.scala:10:5")
        case("a count that disagrees", records(*base, count=5), 1, False, "the compiler counts 5 errors and its account holds 4 error records")
        case("no outcome record", records(*base).rsplit("\n", 2)[0] + "\n", 1, False, "holds no outcome record")
        case("a line that is no record", records(*base, extra=["lib-x.jar!x.scala:1:1: error: printed, not recorded"]), 1, False, "is no record")
        case("a record of no known severity", records(*base, extra=[json.dumps({"severity": "fatal", "message": "x"})]), 1, False, "no known severity")
        case("an empty account (the compiler never started)", "", 1, False, "the account is empty")
        case("another exit (a panic's)", records(*base), 101, False, "the build ended with 101")
        case("a timeout or a signal (export-build.mjs's 125)", records(*base), 125, False, "the build ended with 125")
        rooted = [(f.replace("lib-a_3-1.0.jar!", "/elsewhere/checkout/"), l, c, m) for f, l, c, m in base]
        again_text, _ = write(records(*rooted), "n", "/elsewhere/checkout")
        open(lst, "w").write(again_text or "")
        again, _ = read_list(lst)
        here = [(f.replace("lib-a_3-1.0.jar!", "/here/tree/"), l, c, m) for f, l, c, m in base]
        ok, said = check(again or {}, records(*here), 1, "/here/tree")
        cases.append(("the same refusals under another root", ok, True, said))
        tabbed, _ = write(records(("Bad\tName.scala", 1, 1, "x\ty")), "n", None)
        open(lst, "w").write(tabbed or "")
        tab_list, _ = read_list(lst)
        ok, said = check(tab_list or {}, records(("Bad\tName.scala", 1, 1, "x\ty")), 1, None)
        cases.append(("a tab in a file name and a message, written and read back", ok, True, said))
        for what, ok, want, said in cases:
            if want:
                green += 1
            else:
                red += 1
            if not ok:
                wrong.append(f"{what}: {said}")
        lines = written.splitlines()
        for what, text, says in [
            ("a line given twice", written + lines[2] + "\n", "again: the list refused whole"),
            ("a field missing", written + "x.scala:1:1\t-\tmessage\n", "not `<place>"),
            ("a note empty", written + "x.scala:1:1\t-\tmessage\t \n", "not `<place>"),
        ]:
            red += 1
            open(lst, "w").write(text)
            got, why = read_list(lst)
            if got is not None or says not in (why or ""):
                wrong.append(f"{what}: {why}")
        green += 1
        open(lst, "w").write("# nothing listed\n\n")
        got, why = read_list(lst)
        if got != {}:
            wrong.append(f"an empty list: {got} {why}")
    for w in wrong:
        print(f"FAIL refusals self-test: {w}")
    print(f"refusals self-test: {len(wrong)} failed; plants: red {red}, green {green}")
    return 1 if wrong else 0


def main(argv):
    root = None
    if "--root" in argv:
        k = argv.index("--root")
        root = argv[k + 1]
        argv = argv[:k] + argv[k + 2:]
    if argv == ["--self-test"]:
        return self_test()
    if len(argv) == 2 and argv[0] == "count":
        listed, why = read_list(argv[1])
        if listed is None:
            print(why)
            return 2
        print(len(listed))
        return 0
    if len(argv) == 4 and argv[0] == "check":
        listed, why = read_list(argv[1])
        if listed is None:
            print(why)
            return 2
        try:
            text = open(argv[2], encoding="utf-8", errors="replace").read()
        except OSError as e:
            print(f"the build's account {argv[2]} cannot be read ({e.strerror}): the compiler wrote none")
            return 1
        ok, said = check(listed, text, int(argv[3]) if argv[3].lstrip("-").isdigit() else argv[3], root)
        print(said)
        return 0 if ok else 1
    if len(argv) == 3 and argv[0] == "write":
        text, why = write(open(argv[1], encoding="utf-8", errors="replace").read(), argv[2], root)
        if text is None:
            print(why, file=sys.stderr)
            return 1
        sys.stdout.write(text)
        return 0
    print("usage: refusals.py count <list> | check <list> <diagnostics> <exit> [--root <dir>] | write <diagnostics> <note> [--root <dir>] | --self-test", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
