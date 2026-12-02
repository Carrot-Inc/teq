"""Index instruction comparisons by their scalac declaration; verify all client CP member entries."""
from collections import Counter, defaultdict
from functools import cache
from threading import Lock
from time import monotonic

from comparison import method_map, tsv
from fixtures import HERE
from observe import binary_methods
from resolve import TAGS, LinkError, Resolver, check_pool

POOL_CLOCK = Lock()
FAMILIES = {"module field", "default getter", "inline accessor", "super accessor",
            "value class extension", "trait static helper", "Scala 2 member",
            "Java member", "constructor", "plain method", "bridge", "array member", "field", "unplaced"}
FAMILY_HEADER = "fixture\tfamily\tcells\tdiffering"
POOL_HEADER = "fixture\tcompiler\tproduct\tclass\tpool index\ttag\towner\tmember\tdescriptor\treason\toperand comparison\tfamily"
DEFECT_HEADER = "fixture\tclass\tpool index\ttag\towner\tmember\tdescriptor\tdotty declaration\tdotty call\tobserved failure"
METHOD_HEADER = "fixture\tcompiler\tproduct\tclass\tmethod\tdescriptor\tinstruction comparison"


def check_method_keys(fixture, recorded, emitted):
    if missing := emitted - recorded:
        raise ValueError(f"{fixture}: missing oracle method {min(missing)}")
    if unknown := recorded - emitted:
        raise ValueError(f"{fixture}: unknown oracle method {min(unknown)}")


class Families:
    def __init__(self, scope, parents, evidence):
        self.resolver = Resolver(scope, parents)
        self.evidence = {}
        for line in evidence.read_text().splitlines():
            owner, name, desc, family = line.split("\t")
            if family not in FAMILIES or (owner, name, desc) in self.evidence:
                raise ValueError(f"malformed or duplicate declaration: {line}")
            self.evidence[owner, name, desc] = family
        self.classify = cache(self.classify)
        self.enclosing = cache(self.enclosing)

    def classify(self, tag, owner, name, desc):
        try:
            declarations = self.resolver.lookup(tag, owner, name, desc)
        except LinkError:
            declarations = ()
        # A scalac declaration is evidence even when its product lacks the referenced row.
        if not declarations:
            return self.evidence.get((owner, name, desc), "unplaced")
        families = set()
        for base, flags in declarations:
            observed = self.evidence.get((base, name, desc))
            platform = self.resolver.scope.libraries.owners.get(base)
            if platform and platform[0] == "JDK":
                family = "Java member"
            elif tag != "field" and flags & 0x0040:
                family = "bridge"
            elif observed:
                family = observed
            elif base.startswith("["):
                family = "array member"
            elif tag == "field":
                family = "field"
            elif name == "<init>":
                family = "constructor"
            else:
                family = "unplaced"
            families.add(family)
        return families.pop() if len(families) == 1 else "unplaced"

    def enclosing(self, method):
        if self.evidence.get(method) == "super accessor":
            return "super accessor"
        owner, name, desc = method
        if owner in self.resolver.scope.client and self.resolver.members(owner, False).get((name, desc), 0) & 0x0040:
            return "bridge"
        return None

    @staticmethod
    def key(ref):
        op, owner, name, desc, interface, _ = ref
        op = op.split("/")[-1]
        tag = "field" if op in {"getfield", "getstatic", "putfield", "putstatic"} else "imethod" if interface else "method"
        return tag, owner, name, desc

    def operand(self, ref):
        family = self.classify(*self.key(ref))
        return "field" if family == "module field" and ref[0].split("/")[-1] != "getstatic" else family


