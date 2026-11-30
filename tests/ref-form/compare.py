"""Judge the collected cells independently of compiler worker order."""
from collections import Counter
from dataclasses import dataclass
import hashlib
import re
from pathlib import Path

from trees import Invalid, Trees, show


@dataclass(frozen=True)
class Record:
    case: str
    cell: str
    side: str
    dump: str = ""
    error: str = ""
    compiler_failure: str = ""
    status: int = 0


PENDING = Path("tests/pending/ref-form.txt")
# The three kinds a difference of written form is computed as (`kind`); any other difference is 4, with the note
# its line was written with, or the compiler's failure.
KINDS = {1: "identifier with elidable prefix written as selection", 2: "written selection hops collapsed",
         3: "class-qualified this written as THIS"}
STRUCTURAL = "structural difference"
DIGEST = re.compile(r"(.+?) \[scalac ([0-9a-f]{8}) teq ([0-9a-f]{8})\]")


def pending_cells():
    rows = {}
    for line in PENDING.read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        case, cell, entry = line.split("\t")
        m = DIGEST.fullmatch(entry)
        if (case, cell) in rows or not m or not m[1].startswith(("1 ", "2 ", "3 ", "4 ")):
            raise Invalid(f"malformed pending entry {line!r}")
        rows[case, cell] = m.groups()
    return rows


def package_path(node):
    """A package reference's dotted name, written as TERMREFpkg or as selections from it or from _root_."""
    if isinstance(node, tuple) and node[0] == "TERMREFpkg":
        return node[1].removeprefix("_root_").removeprefix(".")
    if isinstance(node, tuple) and node[0] in ("SELECT", "TERMREF") and len(node) == 3:
        inner = package_path(node[1])
        if inner is not None:
            return f"{inner}.{node[2]}" if inner else node[2]
    return None


def kinds(teq, scalac):
    """The kinds of every place two renderings differ: 1 where this compiler selects what scalac writes as an
    identifier's path, 2 where it writes as one path what scalac selects, 3 where it writes THIS for scalac's
    QUALTHIS, 4 for anything else."""
    if teq == scalac:
        return set()
    if not (isinstance(teq, tuple) and isinstance(scalac, tuple)):
        return {4}
    t, s = teq[0], scalac[0]
    if t in ("SELECT", "SELECTin") and s == "TERMREF" and teq[-1] == scalac[-1]:
        return {1} | kinds(teq[1], scalac[1])
    if t == "TERMREF" and s == "SELECT" and teq[-1] == scalac[-1]:
        return {2} | kinds(teq[1], scalac[1])
    if t == "TERMREFpkg" and package_path(scalac) == package_path(teq) and package_path(teq) is not None:
        return {2}
    if t == "THIS" and s == "QUALTHIS" and scalac[1][:2] == ("IDENTtpt", teq[1]):
        return {3}
    if t != s or len(teq) != len(scalac):
        return {4}
    return set().union(*(kinds(a, b) for a, b in zip(teq[1:], scalac[1:])))


def computed_kind(teq, scalac, note):
    """A difference's kind from its two renderings: one of KINDS where every place is of it, else 4 with `note`."""
    found = kinds(teq, scalac)
    if len(found) == 1 and (k := found.pop()) in KINDS:
        return f"{k} {KINDS[k]}"
    return "4 " + note


