"""Compare clients by exact JVM method keys and indexed member operands.

In known.tsv, scalac compares the clients of a scalac producer. teq changes the teq client's
producer too. over-teq compares both clients of that same teq producer. A producer row is
a physical field or method (including its flags); a refused producer has no oracle client.
"""
import gzip
import hashlib
import json
import subprocess
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from product_cache import ProductCache

from capture import CELL_SECONDS, build, located
from fixtures import HERE, NAMED, CROSS_PRODUCTS, prepare
from audit import annotate, verdicts
from profile_members import FAMILIES, FAMILY_HEADER, Families, Profile, summarize, table_lines
from comparison import compare, judge_known, method_map, tsv
from resolve import Resolver
from observe import RECORD, HANDLE, OP, Libraries, Scope, binary_methods, head, json_text, judgment, modules_of, pack_method, producer_rows, unpack_method


KNOWN_HEADER = "fixture\tproduct\tmethod\tindices\tdifference\tscalac\tteq\tfamily\trows\toracle sha256"


NO_CROSS_ORACLE = frozenset()


def read_record(path, cases):
    with gzip.open(path, "rb") as compressed:
        header, *body = compressed.readlines()
    meta = json.loads(header)
    records = defaultdict(list)
    declarations = {}
    seen = set()
    opcodes = set(OP.values()) - {"invokedynamic"} | {"invokedynamic/" + op for op in HANDLE if op}
    modules = {n: modules_of(p) for n, p in cases.items()}
    for line in body:
        row = json.loads(line)
        if row["fixture"] not in cases:
            raise ValueError(f"unknown oracle fixture {row['fixture']}")
        if "declarations" in row:
            name = row["fixture"]
            tables = row["declarations"]
            keys = {"families.tsv", "over-teq.tsv"} if name in CROSS_PRODUCTS else {"families.tsv"}
            if (name in declarations or set(row) != {"fixture", "declarations"} or
                    not isinstance(tables, dict) or set(tables) != keys or
                    any(not isinstance(lines, list) or not all(isinstance(v, str) and v and "\n" not in v
                        for v in lines) or lines != sorted(set(lines)) for lines in tables.values())):
                raise ValueError(f"{name}: malformed or duplicate declaration record")
            declarations[name] = tables
            continue
        kinds = set(row) & {"method", "refused", "producer", "empty", "whole_refused", "producer_refused"}
        if len(kinds) != 1:
            raise ValueError(f"malformed oracle record {row}")
        kind, = kinds
        payload = {"fixture", kind} | ({"over"} if "over" in row else set())
        if kind == "method":
            payload.update(("upstream", "libraries"))
        elif kind == "refused":
            payload.add("diagnostic")
        if set(row) != payload:
            raise ValueError(f"malformed oracle {kind} record in {row['fixture']}")
        if "over" in row and (row["over"] != "teq" or row["fixture"] not in CROSS_PRODUCTS):
            raise ValueError(f"unknown oracle product {row}")
        key = row["fixture"], row.get("over", "scalac"), kind, tuple(row["method"]) if kind == "method" else ()
        if key in seen:
            raise ValueError(f"duplicate record {key}")
        seen.add(key)
        if kind == "method":
            if len(key[3]) != 3 or not all(isinstance(v, str) and v for v in key[3]):
                raise ValueError(f"malformed method key {key}")
            packed = row.copy()
            unpack_method(row)
            for op in row["refs"]:
                if (len(op) != 6 or not all(isinstance(v, str) and v for v in (*op[:4], op[5]))
                        or (type(op[4]) is not bool and op[4] is not None) or op[0] not in opcodes):
                    raise ValueError(f"malformed reference in {key}: {op}")
            canonical = row.copy()
            pack_method(canonical)
            if canonical != packed:
                raise ValueError(f"{key}: indexed references differ from their upstream and library columns")
        if kind == "producer":
            ids = set()
            for owner, tag, member, desc, flags in row[kind]:
                k = owner, tag, member, desc
                if k in ids or tag not in {"field", "method"} or type(flags) is not int:
                    raise ValueError(f"malformed or duplicate producer declaration {k}")
                ids.add(k)
        if kind == "refused" and row[kind] not in modules[row["fixture"]]:
            raise ValueError(f"unknown refused module {row[kind]}")
        if kind == "producer_refused" and "failed" in row[kind]:
            if not row[kind]["kind"] or not row[kind]["failed"]:
                raise ValueError(f"malformed producer failure {key}")
        elif kind in {"refused", "whole_refused", "producer_refused"}:
            d = row["whole_refused"] if kind == "whole_refused" else row.get("producer_refused", row)["diagnostic"]
            if d["severity"] != "error" or not d["message"] or not all(isinstance(v, str) for v in d["message"]):
                raise ValueError(f"malformed oracle diagnostic {key}")
            if kind != "producer_refused" and not located(d):
                raise ValueError(f"unlocated scalac refusal {key}")
            judgment(d)
        records[row["fixture"]].append(row)
    if set(records) != set(cases):
        raise ValueError(f"missing fixture or unexpected fixture: {sorted(set(records) ^ set(cases))}")
    for name, rows in records.items():
        for side in (("scalac", "teq") if name in CROSS_PRODUCTS else ("scalac",)):
            part = [r for r in rows if r.get("over", "scalac") == side]
            states = {k for r in part for k in ("method", "empty", "refused", "producer_refused") if k in r}
            if len(states) != 1 or any("empty" in r and r["empty"] is not True for r in part):
                raise ValueError(f"{name}/{side}: missing or conflicting oracle result")
            if ("producer_refused" in states) != ((name, side) in NO_CROSS_ORACLE):
                raise ValueError(f"{name}/{side}: no-oracle roster differs")
            with_producer = name in CROSS_PRODUCTS and not states.intersection({"refused", "producer_refused"})
            if with_producer and not any("producer" in r for r in part):
                raise ValueError(f"{name}/{side}: missing producer record")
    if meta.pop("records") != hashlib.sha256(b"".join(body)).hexdigest():
        raise ValueError("corrupt scalac record")
    if set(declarations) != set(cases):
        raise ValueError(f"missing declaration record: {sorted(cases.keys() - declarations.keys())}")
    if meta != head(cases):
        raise ValueError("scalac record belongs to another format, compiler, generator or fixture source")
    return records, declarations


