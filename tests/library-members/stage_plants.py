"""Two real compiler invocations per plant, compared through the fixture and list readers."""
from copy import deepcopy
import os
import shutil
from pathlib import Path
from unittest.mock import patch

from audit import annotate
from check import KNOWN_HEADER, bind_observations, client_case, judge_stages, stage_line
from comparison import judge_known
from fixtures import HERE, ROOT, fixtures
from observe import Libraries
from product_cache import ProductCache
from profile_members import table_lines
from stages import digest


PLANTS = {
    "overflow exit 101 to 1": ("cal-35", "exit"),
    "one diagnostic to two": ("cal-35", "diagnostics"),
    "changed overflow transcript": ("cal-35", "stderr"),
    "built target under scalac refusal": ("cal-50-collision", "methods"),
    "moved fixture work directory": ("cal-35", None),
}


def product(field):
    """A client this compiler builds under scalac's producer refusal is judged as the producer's cell."""
    return "producer" if field == "methods" else "scalac"


WRAPPER = '''#!/usr/bin/env python3
import json
import os
import subprocess
import sys
from pathlib import Path

args = sys.argv[1:]
field = os.environ["PLANT_FIELD"]
changed = os.environ["PLANT_CHANGED"] == "1"
record = Path(args[args.index("--diagnostics") + 1])
redirected = False
if field == "diagnostics":
    sibling = Path("ZZSibling.scala")
    sibling.write_text('object ZZSibling { val wrong: Int = "wrong" }')
    args.append(str(sibling))
    args[args.index("--diagnostics") + 1] = str(record.with_suffix(".raw"))
elif field == "methods" and Path(args[args.index("--products") + 1]).name == "b":
    source = Path("StageTarget.scala")
    source.write_text("object StageTarget { def use(s: String): String = s.intern() }")
    args.append(str(source))
    index = args.index("--products") + 1
    dest = Path(args[index])
    emitted = Path("emitted")
    args[index] = str(emitted)
    redirected = True
run = subprocess.run([os.environ["REAL_TEQ"], *args])
if redirected and run.returncode == 0:
    cls = emitted / "StageTarget$.class"
    data = cls.read_bytes()
    entry = b"\\x01\\x00\\x06intern"
    assert data.count(entry) == 1
    if not changed:
        cls.write_bytes(data.replace(entry, b"\\x01\\x00\\x04trim"))
    emitted.rename(dest)
if field in {"exit", "stderr"}:
    if run.returncode != 1:
        sys.exit(79)
    print("thread 'main' has overflowed its stack", file=sys.stderr)
    if field == "stderr":
        print("new detail" if changed else "old detail", file=sys.stderr)
    sys.exit(1 if changed and field == "exit" else 101)
if field == "diagnostics":
    if run.returncode != 1:
        sys.exit(79)
    errors = [d for line in record.with_suffix(".raw").read_text().splitlines()
              if (d := json.loads(line))["severity"] == "error"]
    # The fixture's own refusal stays first; the planted sibling's error is the second diagnostic.
    errors.sort(key=lambda d: d["file"] == sibling.name)
    assert len(errors) >= 2
    record.write_text("".join(json.dumps(d) + "\\n" for d in errors[:2 if changed else 1]))
sys.exit(run.returncode)
'''


def probe(plant, work, records, declarations):
    name, field = PLANTS[plant]
    source = fixtures()[name]
    library = Path(os.environ["LIBRARY_MEMBERS_SL"]).resolve()
    compiler = (ROOT / os.environ.get("TEQ", "target/release/teq")).resolve()
    wrapper = work / "compiler"
    wrapper.write_text(WRAPPER)
    wrapper.chmod(0o755)
    libraries = Libraries(library)
    runs = []
    listing = product(field)
    stage = "teq/b" if field == "methods" else "scalac/b"
    try:
        for changed in (False, True):
            dest = work / ("changed" if changed else "control")
            cache = ProductCache(dest, library, records, declarations)
            cache.prepare_products([(name, source)], 1)
            inputs = source
            if field is None:
                inputs = dest / "inputs" / name
                shutil.copytree(source, inputs)
            client, = (inputs / "b").glob("*.scala")
            with patch.dict(os.environ, TEQ=str(wrapper), REAL_TEQ=str(compiler), PLANT_FIELD=field or "",
                            PLANT_CHANGED=str(int(changed))):
                lines, _, _, profile = client_case((name, inputs), dest, library, libraries, cache)
            tagged, missing = annotate(lines, {name})
            if missing or len(tagged) != 1:
                raise ValueError(f"unexpected comparison cells at {name}: {tagged}")
            teq_digest = digest(profile.stages)
            lines = bind_observations(tagged, records, {name: teq_digest})
            if field is None and str(client) not in (dest / "products" / name / "client.log").read_text():
                raise ValueError("relocated source missing from raw compiler transcript")
            runs.append((lines, stage_line(name, records, teq_digest), profile.stages[stage]))
    finally:
        libraries.close()
    (before, old_stage, original), (after, new_stage, current) = runs
    changed_fields = {key for key in original.keys() | current.keys() if original.get(key) != current.get(key)}
    if changed_fields != ({field} if field else set()):
        raise ValueError(f"{name}: unexpected changed fields {changed_fields}")
    if field in {"methods", "diagnostics", None}:
        listed = [line.rsplit("\t", 2)[0] for line in table_lines(HERE / "known.tsv", KNOWN_HEADER)
                  if line.startswith(f"{name}\t{listing}\t")]
        if {line.rsplit("\t", 2)[0] for line in before} != set(listed):
            raise ValueError(f"{name}: control differs from the reviewed refusal cell")
    if field == "methods":
        expected = deepcopy(original[field])
        method, = (m for m in expected if m["method"] == ["StageTarget$", "use", "(Ljava/lang/String;)Ljava/lang/String;"])
        ref, = method["refs"]
        if ref[:4] != ["invokevirtual", "java/lang/String", "trim", "()Ljava/lang/String;"]:
            raise ValueError(f"{name}: unexpected control target {ref}")
        ref[2] = "intern"
        if expected != current[field]:
            raise ValueError(f"{name}: rendering changed outside the planted target")
    elif field == "diagnostics":
        if len(original[field]) != 1 or len(current[field]) != 2 or original[field] != current[field][:1]:
            raise ValueError(f"{name}: unexpected diagnostic siblings")
    elif field == "stderr" and original[field].removesuffix("old detail\n") + "new detail\n" != current[field]:
        raise ValueError(f"{name}: unexpected overflow transcript")
    elif field == "exit" and (original["exit"], current["exit"]) != (101, 1):
        raise ValueError(f"{name}: unexpected overflow exits")
    if field:
        try:
            judge_stages({old_stage}, {new_stage})
        except ValueError as exc:
            if not str(exc).startswith(f"stale stage observation: {name}\t"):
                raise
        else:
            raise AssertionError(f"{name}: accepted a changed stage")
    else:
        judge_stages({old_stage}, {new_stage})
    judge_known(before, after)
    print(f"{name}: stage and listed line unchanged after relocation")
