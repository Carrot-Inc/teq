#!/usr/bin/env python3
"""tests/support/agent_usage.py <contract> <agent dir>: the remote agent's scripts' argument forms against the
contract (tests/gate-agent/contract.txt), as tests/gate.sh's start compares them where REMOTE_AGENT is the real agent.

A script's usage line is what it SAYS, whatever quotes wrote it: its words read as the shell reads them (shlex: a
single- or double-quoted literal, or a heredoc's line), the first that begins `usage: <script> `. Nothing is run. The
contract itself is read first: each line `<script> <usage line>` (comments and blank lines aside), every script the
gate calls (CALLED) named exactly once, none other, no usage empty. Prints nothing and exits 0 where every form is the
contract's; otherwise one line naming the first difference, exit 2:
- `gate: tests/gate-agent/contract.txt states no usage line: the agent's argument forms not compared`;
- `gate: tests/gate-agent/contract.txt: <what is wrong with it>`;
- `gate: <agent dir>/<script>'s argument form is not tests/gate-agent/contract.txt's: '<said>' against '<contract's>'`.
--self-test: each way a usage line is quoted and each way the contract is wrong, on planted files."""
import os
import shlex
import sys

CALLED = ("run.sh", "sync.sh", "get.sh", "claim.sh", "release.sh")
CONTRACT = "tests/gate-agent/contract.txt"


def said(path, script):
    """The script's usage line as it says it, or None."""
    try:
        lines = open(path, errors="replace").read().splitlines()
    except OSError:
        return None
    want = f"usage: {script} "
    i, tag = 0, None
    while i < len(lines):
        line = lines[i]
        i += 1
        if tag is not None:
            if line.strip() == tag:
                tag = None
            elif line.strip().startswith(want):
                return line.strip()
            continue
        text = line
        while True:
            try:
                lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>")
                lex.whitespace_split = True
                lex.commenters = "#"
                tokens = list(lex)
                break
            except ValueError:
                if i >= len(lines):
                    tokens = []
                    break
                text += "\n" + lines[i]
                i += 1
        for k, tok in enumerate(tokens):
            if tok.startswith(want):
                return tok
            if tok == "<<" and k + 1 < len(tokens):
                tag = tokens[k + 1].lstrip("-")
    return None


def contract_lines(path):
    """(script, usage) per line, or the first thing wrong with the contract."""
    rows, seen = [], set()
    try:
        text = open(path, errors="replace").read()
    except OSError as e:
        return None, f"unread ({e.strerror})"
    for raw in text.splitlines():
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        script, _, usage = raw.strip().partition(" ")
        usage = usage.strip()
        if script not in CALLED:
            return None, f"names {script}, which the gate does not call"
        if not usage:
            return None, f"states no usage for {script}"
        if script in seen:
            return None, f"names {script} twice"
        seen.add(script)
        rows.append((script, usage))
    if not rows:
        return None, "EMPTY"
    missing = [s for s in CALLED if s not in seen]
    if missing:
        return None, f"names no usage of {', '.join(missing)}"
    return rows, None


def compare(contract, agent):
    rows, wrong = contract_lines(contract)
    if wrong == "EMPTY":
        return "gate: tests/gate-agent/contract.txt states no usage line: the agent's argument forms not compared"
    if wrong:
        return f"gate: tests/gate-agent/contract.txt {wrong}: the agent's argument forms not compared"
    for script, usage in rows:
        got = said(os.path.join(agent, script), script)
        if got != usage:
            return f"gate: {agent}/{script}'s argument form is not tests/gate-agent/contract.txt's: '{got or 'no usage line'}' against '{usage}'"
    return None


def self_test():
    import tempfile
    wrong, n = [], 0
    good = "usage: claim.sh <task name> [agent|auto]"
    shapes = {
        "double quotes": f'echo "{good}" >&2',
        "single quotes": f"echo '{good}' >&2",
        "printf, its own line": f"printf '%s\\n' '{good}' >&2",
        "a heredoc": f"cat >&2 <<EOF\n{good}\nEOF",
        "a quoted heredoc": f"cat >&2 <<'EOF'\n{good}\nEOF",
        "continued over two lines": f'[ -n "$1" ] || {{\n  echo "{good}" >&2\n  exit 2\n}}',
    }
    with tempfile.TemporaryDirectory() as d:
        for what, body in shapes.items():
            n += 1
            p = os.path.join(d, "claim.sh")
            open(p, "w").write("#!/usr/bin/env bash\n# usage: claim.sh <a comment, never read>\n" + body + "\nexit 2\n")
            if said(p, "claim.sh") != good:
                wrong.append(f"the usage {what}: read {said(p, 'claim.sh')!r}")
        n += 1
        open(os.path.join(d, "claim.sh"), "w").write("#!/usr/bin/env bash\n# usage: claim.sh <task name> [agent|auto]\n")
        if said(os.path.join(d, "claim.sh"), "claim.sh") is not None:
            wrong.append("a usage in a comment alone was read")
        # the contract's own wrongs
        agent = os.path.join(d, "agent")
        os.makedirs(agent)
        lines = {s: f"usage: {s} <x>" for s in CALLED}
        for s, u in lines.items():
            open(os.path.join(agent, s), "w").write(f"#!/usr/bin/env bash\necho '{u}' >&2\n")
        full = "".join(f"{s} {u}\n" for s, u in lines.items())
        cases = [
            ("a whole contract", full, None),
            ("an empty contract", "", "states no usage line"),
            ("a contract of blank space", " \t\n\n", "states no usage line"),
            ("a script named twice", full + "run.sh usage: run.sh <x>\n", "names run.sh twice"),
            ("a script missing", full.replace("get.sh usage: get.sh <x>\n", ""), "names no usage of get.sh"),
            ("a script the gate does not call", full + "pool.sh usage: pool.sh\n", "names pool.sh, which the gate does not call"),
            ("a usage empty", full.replace("sync.sh usage: sync.sh <x>", "sync.sh"), "states no usage for sync.sh"),
            ("a form changed", full.replace("usage: run.sh <x>", "usage: run.sh <y>"), "run.sh's argument form is not"),
        ]
        for what, text, says in cases:
            n += 1
            c = os.path.join(d, "contract.txt")
            open(c, "w").write(text)
            got = compare(c, agent)
            if (says is None and got is not None) or (says is not None and (got is None or says not in got)):
                wrong.append(f"{what}: {got!r}")
    for w in wrong:
        print(f"FAIL agent_usage self-test: {w}")
    print(f"agent_usage self-test: {n - len(wrong)} passed, {len(wrong)} failed")
    return 1 if wrong else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--self-test"]:
        sys.exit(self_test())
    if len(sys.argv) != 3:
        print("usage: agent_usage.py <contract> <agent dir> | --self-test", file=sys.stderr)
        sys.exit(2)
    why = compare(sys.argv[1], sys.argv[2])
    if why:
        print(why)
        sys.exit(2)
    sys.exit(0)