def oracle_digests(records):
    @cache
    def inventory(name, over):
        rows = [r for r in records[name] if r.get("over", "scalac") == over and "whole_refused" not in r]
        methods = {tuple(r["method"]): r for r in rows if "method" in r}
        producers = {(owner, kind, member, desc): flags for r in rows for owner, kind, member, desc, flags
                     in r.get("producer", [])}
        return methods, producers, [r for r in rows if "producer" not in r]

    @cache
    def digest(name, product, method, index, kind):
        over = "teq" if product == "over-teq" else "scalac"
        methods, producers, result = inventory(name, over)
        if kind == "producer":
            owner, member, desc = method
            record = producers.get((owner, index, member, desc))
        elif method:
            record = methods.get(method)
        else:
            # A refusal or compiler failure replaces the entire module comparison.
            record = result
        return hashlib.sha256(json_text(record).encode()).hexdigest()

    def for_line(fields):
        name, product, method, index, kind = fields[:5]
        return digest(name, product, tuple(json.loads(method)), index if kind == "producer" else "", kind)
    return for_line


def bind_oracle(lines, records):
    digest = oracle_digests(records)
    return {line + "\t" + digest(line.split("\t", 5)) for line in lines}


def read_known(path, records):
    saved = table_lines(path, KNOWN_HEADER)
    oracle_digest = oracle_digests(records)
    methods = {}
    locations = set()
    kinds = {"missing", "extra", "overload", "member", "owner", "opcode", "order",
             "method not paired", "producer", "refusal", "compiler failure"}
    family_counts = Counter()
    for line in saved:
        fields = line.split("\t")
        name, product, method, indices, kind, before, after, family, rows, digest = fields
        if name not in records or product not in {"producer", "scalac", "teq", "over-teq"}:
            raise ValueError(f"unknown cell in known.tsv: {line}")
        if family not in FAMILIES or kind not in kinds:
            raise ValueError(f"malformed known difference {line}")
        if oracle_digest(fields) != digest:
            raise ValueError(f"known cell oracle digest differs: {name}/{product}/{method}/{indices}")
        family_counts[family] += 1
        m = tuple(json.loads(method))
        left, right = json.loads(before), json.loads(after)
        location = name, product, m, indices, kind == "producer" and left is None
        if location in locations:
            raise ValueError(f"duplicate known cell {location}")
        locations.add(location)
        if kind in {"refusal", "compiler failure", "producer"}:
            continue
        over = "teq" if product == "over-teq" else "scalac"
        pair = name, over
        if pair not in methods:
            methods[pair] = method_map(r for r in records[name] if r.get("over", "scalac") == over)
        inventory = methods[pair]
        if kind == "method not paired":
            if indices != "-" or (left is None) == (right is None) or inventory.get(m) != left:
                raise ValueError(f"unknown unpaired method {location}")
        else:
            i, j = indices.split("/")
            if m not in inventory or (j == "-") != (right is None) or (i == "-") != (left is None):
                raise ValueError(f"unknown operand cell {location}")
            if i != "-" and (not i.isdecimal() or int(i) >= len(inventory[m]) or inventory[m][int(i)] != left):
                raise ValueError(f"operand differs from the oracle at {location}")
            if j != "-" and not j.isdecimal():
                raise ValueError(f"malformed operand index {location}")
    declared = Counter({f: int(d) for f, _, d in
                        (line.split("\t") for line in table_lines(path.with_name("families.tsv"), FAMILY_HEADER))})
    if family_counts != +declared:
        raise ValueError("known differences by family differ from families.tsv")
    return saved


