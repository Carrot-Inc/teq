"""The owner in SELECTin, its signed name, qualifier and enclosing type applications, before unpickling."""

import json

from measure import Failure

ROOT_NAMES = set("== != equals hashCode toString ## getClass isInstanceOf asInstanceOf $isInstanceOf$ "
                 "$asInstanceOf$ eq ne synchronized clone finalize notify notifyAll wait".split())


def name(value):
    if not isinstance(value, list):
        return str(value)
    tag, *args = value
    if tag == "UTF8":
        return args[0]
    if tag == "QUALIFIED":
        return ".".join(map(name, args))
    if tag == "SIGNED":
        return name(args[0]) + "(" + ", ".join(map(name, args[1])) + "): " + name(args[2])
    return tag + "(" + ", ".join(map(name, args)) + ")"


def selections(file, text):
    nodes = {}
    lines = text.splitlines()
    if not lines or lines[-1] != f"end\t{len(lines)-1}":
        raise Failure(f"incomplete node dump of {file}")
    for line in lines[:-1]:
        address, parent, tag, *rest = line.split("\t")
        fields = dict(s.split("=", 1) for s in rest)
        fields.update(tag=tag, parent=parent, children=[])
        if "name" in fields:
            fields["name"] = json.loads(fields["name"])
        nodes[address] = fields
        if parent != "-":
            nodes[parent]["children"].append(address)

    def tree(i, ancestors=()):
        n = nodes[i]
        tag = n["tag"]
        if i in ancestors:
            return n["tag"]
        if tag.startswith("SHARED"):
            return tree(n["addr"], (*ancestors, i))
        if tag.endswith(("direct", "symbol")) and "addr" in n:
            definition = nodes[n["addr"]]
            return tag + "(" + name(definition.get("name", definition["tag"])) + ")"
        fields = [name(n["name"])] if "name" in n else []
        if "value" in n:
            fields.append(n["value"])
        fields += [tree(j, (*ancestors, i)) for j in n["children"]]
        return tag + ("(" + ", ".join(fields) + ")" if fields else "")

    rows = []
    for i, n in nodes.items():
        if n["tag"] not in ("SELECT", "SELECTin", "TERMREF", "TERMREFin", "IDENT", "TERMREFdirect", "TERMREFsymbol"):
            continue
        signed = n.get("name")
        if signed is None and "addr" in n:
            signed = nodes[n["addr"]].get("name")
        if not signed or name(signed[1] if signed[0] == "SIGNED" else signed) not in ROOT_NAMES:
            continue
        args = n["children"]
        owner = tree(args[-1]) if n["tag"].endswith("in") else ""
        context = n
        while context["parent"] != "-" and context["tag"] != "DEFDEF":
            context = nodes[context["parent"]]
        method = name(context.get("name", context["tag"]))
        rows.append([file, method, owner, name(signed)])
    return rows
