"""Constant-pool member resolution (JVMS 5.3.3, 5.4.3.1–4 and 5.4.4).

The unnamed module uses the module suite runtime order: client, producer directories, scala-library.
The platform defines its classes first. No bytecode is executed.
"""
import json
import re
from collections import defaultdict
from functools import cache

from observe import ClassFile, product_classes

TAGS = {"field", "method", "imethod"}
PUBLIC, PRIVATE, PROTECTED, STATIC = 1, 2, 4, 8
VARARGS, NATIVE, INTERFACE, ABSTRACT = 0x80, 0x100, 0x200, 0x400
OBJECT = "java/lang/Object"


class LinkError(Exception):
    pass


class Resolver:
    def __init__(self, scope, parents):
        self.scope = scope
        self.loading = set()
        self.paths = dict(scope.client)
        self.paths.update(scope.runtime)
        for directory in parents:
            for owner, path in product_classes(directory).items():
                self.paths.setdefault(owner, path)
            manifest = directory / "teq-products.json"
            if manifest.is_file():
                for name in json.loads(manifest.read_text())["std"]:
                    if name.endswith(".class"):
                        self.paths.setdefault(name[:-6], directory / name)
        # Caches belong to this class path, including its shadowed binary names.
        self.header = cache(self.header)
        self.bases = cache(self.bases)
        self.members = cache(self.members)
        self.lookup = cache(self.lookup)

    def header(self, owner):
        libraries = self.scope.libraries
        entry = libraries.owners.get(owner)
        if entry and entry[0] == "JDK":
            cls = libraries.header(owner)
        elif owner in self.paths:
            path = self.paths[owner]
            if owner in self.scope.client or self.scope.parents.get(owner, (None, None))[1] == path:
                cls = self.scope.headers.get(owner)
            else:
                cls = None
            if cls is None:
                cls = ClassFile(path.read_bytes())
        elif entry:
            cls = libraries.header(owner)
        else:
            raise LinkError("class missing: " + owner)
        if cls.this[1] != owner:
            raise LinkError("wrong binary name: " + owner)
        return cls

    def bases(self, owner):
        if owner in self.loading:
            raise LinkError("circular hierarchy: " + owner)
        self.loading.add(owner)
        try:
            cls = self.header(owner)
            direct = [i[1] for i in cls.interfaces]
            if cls.super:
                direct.append(cls.super[1])
            return frozenset(direct).union(*(self.bases(x) for x in direct))
        finally:
            self.loading.remove(owner)

    def members(self, owner, field):
        cls = self.header(owner)
        rows = cls.fields if field else cls.methods
        result = {(name, desc): flags for flags, name, desc, _ in rows}
        if len(result) != len(rows):
            raise LinkError("duplicate declaration in " + owner)
        return result

    def signature_polymorphic(self, base, name):
        """The flags of the one method of that name where JVMS 2.9.3 makes it signature polymorphic."""
        if base in {"java/lang/invoke/MethodHandle", "java/lang/invoke/VarHandle"}:
            overloads = [(d, f) for (n, d), f in self.members(base, False).items() if n == name]
            if len(overloads) == 1:
                d, flags = overloads[0]
                if d.startswith("([Ljava/lang/Object;)") and flags & (VARARGS | NATIVE) == VARARGS | NATIVE:
                    return flags
        return None

    def lookup(self, tag, owner, name, desc):
        field = tag == "field"
        key = name, desc
        if owner.startswith("["):
            base = owner.lstrip("[")
            if base.startswith("L"):
                self.bases(base[1:-1])
            if tag == "method" and key == ("clone", "()Ljava/lang/Object;"):
                return ((owner, PUBLIC),)
            if tag == "imethod":
                raise LinkError("interface method on array")
            return self.lookup(tag, OBJECT, name, desc)
        cls = self.header(owner)
        bases = self.bases(owner)
        if not field and (tag == "imethod") != bool(cls.access & INTERFACE):
            raise LinkError("class/interface tag differs")

        def declaration(base):
            flags = self.members(base, field).get(key)
            return ((base, flags),) if flags is not None else ()

        if field:
            def fields(base):
                if found := declaration(base):
                    return found
                c = self.header(base)
                for _, interface in c.interfaces:
                    if found := fields(interface):
                        return found
                return fields(c.super[1]) if c.super and not c.access & INTERFACE else ()
            found = fields(owner)
        elif tag == "imethod":
            found = declaration(owner)
            if not found:
                found = tuple((base, flags) for base, flags in declaration(OBJECT)
                              if flags & PUBLIC and not flags & STATIC)
        else:
            found = ()
            base = owner
            while base:
                flags = self.signature_polymorphic(base, name)
                if flags is not None:
                    return ((base, flags),)
                if found := declaration(base):
                    break
                parent = self.header(base).super
                base = parent[1] if parent and name != "<init>" else None
        if found:
            return found
        if not field and name != "<init>":
            inherited = {base: flags for base in bases if self.header(base).access & INTERFACE
                         for _, flags in declaration(base) if not flags & (PRIVATE | STATIC)}
            maximal = {b for b in inherited if not any(b in self.bases(c) for c in inherited)}
            concrete = [(b, inherited[b]) for b in maximal if not inherited[b] & ABSTRACT]
            if len(concrete) == 1:
                return tuple(concrete)
            # Resolution permits any such superinterface declaration. Keep the set.
            if inherited:
                return tuple(sorted(inherited.items()))
        raise LinkError("member missing")

    def same_package(self, a, b):
        def package(owner):
            entry = self.scope.libraries.owners.get(owner)
            return owner.rpartition("/")[0], bool(entry and entry[0] == "JDK")
        return package(a) == package(b)

    def nest(self, owner):
        host = dict(self.header(owner).attributes).get("NestHost")
        if not host:
            return owner
        if self.same_package(owner, host[1]) and ("class", owner) in dict(self.header(host[1]).attributes).get("NestMembers", ()):
            return host[1]
        raise LinkError("invalid nest host")

    def class_access(self, caller, owner):
        component = owner.lstrip("[")
        accessible = component[1:-1] if owner.startswith("[") and component.startswith("L") else owner
        if not accessible.startswith("["):
            if accessible in self.scope.libraries.jdk_internal:
                raise LinkError("package not exported")
            if not self.header(accessible).access & PUBLIC and not self.same_package(caller, accessible):
                raise LinkError("inaccessible class")

    def resolve(self, caller, tag, owner, name, desc):
        self.class_access(caller, owner)
        declarations = self.lookup(tag, owner, name, desc)
        if tag == "method" and any(self.signature_polymorphic(base, name) is not None for base, _ in declarations):
            # JVMS 5.4.3.3 resolves every class the descriptor of such a reference names.
            for named in re.findall(r"L([^;]+);", desc):
                self.bases(named)
                self.class_access(caller, named)
        for base, flags in declarations:
            if flags & PUBLIC or base == caller:
                continue
            if flags & PRIVATE:
                if self.nest(base) == self.nest(caller):
                    continue
            elif self.same_package(caller, base):
                continue
            elif flags & PROTECTED and base in self.bases(caller):
                # JVMS 5.4.4 also bounds the symbolic qualifier of a protected instance member.
                if flags & STATIC or owner == caller or owner in self.bases(caller):
                    continue
                if not owner.startswith("[") and caller in self.bases(owner):
                    continue
            raise LinkError("inaccessible member")
        return declarations