def client_case(item, work, library, libraries, cache):
    records = cache.records
    name, path = item
    profile = Profile(name)
    product = work / "products" / name
    durations = []

    def compile_cell(module, dest, parents, product_kind):
        start = time.monotonic()
        result = build(module, path, dest, parents, library)
        durations.append((time.monotonic() - start, f"{name}/{product_kind}/{module}"))
        if not result or "failed" not in result:
            profile.slowest_answer = max(profile.slowest_answer, durations[-1])
        return result

    case = work / name
    case.mkdir()
    path, modules = prepare(path, case)
    cross_product = case / "cross-products"

    def compile_producer(module, parents):
        parent = case / "teq" / module
        error = compile_cell(module, parent, parents, "teq")
        if not error:
            parents.append(parent)
        if name in CROSS_PRODUCTS and (error or module == modules[-2]):
            cache.prepare_cross(name, path, modules[-1], case, parents, error, libraries, cross_product)
        return error

    want = [r for r in records[name] if "over" not in r]
    cross = [r for r in records[name] if r.get("over") == "teq"]
    refused = next((r["refused"] for r in want if "refused" in r), None)
    lines, counts = set(), Counter()
    if refused:
        diagnostic = next(r["diagnostic"] for r in want if "refused" in r)
        print(f"{name}/{refused}: scalac {diagnostic['id'] or '(no code)'} "
              f"{diagnostic['file']}:{diagnostic['line']}:{diagnostic['column']}", flush=True)
    if refused in modules[:-1]:
        parents = []
        for module in modules[:modules.index(refused) + 1]:
            error = compile_producer(module, parents)
            if error:
                break
        outcome = [error] if error else [{"built": True}]
        diffs, stats = compare(want, outcome)
        lines.update(profile.comparison("producer", want, outcome, diffs, None))
        right_times = durations[-1:] if not diffs else []
        counts.update({k: v for k, v in stats.items() if k == "compiler failure"})
        counts["producer refused"] += 1
        counts["producer refused alike" if stats["refused alike"] else "producer refusal differs"] += 1
        if not error:
            # A teq producer can build even when scalac rejects it. Its client still has a pool to check.
            for module in modules[modules.index(refused) + 1:]:
                dest = case / "teq" / module
                error = (compile_cell(module, dest, parents, "teq") if module == modules[-1]
                         else compile_producer(module, parents))
                if error:
                    if "failed" in error:
                        diff = ([], module, "compiler failure", "resolution client", error["kind"])
                        lines.add(tsv(name, "teq", diff) + "\tunplaced")
                        profile.add("unplaced", True, "compiler failure")
                    break
                if module == modules[-1]:
                    scope = Scope(parents, dest, libraries)
                    families = Families(scope, parents, product / "families.tsv")
                    profile.pool("teq", "teq", families.resolver, families, [], binary_methods(scope), [])
        return lines, counts, right_times, profile
    right_times = []
    refs = [ref for row in [*want, *cross] for ref in row.get("refs", [])]
    for side in (("scalac", "teq") if name in CROSS_PRODUCTS else ("scalac",)):
        parents = []
        error = None
        if side == "scalac":
            parents = [product / module for module in modules[:-1]]
        else:
            for module in modules[:-1]:
                error = compile_producer(module, parents)
                if error:
                    break
        dest = work / "products" / name / "client" if side == "scalac" else case / side / modules[-1]
        if not error:
            error = compile_cell(modules[-1], dest, parents, side)
        scope = Scope(parents, dest, libraries)
        got = [error] if error else binary_methods(scope) or [{"empty": True}]
        diffs, stats = compare(want, got)
        if side == "scalac":
            control = Scope(parents, product / "oracle", libraries)
            primary = profile.control(control, parents, want, product / "families.tsv")
        equal_before = profile.equal
        lines.update(profile.comparison(side, want, got, diffs, primary))
        if side == "scalac":
            if not refused:
                profile.pool("scalac", side, primary.resolver, primary, want, got, diffs)
            if not error:
                profile.pool("teq", side, Resolver(scope, parents), primary, want, got, diffs)
        if profile.equal > equal_before:
            right_times.extend(durations[-1:])
        refs.extend(ref for row in got for ref in row.get("refs", []))
        if side == "scalac":
            counts.update(stats)
            scalac_scope = scope
        if name in CROSS_PRODUCTS:
            (case / f"{side}.json").write_text(json_text(got))
        if side == "teq":
            no_oracle = any("producer_refused" in r for r in cross)
            if no_oracle:
                # No scalac client was compiled against a producer that teq failed to build.
                profile.no_oracle += 1
            else:
                cross_diffs, _ = compare(cross, got)
            if error and error.get("failed", error.get("refused")) in modules[:-1]:
                if not no_oracle:
                    lines.update(profile.comparison("over-teq", cross, got, cross_diffs, None))
                continue
            cross_control = Scope(parents, cross_product / "oracle-teq", libraries)
            secondary = profile.control(cross_control, parents, cross, cross_product / "over-teq.tsv")
            if not no_oracle:
                equal_before = profile.equal
                lines.update(profile.comparison("over-teq", cross, got, cross_diffs, secondary))
                if profile.equal > equal_before:
                    right_times.extend(durations[-1:])
                if not any("refused" in r for r in cross):
                    profile.pool("scalac", side, secondary.resolver, secondary, cross, got, cross_diffs)
            if not error:
                profile.pool("teq", side, Resolver(scope, parents), secondary, [] if no_oracle else cross, got,
                             [] if no_oracle else cross_diffs)
            used = scalac_scope.producer_owners(refs) | scope.producer_owners(refs)
            scalac_rows = next((r["producer"] for r in want if "producer" in r), [])
            left = {tuple(r) for r in scalac_rows if r[0] in used}
            right = set(map(tuple, producer_rows(scope, used)))
            (case / "producer.json").write_text(json_text(sorted(right)))
            for row in left | right:
                profile.add("unplaced", row not in left or row not in right, "producer row")
            for row in sorted(left ^ right):
                lines.add(tsv(name, side, ([row[0], row[2], row[3]], row[1], "producer",
                                           row if row in left else None, row if row in right else None)) + "\tunplaced")
    return lines, counts, right_times, profile