class Profile:
    def __init__(self, name):
        self.name = name
        self.stages = {}
        self.cells = Counter()
        self.wrong = Counter()
        self.unplaced = Counter()
        self.references = Counter()
        self.classes = {}
        self.unresolved = []
        self.methods = []
        self.seconds = Counter()
        self.no_oracle = 0
        self.equal = 0
        self.slowest_answer = (0, "")
        self.unused = Counter()

    def add(self, family, wrong=False, reason="operand"):
        self.cells[family] += 1
        if family == "unplaced":
            self.unplaced[reason] += 1
        if wrong:
            self.wrong[family] += 1
        else:
            self.equal += 1

    def comparison(self, product, want, got, diffs, families):
        wrong_indices = defaultdict(set)
        lines = set()
        left, right = method_map(want), method_map(got)
        for diff in diffs:
            method, indices, kind, before, after = diff
            m = tuple(method)
            enclosing = families.enclosing(m) if m in left else None
            family = enclosing or "unplaced"
            if "/" in indices and before is not None:
                i = int(indices.partition("/")[0])
                wrong_indices[m].add(i)
                family = enclosing or families.operand(before)
            self.add(family, True, kind)
            lines.add(tsv(self.name, product, diff) + "\t" + family)
        if any(k in r for side in (want, got) for r in side for k in ("refused", "failed", "producer_refused")):
            if not diffs:
                self.add("unplaced", reason="refusal")
            return lines
        for m in left.keys() & right.keys():
            enclosing = families.enclosing(m)
            refs = left[m]
            if not refs and not right[m]:
                self.add(enclosing or "unplaced", reason="empty method")
            for i, ref in enumerate(refs):
                if i not in wrong_indices[m]:
                    self.add(enclosing or families.operand(ref))
        if not left and not right:
            self.add("unplaced", reason="empty client")
        return lines

    def pool(self, compiler, product, resolver, families, want, got, diffs):
        if (compiler, product) in self.classes:
            raise ValueError(f"duplicate resolution client {self.name}/{compiler}/{product}")
        self.classes[compiler, product] = len(resolver.scope.client)
        # Time serial checks on the same clock; compilation of other fixtures can overlap.
        with POOL_CLOCK:
            start = monotonic()
            checked, failures, uses = check_pool(resolver)
            self.seconds[compiler, product] += monotonic() - start
        self.references[compiler, product] += checked
        if not failures:
            return
        left, right = method_map(want), method_map(got)
        affected = set()
        different = {tuple(d[0]) for d in diffs}
        linked = defaultdict(set)
        indexed = set()
        for m, indices, _, before, after in diffs:
            if "/" in indices:
                ref = after if compiler == "teq" else before
                if ref:
                    indexed.add((tuple(m), families.key(ref)))
                if before and after:
                    linked[tuple(m), families.key(after)].add(families.enclosing(tuple(m)) or families.operand(before))
        for owner, index, tag, target, name, desc, why in failures:
            refs = uses[owner, tag, target, name, desc]
            affected.update(refs)
            if not refs:
                self.unused[compiler, product] += 1
            declared = families.classify(tag, target, name, desc)
            roles = set()
            for method in refs:
                enclosing = families.enclosing(method) if method in left else None
                if enclosing:
                    roles.add(enclosing)
                elif compiler == "teq" and (method, (tag, target, name, desc)) in linked:
                    roles.update(linked[method, (tag, target, name, desc)])
                else:
                    roles.add(declared)
            if not roles:
                roles.add(declared)
            family = roles.pop() if len(roles) == 1 else "unplaced"
            key = tag, target, name, desc
            nindexed = sum((method, key) in indexed for method in refs)
            comparison = "no indexed difference"
            if not refs:
                comparison = "unused constant"
            elif nindexed:
                comparison = "indexed difference" if nindexed == len(refs) else "some uses indexed"
            self.unresolved.append("\t".join((self.name, compiler, product, owner, str(index), tag,
                                              target, name, desc, why, comparison, family)))
        for m in sorted(affected):
            pairing = "equal" if m in left and m in right else "method not paired"
            if not want or not got:
                pairing = "no client comparison"
            elif any("refused" in r for side in (want, got) for r in side):
                pairing = "refusal comparison"
            elif m in left and m in right and m in different:
                pairing = "differing"
            self.methods.append("\t".join((self.name, compiler, product, *m, pairing)))

    def control(self, scope, parents, records, evidence):
        methods = binary_methods(scope)
        emitted, recorded = method_map(methods), method_map(records)
        check_method_keys(self.name, recorded.keys(), emitted.keys())
        if emitted != recorded:
            raise ValueError(f"{self.name}: cached scalac client differs from the instruction record")
        return Families(scope, parents, evidence)