def member_constants(operand):
    if operand[0] in TAGS:
        yield operand
    elif operand[0] == "handle":
        yield operand[2]
    elif operand[0] in {"indy", "dynamic"}:
        bootstrap, args = operand[1]
        yield from member_constants(bootstrap)
        for arg in args:
            yield from member_constants(arg)


def check_pool(resolver):
    checked = 0
    uses = {}
    failures = []
    for owner in sorted(resolver.scope.client):
        cls = resolver.scope.header(owner)
        bad = set()
        for index, item in enumerate(cls.pool):
            if not item or item[0] not in TAGS:
                continue
            tag, (_, target), (_, name, desc) = operand = cls.resolve(index)
            checked += 1
            try:
                resolver.resolve(owner, tag, target, name, desc)
            except LinkError as exc:
                bad.add(operand)
                failures.append((owner, index, tag, target, name, desc, str(exc)))
        if bad:
            methods = defaultdict(set)
            for _, name, desc, attrs in cls.methods:
                code = dict(attrs).get("Code")
                if code:
                    for _, _, *args in code[2]:
                        for arg in args:
                            if isinstance(arg, tuple) and arg and isinstance(arg[0], str):
                                for ref in member_constants(arg):
                                    if ref in bad:
                                        methods[ref].add((owner, name, desc))
            for tag, (_, target), (_, member, desc) in bad:
                operand = (tag, ("class", target), ("nat", member, desc))
                uses[owner, tag, target, member, desc] = methods[operand]
    return checked, failures, uses