def clients(cases, work, library, args):
    records, declarations = read_record(HERE / RECORD, cases)
    work.mkdir(parents=True, exist_ok=True)
    selected = sorted(cases.items())
    row_cases = {n for row in verdicts() for n in row["fixtures"].split(",") if n != "-"}
    if absent := row_cases - cases.keys():
        raise ValueError(f"missing audit fixtures: {sorted(absent)}")
    if not args.whole:
        sample = set(sorted(n for n, p in cases.items() if p.parent.name == "modules")[::256]) | NAMED | {"exportgiven"}
        sample.update(row_cases)
        selected = [(n, p) for n, p in selected if n in sample or p.parent == HERE / "rows"]
    names = {n for n, _ in selected}
    cache = ProductCache(work, library, records, declarations)
    cache.prepare_products(selected, args.jobs)
    libraries = Libraries(library)
    observed, counts = set(), Counter()
    incomplete = []
    profiles = []
    right_times = []
    with ThreadPoolExecutor(args.jobs) as pool:
        tasks = [(n, pool.submit(client_case, (n, p), work, library, libraries, cache)) for n, p in selected]
        for name, task in tasks:
            try:
                lines, stats, times, profile = task.result()
                profiles.append(profile)
                right_times.extend(times)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                incomplete.append(name)
                (work / name / "failure.txt").write_text(str(exc))
                print(f"could not observe {name}: {str(exc)[:300]}", flush=True)
                continue
            observed.update(lines)
            counts.update(stats)
    libraries.close()
    if incomplete:
        raise ValueError(f"{len(incomplete)} incomplete observations: {', '.join(incomplete)}")
    if {p.name for p in profiles} != names:
        raise ValueError("missing fixture profile")
    observed, missing_uses = annotate(observed, names)
    observed = bind_oracle(observed, records)
    (work / "observed.tsv").write_text(KNOWN_HEADER + "\n" + "".join(line + "\n" for line in sorted(observed)))
    (work / "counts.json").write_text(json_text(counts))
    print(f"{len(selected)} fixtures, {dict(sorted(counts.items()))}")
    failures = [fields for row in sorted(observed) if (fields := row.split("\t"))[4] == "compiler failure"]
    print(f"compiler failure cells {len(failures)}")
    for fixture, product, _, module, _, _, kind, *_ in failures:
        print(f"compiler failure {fixture}/{product}/{module}: {json.loads(kind)}")
    if right_times:
        seconds, cell = max(right_times)
        print(f"compiler bound {CELL_SECONDS} s, slowest client with a right cell {cell} {seconds:.2f} s", flush=True)
    seconds, cell = max(p.slowest_answer for p in profiles)
    print(f"slowest answering compiler invocation {cell} {seconds:.2f} s")
    if not args.measure:
        saved = read_known(HERE / "known.tsv", records)
        known = {line for line in saved if line.split("\t", 1)[0] in names}
        judge_known(known, observed)
    resolution = summarize(profiles, work, cases, args.whole, args.measure)
    if sum(sum(p.wrong.values()) for p in profiles) != len(observed):
        raise ValueError("family totals differ from the indexed differences")
    if missing_uses:
        raise ValueError(f"listed row differences no longer observed: {sorted(missing_uses)}")
    if args.measure:
        if not args.whole:
            raise ValueError("measure the differences on --whole")
        print(f"{len(observed)} differences in {work / 'observed.tsv'}")
        return f"{len(selected)} fixtures measured; {resolution}"
    return f"{len(selected)} fixtures, {len(observed)} listed differences, 0 unlisted, 0 stale; {resolution}"