def table_lines(path, header, fixtures=None):
    with path.open() as f:
        if f.readline().rstrip("\n") != header:
            raise ValueError(f"malformed {path.name} header")
        lines = f.read().splitlines()
    if len(lines) != len(set(lines)):
        raise ValueError(f"duplicate record in {path.name}")
    if any(len(row.split("\t")) != len(header.split("\t")) for row in lines):
        raise ValueError(f"malformed record in {path.name}")
    if fixtures is not None:
        for line in lines:
            name = line.partition("\t")[0]
            if name not in fixtures:
                raise ValueError(f"{path.name}: no record file for {name}")
    return lines


def read_families(path, cases):
    """Each fixture's cells and differing cells by reader family; the population's totals are printed, never kept."""
    table = {}
    for line in table_lines(path, FAMILY_HEADER, cases):
        fixture, family, cells, differing = line.split("\t")
        if (family not in FAMILIES or (fixture, family) in table or not cells.isdecimal() or not differing.isdecimal()
                or str(int(cells)) != cells or str(int(differing)) != differing or not 0 < int(cells) >= int(differing)):
            raise ValueError(f"invalid family record {line}")
        table[fixture, family] = int(cells), int(differing)
    return table


def family_roster(table, cases):
    if missing := sorted(set(cases) - {fixture for fixture, _ in table}):
        raise ValueError(f"missing family listing: {missing}")


def write_lines(path, header, lines):
    path.write_text(header + "\n" + "".join(line + "\n" for line in sorted(lines)))


def check_resolution(unresolved, names, cases, measure, work):
    defects = {}
    for row in table_lines(HERE / "oracle-defects.tsv", DEFECT_HEADER, cases):
        fixture, owner, index, tag, target, member, desc, declaration, call, failure = row.split("\t")
        key = fixture, owner, index, tag, target, member, desc
        if (fixture not in cases or not index.isdecimal() or int(index) < 1 or tag not in TAGS
                or not all(key + (declaration, call, failure)) or key[:3] in defects):
            raise ValueError(f"unknown or duplicate oracle defect: {row}")
        defects[key[:3]] = key + (declaration, call, failure)

    pairs = Counter()
    actual_defects = set()
    actual = set()
    locations = set()
    for row in unresolved:
        fixture, compiler, product, owner, index, tag, target, member, desc, *_ = row.split("\t")
        location = fixture, compiler, product, owner, index
        if location in locations:
            raise ValueError(f"duplicate resolution cell {location}")
        locations.add(location)
        pairs[compiler, product] += 1
        if compiler == product == "scalac":
            actual_defects.add((fixture, owner, index, tag, target, member, desc))
        else:
            actual.add(row)
    def symbolic(rows, index):
        return Counter(row[:index] + row[index + 1:] for row in rows)

    expected_defects = symbolic((row[:7] for row in defects.values() if row[0] in names), 2)
    observed_defects = symbolic(actual_defects, 2)
    for label, rows in (("unlisted oracle defect", observed_defects - expected_defects),
                        ("stale oracle defect", expected_defects - observed_defects)):
        if rows:
            raise ValueError(f"{label}: {sorted(rows)}")

    write_lines(work / "oracle-defects.tsv", DEFECT_HEADER,
                ("\t".join(row) for row in defects.values() if row[0] in names))
    write_lines(work / "unresolved.tsv", POOL_HEADER, actual)
    if not measure:
        saved = table_lines(HERE / "unresolved.tsv", POOL_HEADER, cases)
        pool_indices = set()
        for row in saved:
            fixture, compiler, product, owner, index, tag, target, member, desc, why, comparison, family = row.split("\t")
            location = fixture, compiler, product, owner, index
            if location in pool_indices:
                raise ValueError(f"duplicate resolution cell {location}")
            pool_indices.add(location)
            if (fixture not in cases or compiler not in {"scalac", "teq"} or product not in {"scalac", "teq"}
                    or compiler == product == "scalac"
                    or not index.isdecimal() or int(index) < 1 or family not in FAMILIES or tag not in TAGS
                    or not all((owner, target, member, desc, why))
                    or comparison not in {"no indexed difference", "indexed difference", "some uses indexed", "unused constant"}):
                raise ValueError(f"unknown resolution cell {row}")
        expected = symbolic((tuple(row.split("\t")) for row in saved if row.split("\t", 1)[0] in names), 4)
        observed = symbolic((tuple(row.split("\t")) for row in actual), 4)
        for label, rows in (("unlisted unresolved reference", observed - expected),
                            ("stale unresolved reference", expected - observed)):
            if rows:
                raise ValueError(f"{label}: {sorted(rows)}")
    counts = ", ".join(f"{c} over {p} {pairs[c, p]}" for c in ("teq", "scalac") for p in ("scalac", "teq"))
    return f"unresolved {counts}; oracle defects {len(actual_defects)}"


