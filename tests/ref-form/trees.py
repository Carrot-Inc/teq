"""Read the Trees section of teq tasty --trees into address-independent reference records."""
from collections import Counter
from dataclasses import dataclass, field
import re


class Invalid(ValueError):
    pass


@dataclass
class Node:
    tag: str
    name: str | None
    operand: int | None
    owners: tuple
    children: list = field(default_factory=list)


LINE = re.compile(r" *(\d+):( *)(\w+)(?:\((\d+)\))?(?: (-?\d+)(?: \[(.*)\])?)?")
DEFS = {"TYPEDEF", "DEFDEF", "VALDEF", "PARAM", "TYPEPARAM", "BIND"}
DIRECT = {"TERMREFdirect", "TYPEREFdirect", "TERMREFsymbol", "TYPEREFsymbol"}
SHARED = {"SHAREDtype", "SHAREDterm"}


class Trees:
    def __init__(self, dump, side):
        if side == "scalac" and not re.search(r'^Header: .*tooling "Scala 3\.8\.4",', dump, re.M):
            raise Invalid("missing Scala 3.8.4 pickle header")
        sections = re.split(r"^Trees \((\d+) bytes\):\n", dump, flags=re.M)
        if len(sections) != 3:
            raise Invalid("missing or repeated Trees section")
        body = re.split(r"^(?:Positions|Attributes|Origins):", sections[2], flags=re.M)[0]
        self.nodes = {}
        ordinals = Counter()
        stack = []
        ends = []
        size = int(sections[1])
        previous = -1
        for line in body.splitlines():
            m = LINE.fullmatch(line)
            if not m:
                raise Invalid(f"malformed tree line {line!r}")
            addr, spaces, tag, length, number, name = m.groups()
            addr, width = int(addr), len(spaces)
            if addr <= previous or addr >= size or width % 2 or width // 2 > len(stack):
                raise Invalid(f"bad tree address or indentation at {line}")
            depth = width // 2
            while ends and ends[-1][0] >= depth:
                _, end = ends.pop()
                if end != addr:
                    raise Invalid(f"bad subtree length before address {addr}")
            if length is not None:
                payload = int(length)
                end = addr + 1 + max(1, (payload.bit_length() + 6) // 7) + payload
                if end > (ends[-1][1] if ends else size):
                    raise Invalid(f"subtree exceeds its parent at {addr}")
                ends.append((depth, end))
            previous = addr
            del stack[width // 2:]
            owners = stack[-1].owners if stack else ()
            if tag in DEFS:
                if not name:
                    raise Invalid(f"unnamed {tag}")
                key = (owners, tag, name)
                ordinals[key] += 1
                owners += ((tag, name, ordinals[key]),)
            node = Node(tag, name, int(number) if number and name is None else None, owners)
            if stack:
                stack[-1].children.append(node)
            stack.append(node)
            self.nodes[addr] = node
        if any(end != size for _, end in ends):
            raise Invalid("truncated Trees section")
        for addr, node in self.nodes.items():
            if node.tag in SHARED | DIRECT and node.operand not in self.nodes:
                raise Invalid(f"dangling {node.tag} at {addr}")
            if node.tag in DIRECT:
                self.symbol(node)
            if node.tag in SHARED:
                target = self.unshare(node)
                # A shared type tree can point to a compact type (TreeUnpickler.readTpt, 3.8.4:1733-1753).
                allowed = TYPES if node.tag == "SHAREDtype" else TERMS | TYPE_TAGS
                if target.tag not in allowed:
                    raise Invalid(f"{node.tag} at {addr} points at {target.tag}")
                if node.operand >= addr:
                    raise Invalid(f"{node.tag} at {addr} is not a back reference")
            if node.tag in ARITY:
                self.check_reference(node)

    def unshare(self, node):
        seen = set()
        while node.tag in SHARED:
            if node.operand in seen or node.children or node.operand not in self.nodes:
                raise Invalid("cyclic or malformed shared reference")
            seen.add(node.operand)
            node = self.nodes[node.operand]
        return node

    def symbol(self, node):
        target = self.nodes[node.operand]
        defs = TYPE_DEFS if node.tag.startswith("TYPE") else TERM_DEFS
        if target.tag not in defs:
            raise Invalid(f"{node.tag} points at {target.tag} at {node.operand}")
        return ("symbol", *target.owners)

    def check_reference(self, node):
        if len(node.children) not in ARITY[node.tag]:
            raise Invalid(f"unexpected arity on {node.tag}")
        if node.tag in DIRECT or node.tag in UNNAMED:
            if node.name is not None or (node.tag in UNNAMED and node.operand is not None):
                raise Invalid(f"unexpected operand on {node.tag}")
        elif not node.name:
            raise Invalid(f"missing name on {node.tag}")

    def read(self, cell, mode):
        found = [n for n in self.nodes.values() if n.tag in {"VALDEF", "DEFDEF"} and n.name == cell
                 and (mode != "body" or [o[:2] for o in n.owners[:-1]] == [("TYPEDEF", "C")])]
        if len(found) != 1:
            raise Invalid(f"expected one definition of {cell}")
        definition = found[0]
        if mode != "body" and (definition.tag != "VALDEF" or len(definition.children) != 2):
            raise Invalid(f"expected initialized val {cell}")
        children = iter(definition.children)
        for child in children:
            if child.tag not in {"PARAM", "TYPEPARAM", "EMPTYCLAUSE", "SPLITCLAUSE"}:
                break  # The result type precedes the body (TastyFormat, ValOrDefDef).
        body = next(children, None)
        if body is None or self.unshare(body).tag not in TERMS:
            raise Invalid(f"missing body of {cell}")
        node = self.unshare(body)
        if mode == "body":
            return ("REFS", *self.references(node))
        if cell == "arg":
            if node.tag != "APPLY" or len(node.children) != 2:
                raise Invalid("expected take with one argument")
            fun = self.unshare(node.children[0])
            if (fun.name or "").partition("(")[0] != "take":
                raise Invalid("argument belongs to a different callee")
            node = self.unshare(node.children[1])
        if mode == "eta-callee":
            if node.tag != "BLOCK" or len(node.children) != 2:
                raise Invalid("expected eta expansion")
            closure, method = node.children
            if closure.tag != "LAMBDA" or method.tag != "DEFDEF" or len(closure.children) != 1:
                raise Invalid("missing eta method")
            ref = self.unshare(closure.children[0])
            if ref.tag != "TERMREFdirect" or self.nodes[ref.operand] is not method:
                raise Invalid("lambda does not refer to its eta method")
            calls = [n for n in method.children if n.tag == "APPLY"]
            if len(calls) != 1 or len(calls[0].children) != 2:
                raise Invalid("missing unary call in eta method")
            node = calls[0].children[0]
        if mode == "references":
            return ("REFS", *self.references(node))
        return self.chain(node, None, ())

    def chain(self, node, inner, ancestors):
        node = self.unshare(node)
        if id(node) in ancestors:
            raise Invalid("cycle in reference subtree")
        tag = node.tag
        if tag in ARITY or (inner is None and tag == "APPLY" and len(node.children) == 1):
            path = (*ancestors, id(node))
            kids = [self.chain(c, inner, path) for c in node.children]
            if tag in DIRECT:
                kids.append(self.symbol(node))
            elif node.name is not None:
                kids.append(node.name)
            return (tag, *kids)
        if tag in TYPE_TAGS:
            return "<type>"
        if inner is None or tag not in TERMS:
            raise Invalid(f"unexpected reference node {tag}")
        inner.extend(self.references(node, ancestors))
        return "<expr>"

    def references(self, node, ancestors=()):
        node = self.unshare(node)
        if id(node) in ancestors:
            raise Invalid("cycle in reference subtree")
        if node.tag in REFERENCES:
            # The qualifier's expression can have references of its own, as in P(1).copy().
            inner = []
            rendered = self.chain(node, inner, ancestors)
            return [*inner, rendered]
        if node.tag in TYPE_TAGS:
            return []
        if node.tag == "IDENT":
            # scalac pickles a stable identifier as its path (TreePickler, Ident), any other as IDENT with its
            # name and type: both are read, so that an identifier is never taken for the path its type names.
            return [("IDENT", node.name, *(self.chain(c, None, (*ancestors, id(node))) for c in node.children))]
        if node.tag not in TERMS | TREE_PARTS:
            raise Invalid(f"unexpected body node {node.tag}")
        out = []
        for c in node.children:
            out.extend(self.references(c, (*ancestors, id(node))))
        return out


# TastyFormat.scala (3.8.4), Path, Type, Term and ValOrDefDef.
TERM_DEFS = {"BIND", "PARAM", "VALDEF", "DEFDEF"}
TYPE_DEFS = {"BIND", "TYPEPARAM", "TYPEDEF"}
TYPE_TREES = set("IDENTtpt SELECTtpt SINGLETONtpt REFINEDtpt APPLIEDtpt LAMBDAtpt TYPEBOUNDStpt "
                 "ANNOTATEDtpt MATCHtpt BYNAMEtpt".split())
TYPE_TAGS = TYPE_TREES | set("TYPEREF TYPEREFpkg TYPEREFdirect TYPEREFsymbol TYPEREFin APPLIEDtype ANNOTATEDtype "
                             "TYPEBOUNDS BYNAMEtype ORtype ANDtype REFINEDtype RECtype MATCHtype TYPELAMBDAtype "
                             "SUPERtype RECthis PARAMtype MATCHCASEtype FLEXIBLEtype POLYtype METHODtype".split())
PATHS = set("TERMREFpkg TERMREF TERMREFin TERMREFdirect TERMREFsymbol THIS RECthis UNITconst FALSEconst TRUEconst "
            "BYTEconst SHORTconst CHARconst INTconst LONGconst FLOATconst DOUBLEconst STRINGconst NULLconst CLASSconst".split())
TYPES = (TYPE_TAGS - TYPE_TREES) | PATHS | {"BIND"}
REFERENCES = set("TERMREFpkg TERMREF TERMREFin TERMREFdirect TERMREFsymbol THIS SELECT SELECTin QUALTHIS SUPER".split())
TERMS = PATHS | REFERENCES | set("IDENT NEW ELIDED THROW NAMEDARG APPLY APPLYsigpoly TYPEAPPLY TYPED ASSIGN BLOCK "
                                 "INLINED LAMBDA IF MATCH TRY RETURN WHILE REPEATED SELECTouter QUOTE SPLICE "
                                 "SPLICEPATTERN BIND ALTERNATIVE UNAPPLY QUOTEPATTERN".split())
TREE_PARTS = DEFS | set("CASEDEF IMPLICITARG EMPTYCLAUSE SPLITCLAUSE INLINE IMPLICIT SUBMATCH PRIVATE PROTECTED "
                        "FINAL SYNTHETIC ARTIFACT LOCAL".split())
UNNAMED = {"THIS", "QUALTHIS", "SUPER"}
ARITY = {"TERMREFpkg": (0,), "TYPEREFpkg": (0,), "TERMREF": (1,), "TERMREFin": (2,), "TYPEREF": (1,),
         "IDENTtpt": (1,), "SELECT": (1,), "SELECTin": (2,), "TERMREFdirect": (0,), "TYPEREFdirect": (0,),
         "TERMREFsymbol": (1,), "TYPEREFsymbol": (1,), "THIS": (1,), "QUALTHIS": (1,), "SUPER": (1, 2)}


def show(node):
    if isinstance(node, str):
        return node
    tag, *args = node
    if tag == "symbol":
        return ".".join(f"{t} {name}#{ordinal}" for t, name, ordinal in args)
    return tag + "(" + ", ".join(show(arg) for arg in args) + ")"
