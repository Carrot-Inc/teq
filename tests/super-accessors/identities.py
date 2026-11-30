import hashlib
import re
from typing import NamedTuple

from cells import TARGET_NAMES
from runner import Failure, client_build, oracle_build, pack, required

HEADER = """# SHA-256 of producer jars. For products, hash a jar of their class and TASTy files.
# Source legs hash a jar of their sources. An interpreter leg inspects the matching JVM build.
# build: cell, build, teq-client/status, scalac-client/status, mixers, teq-input, scalac-input, whole-result
# bind: cell, bind, mixer, trait, member, getter, accessor descriptor,
#       scalac selected declaration (JVM signature after following forwarders), teq call, scalac call.
#       Each call gives opcode, reference kind, owner, name and descriptor.
#       A qualified member is written super[M].m. A dash is an absent row.
#       The build status is the compiler exit status before execution.
"""
METHOD = re.compile(r"^  \S.*? ([^ (]+)\([^\n]*\);$", re.M)
ACCESSOR = re.compile(r"(?P<trait>.+?)\$\$(?:super\$(?P<member>.+)|(?P<qualified>.+)\$super\$(?P<mix>.+))")
CALL = re.compile(r"^\s*\d+: (invoke\w+)\s+#\d+\s+// (InterfaceMethod|Method) (\S+):(\S+)$", re.M)


class Binding(NamedTuple):
    kind: str
    mixer: str
    trait: str
    member: str
    getter: str
    descriptor: str
    selected: str
    teq: str
    scalac: str

    def obligation(self):
        return (self.mixer, self.trait, self.member, self.getter, self.descriptor)


def accessors(disassembly, mixer):
    rows = {}
    for block in re.split(r"\n(?=  \S|})", disassembly):
        match = METHOD.search(block)
        if not match or not ACCESSOR.fullmatch(match[1]):
            continue
        name = match[1]
        descriptor = re.search(r"^    descriptor: (\S+)$", block, re.M)
        calls = CALL.findall(block)
        if not descriptor or len(calls) != 1:
            raise Failure(f"{mixer}: unread accessor {block}")
        key = (name, descriptor[1])
        if key in rows:
            raise Failure(f"{mixer}: duplicate accessor {key}")
        invoke, kind, reference, desc = calls[0]
        owner, _, target = reference.rpartition(".")
        rows[key] = (invoke, kind, owner or mixer, target, desc)
    return rows


def rendered(call):
    if call is None:
        return "-"
    invoke, kind, owner, name, desc = call
    return f"{invoke} {kind} {owner}.{name}:{desc}"


def declaration(rows, key, mixer):
    seen = set()
    while key in rows and key not in seen:
        seen.add(key)
        invoke, _, owner, name, desc = rows[key]
        if owner == mixer and ACCESSOR.fullmatch(name):
            key = (name, desc)
            continue
        if invoke == "invokestatic" and name.endswith("$"):
            receiver = f"(L{owner};"
            if not desc.startswith(receiver):
                raise Failure(f"unread trait call: {rendered(rows[key])}")
            name, desc = name[:-1], "(" + desc[len(receiver):]
        return f"{owner}.{name}:{desc}"
    raise Failure(f"{mixer}: unresolved accessor bridge {key}")


def inspect(run, out):
    if out not in run.builds:
        raise Failure(f"{run.cell.kind}: required compilation {out} missing")
    if out not in run.inspections:
        methods = {}
        if run.builds[out] == 0:
            for mixer in run.cell.mixers:
                path = run.work / out / (mixer + ".class")
                dump = required(run.work, ["javap", "-p", "-c", "-s", path])
                methods[mixer] = accessors(dump, mixer)
        run.inspections[out] = methods
    return run.inspections[out]


def fingerprint(run, build):
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    if build in ("jvm", "scalac-jar"):
        if not run.jars:
            raise Failure(f"{build}: missing producer")
        return ",".join(f"{name}={sha(run.work / name)}" for name in run.jars)
    if build.startswith("product-"):
        workers = int(build.split("-")[1])
        root = run.work / run.products[workers]
        files = [*root.rglob("*.class"), *root.rglob("*.tasty")]
        if not any(p.suffix == ".tasty" for p in files):
            raise Failure(f"{build}: missing product files")
        kind = "products"
    else:
        root = run.work
        files = [root / name for name in run.sources()]
        kind = "sources"
    archive = run.work / (kind + ".jar")
    pack(archive, files, root)
    return kind + "=" + sha(archive)