def summarize(profiles, work, cases, measure):
    cells, wrong, references = Counter(), Counter(), Counter()
    unresolved, methods = [], []
    for p in profiles:
        cells.update(p.cells)
        wrong.update(p.wrong)
        references.update(p.references)
        unresolved.extend(p.unresolved)
        methods.extend(p.methods)
    names = {p.name for p in profiles}
    if len(names) != len(profiles):
        raise ValueError("duplicated fixture profile")
    family_lines = {f"{p.name}\t{family}\t{count}\t{p.wrong[family]}" for p in profiles for family, count in p.cells.items()}
    write_lines(work / "families.tsv", FAMILY_HEADER, family_lines)
    write_lines(work / "resolution-methods.tsv", METHOD_HEADER, methods)
    for (compiler, product), count in sorted(references.items()):
        kinds = Counter(row.split("\t")[-1] for row in unresolved if row.split("\t")[1:3] == [compiler, product])
        pairings = Counter(row.split("\t")[-1] for row in methods if row.split("\t")[1:3] == [compiler, product])
        operands = Counter(row.split("\t")[-2] for row in unresolved if row.split("\t")[1:3] == [compiler, product])
        nclients = sum((compiler, product) in p.classes for p in profiles)
        nclasses = sum(p.classes.get((compiler, product), 0) for p in profiles)
        print(f"resolution {compiler} over {product}: {nclients} clients, {nclasses} classes, "
              f"{count} references, {sum(kinds.values())} unresolved "
              f"{dict(sorted(kinds.items()))}, methods {dict(sorted(pairings.items()))}, operands {dict(sorted(operands.items()))}, "
              f"{sum(p.unused[compiler, product] for p in profiles)} pool entries unused by code, "
              f"{sum(p.seconds[compiler, product] for p in profiles):.2f} s")
    unplaced = sum((p.unplaced for p in profiles), Counter())
    print(f"unplaced cells {dict(sorted(unplaced.items()))}")
    seconds = sum(sum(p.seconds.values()) for p in profiles)
    print(f"resolution checking time {seconds:.2f} s (serial constant-pool checks)")
    print(f"comparison cells {sum(cells.values())}, equal {sum(cells.values()) - sum(wrong.values())}, "
          f"differing {sum(wrong.values())}, no oracle {sum(p.no_oracle for p in profiles)}")
    print("family totals (cells/differing) " + ", ".join(f"{f} {cells[f]}/{wrong[f]}" for f in sorted(cells)))
    if not measure:
        judge_families(read_families(HERE / "families.tsv", cases), family_lines, names, cells.keys())
    return check_resolution(unresolved, names, cases, measure, work)


def judge_families(table, observed, names, covered):
    """The judged fixtures' lines exactly; the judged fixtures still cover every family the table names."""
    saved = {f"{fixture}\t{family}\t{n}\t{d}" for (fixture, family), (n, d) in table.items() if fixture in names}
    if differ := sorted({line.partition("\t")[0] for line in saved ^ observed}):
        raise ValueError(f"family lines differ at {differ}")
    families = {family for _, family in table}
    if families != covered:
        raise ValueError(f"family coverage differs: {sorted(families ^ covered)}")
    print(f"reader families covered {len(covered)} of {len(families)}")
