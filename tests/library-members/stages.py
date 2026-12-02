"""The keyed stages of one fixture and the symbolic rendering of each built client."""
import hashlib
import json
import re

from fixtures import ROOT
from observe import TEQ_HEAD


def work_paths(text, work):
    return text.replace(str(work) + "/", "<work>/").replace(str(ROOT) + "/", "<root>/")


def normal_stderr(text, work):
    text = work_paths(text, work)
    text = re.sub(r"(?m)^(\s*\d+:\s+)0x[\da-fA-F]+(?= - )", r"\1<address>", text)
    return re.sub(r"(?m)^(thread '[^'\n]*' \()\d+(\) (?:panicked at|has overflowed its stack))",
                  r"\1<thread>\2", text)


def diagnostic(d, work):
    file, line, column = d.get("file"), d.get("line"), d.get("col")
    if file and line is None and column is None:
        # render_shown stores a library Place's rendered position in the file field.
        head = TEQ_HEAD.fullmatch(d.get("shown", "").partition("\n")[0])
        if head and file == f"{head[1]}:{head[2]}:{head[3]}":
            file, line, column = head[1], int(head[2]), int(head[3])
    return {"severity": d["severity"], "file": work_paths(file, work) if file else None,
            "line": line, "column": column, "message": work_paths(d["message"], work).split("\n")}


def process(status, records, stdout, stderr, work):
    return {"exit": status, "diagnostics": [diagnostic(d, work) for d in records if d["severity"] != "outcome"],
            "stdout": stdout, "stderr": normal_stderr(stderr, work)}


def valid_diagnostic(d):
    fields = {"severity", "file", "line", "column", "message"}
    return (isinstance(d, dict) and set(d) in (fields, fields | {"id"})
            and d["severity"] in ("info", "warning", "migration warning", "error")
            and (d["file"] is None or isinstance(d["file"], str))
            and all(d[k] is None or type(d[k]) is int for k in ("line", "column"))
            and isinstance(d["message"], list) and all(isinstance(s, str) for s in d["message"]))


def digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def render(rows, families):
    methods = []
    for row in sorted((r for r in rows if "method" in r), key=lambda r: r["method"]):
        enclosing = families.enclosing(tuple(row["method"]))
        methods.append({"method": row["method"], "refs": [
            [*ref, enclosing or families.operand(ref)] for ref in row["refs"]]})
    return methods