def judge(corpus, records, pending, byte_results, clients, *, verbose=True, update=False, relist=frozenset()):
    modes = {(c.name, cell): c.read for c in corpus for cell in c.cells}
    expected = {(*key, side) for key in modes for side in ("teq", "scalac")}
    observed, values, failures = set(), {}, {}
    invalid = []
    no_oracle = set()
    cache = {}
    for r in records:
        key = (r.case, r.cell, r.side)
        try:
            if key not in expected:
                raise Invalid(f"unknown cell {key}")
            if key in observed:
                raise Invalid(f"duplicate record {key}")
            observed.add(key)
            if type(r.status) is not int or r.status:
                problem = "timeout" if r.status == 124 else f"exit {r.status}"
                raise Invalid(f"trees {problem} {r.error}".rstrip())
            if r.error:
                raise Invalid(r.error)
            if r.compiler_failure and r.side == "teq":
                failures[key] = r.compiler_failure
            else:
                tree_key = (r.side, r.dump)
                if tree_key not in cache:
                    cache[tree_key] = Trees(r.dump, r.side)
                values[key] = cache[tree_key].read(r.cell, modes[r.case, r.cell])
        except Invalid as exc:
            invalid.append(f"{key}: {exc}")
            if key in expected and r.side == "scalac":
                no_oracle.add(key[:2])
    for key in sorted(expected - observed):
        invalid.append(f"missing record {key}")
        if key[2] == "scalac":
            no_oracle.add(key[:2])

    counts = Counter()
    board = []
    unexpected = []
    replacements = {}

    def check_difference(key, observed, rendering, teq_rendering, reason):
        """A listed line binds the observed difference: its kind computed from the two renderings (a 4's note
        is its line's own words), scalac's rendering and this compiler's, each by its digest."""
        entry = pending.get(key)
        if entry is None:
            unexpected.append(f"{key}: {reason or 'unlisted difference'}")
            return
        digest = hashlib.sha256(rendering.encode()).hexdigest()[:8]
        teq_digest = hashlib.sha256(teq_rendering.encode()).hexdigest()[:8]
        noted = observed == "4 " + STRUCTURAL and entry[0].startswith("4 ")
        if key in relist:
            replacements[key] = f"{entry[0] if noted else observed} [scalac {digest} teq {teq_digest}]"
        elif digest != entry[1]:
            unexpected.append(f"{key}: scalac rendering changed ({entry[1]} -> {digest})")
        elif entry[0] != observed and not noted:
            unexpected.append(f"{key}: {reason or f'listed as {entry[0]!r}, observed {observed!r}'}")
        elif teq_digest != entry[2]:
            unexpected.append(f"{key}: this compiler's rendering changed ({entry[2]} -> {teq_digest}): "
                              f"{teq_rendering[:300]}")

    for key in modes:
        target, oracle = (*key, "teq"), (*key, "scalac")
        if oracle not in values or (target not in values and target not in failures):
            continue
        reason = failures.get(target)
        differs = reason is not None or values[target] != values[oracle]
        result = "different" if differs else "same"
        counts[result] += 1
        if verbose:
            print(" | ".join(("structure", *key, reason or show(values[target]), show(values[oracle]), result)))
        listed = pending.get(key, ("",))[0]
        if differs:
            observed = "4 " + reason if reason else computed_kind(values[target], values[oracle], STRUCTURAL)
            check_difference(key, observed, show(values[oracle]), reason or show(values[target]), reason)
        elif listed:
            unexpected.append(f"{key}: listed cell now agrees")
        board.append(("/".join(key), "fail" if differs else "pass", (listed or observed) if differs else ""))

    client_keys = {("client", name) for name in ("macro", "ordinary")}
    if pending.keys() - (modes.keys() | client_keys):
        invalid.append("unknown pending cell")
    omitted = 0
    if clients is None:
        omitted = 3
        if verbose:
            print("client: NOT RUN")
    else:
        for name in ("control", "macro", "ordinary"):
            verdict, message = clients[name]
            if verbose:
                print(f"client {name}: {verdict} {message}".rstrip())
            key = ("client", name)
            if verdict == "invalid" or (name == "control" and verdict != "pass"):
                invalid.append(f"client {name}: {message}")
            elif verdict == "fail":
                check_difference(key, "4 " + message, clients["control"][1], message, message)
            elif verdict == "pass" and key in pending:
                unexpected.append(f"client {name}: listed cell now agrees")
            board.append((f"client/{name}", verdict, message))

    byte_count = 0
    products = 0
    names = [name for name, _, _ in byte_results]
    if len(set(names)) != len(names) or set(names) != {c.name for c in corpus} | {"client"}:
        invalid.append("missing, duplicate or unknown product-byte record")
    for name, count, error in byte_results:
        if error:
            unexpected.append(f"product bytes {name}: {error}")
        else:
            byte_count += 1
            products += count
        board.append((f"{name}/bytes", "fail" if error else "pass", error))
    if missing := relist - replacements.keys():
        invalid.append(f"cannot re-list a cell without a listed difference: {min(missing)}")
    if relist and not invalid:
        lines = PENDING.read_text().splitlines()
        for i, line in enumerate(lines):
            if line and not line.startswith("#"):
                case, cell, _ = line.split("\t")
                if (case, cell) in replacements:
                    lines[i] = f"{case}\t{cell}\t{replacements[case, cell]}"
                    print("re-listed", lines[i])
        PENDING.write_text("\n".join(lines) + "\n")
    if verbose:
        for msg in invalid:
            print("INVALID", msg)
        for msg in unexpected:
            print("FAIL", msg)
        print(f"product bytes: {byte_count}/{len(byte_results)} identical product sets ({products} files)")
    if update and not (invalid or unexpected or omitted):
        with Path("tests/board/suites/ref-form.tsv").open("w") as f:
            print("# test\tverdict\tthe other ways\tthe first line of the difference", file=f)
            for name, verdict, message in sorted(board):
                print(name, verdict, "-", message.splitlines()[0] if message else "", sep="\t", file=f)
    if verbose:
        print(f"ref-form: structure {counts['same']} same, {counts['different']} different, "
              f"{len(no_oracle)} no oracle; bytes {byte_count}/{len(byte_results)}; "
              f"client {3-omitted} run, {omitted} not run; {len(unexpected)} unexpected, {len(invalid)} invalid")
    return 2 if invalid else int(bool(unexpected))