def identities(run, leg, previous=None):
    client, oracle = client_build(leg), oracle_build(leg)
    actual, reference = inspect(run, client), inspect(run, oracle)
    whole = "-"
    if "product" in leg:
        source = "interp-source" if leg.startswith("interp") else "whole"
        whole = "equal" if run.results[leg] == run.results[source] else "different"
    rows = {("build", f"{client}/{run.builds[client]}", f"{oracle}/{run.builds[oracle]}",
             ",".join(run.cell.mixers), fingerprint(run, client), fingerprint(run, oracle), whole)}
    for mixer in run.cell.mixers:
        left, right = actual.get(mixer, {}), reference.get(mixer, {})
        declarations = {k: declaration(right, k, mixer) for k in right}
        for key in left.keys() | right.keys():
            name, descriptor = key
            parts = ACCESSOR.fullmatch(name)
            trait = parts["trait"].replace("$", ".")
            member = parts["member"] or parts["qualified"]
            member, _, getter = member.partition("$default$")
            member = TARGET_NAMES.get((trait, member), member)
            if parts["mix"]:
                member = f"super[{parts['mix']}].{member}"
            selected = declarations.get(key)
            if selected is None:
                candidates = {target for (method, _), target in declarations.items() if method == name}
                if len(candidates) > 1:
                    raise Failure(f"{mixer}: ambiguous scalac declaration for {key}")
                selected = next(iter(candidates), "-")
            binding = Binding("bind", mixer, trait, member, getter or "-", descriptor, selected,
                              rendered(left.get(key)), rendered(right.get(key)))
            rows.add(binding)
    if previous is not None:
        conserve(f"{run.cell.kind}/{leg}", previous, rows)
    return rows


def twin_fence(run):
    for mixer in run.cell.mixers:
        def targets(build):
            rows = inspect(run, build).get(mixer)
            if not rows:
                raise Failure(f"{run.cell.kind}/{build}: no bindings for {mixer}")
            return {key: declaration(rows, key, mixer) for key in rows}

        expected = targets("scalac-jar")
        for build in ("jvm", "product-1", "product-8"):
            actual = targets(build)
            if actual != expected:
                raise Failure(f"{run.cell.kind}/{build}: {mixer} binds {actual}, expected {expected}")


def read(path, keys, partial=False):
    rows = {}
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        key, *fields = line.split("\t")
        bucket = rows.setdefault(key, set())
        if fields[:1] == ["bind"] and len(fields) == len(Binding._fields):
            row = Binding(*fields)
        elif fields[:1] == ["build"] and len(fields) == 7:
            row = tuple(fields)
        else:
            raise Failure(f"{path.name}: malformed row {line}")
        if key not in keys or row in bucket:
            raise Failure(f"{path.name}: unknown or duplicate row {line}")
        bucket.add(row)
    for key in rows if partial else keys:
        if sum(r[0] == "build" for r in rows.get(key, ())) != 1:
            raise Failure(f"{path.name}: missing or duplicate compilation {key}")
    return rows


def write(path, rows):
    path.write_text(HEADER + "".join("\t".join((key, *row)) + "\n" for key in sorted(rows)
                                    for row in sorted(rows[key], key=lambda r: (r[0] != "build", r))))


def fence(key, expected, actual):
    if actual != expected:
        raise Failure(f"{key}: identities changed; missing {sorted(expected - actual)}, added {sorted(actual - expected)}")


def conserve(key, previous, measured):
    old = {r.obligation(): r for r in previous if isinstance(r, Binding)}
    new = {r.obligation(): r for r in measured if isinstance(r, Binding)}
    for accessor, before in old.items():
        after = new.get(accessor)
        if (after is None or (before.teq != "-" and after.teq == "-")
                or (before.scalac != "-" and after.scalac == "-")):
            raise Failure(f"{key}: lost binding {accessor}")
