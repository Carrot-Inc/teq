import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from bindings import Bindings, checked
from products import CLIENTS, PRODUCERS, PRODUCTS, pickle_fixture, prepare
from measure import (Failure, HERE, ROOT, LEGS, ORACLES, candidate, digest, load,
                     oracle, source_digest, sources, stage_records)

CELLS = """declarations accepted-overrides missing-override final-equality final-hash
final-identity final-synchronized override-getclass protected-clone protected-finalize
public-clone public-finalize boxed-monitor identity lookup-hit lookup-miss waits
getclass-types getclass-narrow getclass-explicit getclass-wide equals-overload operators strict
internal internal-cast hash-extension standins bottom nullable-equality synthesis exports shapes
universal-trait structural concat-pattern concat-any super-call java-parent""".split() + list(CLIENTS)
SAMPLE = {
    "declarations": ("interp",), "accepted-overrides": ("jvm",),
    "missing-override": ("interp",), "final-equality": ("jvm",),
    "protected-finalize": ("jvm", "library"), "public-clone": ("interp",),
    "boxed-monitor": ("jvm",), "identity": ("jvm", "lean"),
    "lookup-hit": ("lean",), "lookup-miss": ("interp",), "waits": ("jvm", "library"),
    "getclass-types": ("jvm",), "getclass-explicit": ("library",),
    "equals-overload": ("jvm",), "operators": ("lean",), "strict": ("jvm",),
    "internal": ("interp",), "hash-extension": ("lean",), "standins": ("lean", "interp"),
    "bottom": ("lean",), "synthesis": ("jvm",), "exports": ("lean",),
    "universal-trait": ("interp",), "structural": ("library",),
    "concat-pattern": ("lean",), "super-call": ("lean",), "java-parent": ("jvm", "library"),
    "product-hash": ("jvm", "interp"), "product-controls": ("lean", "library"),
}
ROW = "sort/members-any-object/PAGE.md"


def save(path, data):
    lines = [json.dumps(k) + ": " + json.dumps(data[k], ensure_ascii=False, sort_keys=True) for k in sorted(data)]
    path.write_text("{\n  " + ",\n  ".join(lines) + "\n}\n")


def save_bindings(path, records):
    # One call or body entry per line keeps a change at a call site readable.
    def render(value, depth):
        indent = "  " * depth
        if isinstance(value, dict) and value:
            rows = [json.dumps(k) + ": " + render(value[k], depth + 1) for k in sorted(value)]
            delimiters = "{}"
        elif isinstance(value, list) and value and depth <= 2:
            rows = [json.dumps(v, ensure_ascii=False, sort_keys=True) for v in value]
            delimiters = "[]"
        else:
            return json.dumps(value, ensure_ascii=False, sort_keys=True)
        return delimiters[0] + "\n" + indent + "  " + (",\n" + indent + "  ").join(rows) + "\n" + indent + delimiters[1]
    path.write_text(render(records, 0) + "\n")


def keys(d, expected):
    if not isinstance(d, dict) or set(d) != set(expected):
        raise Failure(f"expected keys {sorted(expected)}, got {sorted(d)}")


def validate(r):
    keys(r, ["phase", "status", "stdout", "diagnostics", "error"])
    phase, status = r["phase"], r["status"]
    if type(status) != int or not isinstance(r["stdout"], str) or not isinstance(r["error"], str):
        raise Failure("invalid process record")
    if not isinstance(r["diagnostics"], list):
        raise Failure("invalid diagnostics")
    for diag in r["diagnostics"]:
        if (not isinstance(diag, list) or len(diag) != 5 or diag[0] not in ("error", "warning", "migration warning")
                or not (diag[1] is None or isinstance(diag[1], str))
                or not all(type(x) is int and x >= 0 for x in diag[2:4])
                or not isinstance(diag[4], list) or not diag[4]
                or not (all(isinstance(s, str) for s in diag[4]) or
                        (diag[0] == "warning" and len(diag[4]) == 3 and diag[4][0] == "a summary"
                         and type(diag[4][1]) is int and isinstance(diag[4][2], str)))):
            raise Failure(f"invalid diagnostic {diag}")
    if phase == "run" and status == 0 and r["stdout"].strip() and not r["error"] and all(d[0] != "error" for d in r["diagnostics"]):
        return
    if phase in ("refused", "link-refused") and status == 1 and not r["stdout"] and not r["error"]:
        if any(d[0] == "error" for d in r["diagnostics"]):
            return
    if (phase, status) in (("runtime-error", 1), ("unsupported", 3)) and r["error"]:
        return
    raise Failure(f"invalid result {r}")


def read_oracles(path):
    records = load(path)
    calls = load(HERE / "oracle-calls.json")
    keys(calls, {f"{c}/{l}" for c in CELLS for l in ORACLES})
    keys(records, CELLS)
    for cell, pair in records.items():
        keys(pair, ORACLES)
        for leg, record in pair.items():
            keys(record, ["source", "observation", "codes", "bindings", "version"])
            if record["version"] != VERSIONS[leg]:
                raise Failure(f"{cell}/{leg}: unexpected oracle version {record['version']}")
            if record["bindings"] != digest(calls[f"{cell}/{leg}"]):
                raise Failure(f"{cell}/{leg}: oracle bindings changed")
            if record["source"] != source_digest(cell):
                raise Failure(f"{cell}: source differs from capture")
            if not isinstance(record["codes"], list) or not all(isinstance(s, str) and re.fullmatch(r"E[0-9]+", s) for s in record["codes"]):
                raise Failure(f"{cell}: invalid diagnostic codes")
            validate(record["observation"])
            if record["observation"]["phase"] not in ("run", "refused", "link-refused"):
                raise Failure(f"{cell}/{leg}: failed oracle process")
    return records


def difference(want, got):
    if want == got:
        return "pass"
    if got["phase"] in ("runtime-error", "unsupported"):
        return "wrong build" if want["phase"] == "refused" else got["phase"]
    if got["phase"] in ("refused", "link-refused") and want["phase"] in ("refused", "link-refused"):
        return "different refusal"
    if got["phase"] != want["phase"]:
        return "wrong refusal" if got["phase"] == "refused" else "wrong acceptance"
    if got["phase"] != "run":
        return "different refusal"
    if got["stdout"] != want["stdout"]:
        return "wrong value"
    return "different warning"


def listed_entry(kind, expected, actual, stages):
    return dict(kind=kind, row=ROW, oracle=digest(expected), observed=actual,
                candidate=digest(dict(observation=actual, stages=stages)))


def judge(expected, actual, listed, stages=()):
    validate(expected["observation"])
    validate(actual)
    kind = difference(expected["observation"], actual)
    if kind == "pass" and listed is None:
        return kind
    if kind != "pass" and listed == listed_entry(kind, expected, actual, stages):
        return kind
    raise Failure(f"{kind}, observed {actual}")


def standard_library():
    cache = Path(os.environ.get("COURSIER_CACHE", Path.home() / ".cache/coursier/v1"))
    lib = cache / "https/repo1.maven.org/maven2/org/scala-lang/scala-library/3.8.4/scala-library-3.8.4.jar"
    if not lib.is_file():
        raise Failure(f"missing {lib}")
    return lib


VERSIONS = {"scalac": "3.8.4", "scalajs": "1.22.0"}
# The majors the records were proved under: captured under 25, reproduced byte for byte under 22.
NODE_MAJORS = (22, 25)


def node_version(directory):
    version = checked(["node", "--version"], directory).strip()
    if version.partition(".")[0] not in {f"v{m}" for m in NODE_MAJORS}:
        raise Failure(f"node {version}: the suite's records are Node 22's and 25's")
    return version


def oracle_versions(directory):
    cmd = ["scala-cli", "--power", "run", "-S", "3.8.4", "--server=false", "--offline",
           "--workspace", directory / "versions"]
    versions = {
        "scalac": checked(cmd + ["-e", "println(scala.util.Properties.versionNumberString)"], directory).strip(),
        "scalajs": checked(cmd + ["--js", "--js-version", "1.22.0", "--js-cli-on-jvm",
                                  "-e", "println(scala.scalajs.LinkingInfo.linkerVersion)"], directory).strip(),
    }
    if versions != VERSIONS:
        raise Failure(f"unexpected oracle versions {versions}")
    return versions


def capture(cell, leg, scratch):
    directory = scratch / cell / leg
    directory.mkdir(parents=True)
    record = oracle(cell, leg, directory)
    observation = json.loads(json.dumps(record))
    validate(observation)
    commands = map(json.loads, (directory / "commands.jsonl").read_text().splitlines())
    stderr = next(row[3] for row in commands if row[0][0] == "scala-cli" and str(sources(cell)[0]) in row[0])
    codes = re.findall(r"-- \[(E\d+)\]", stderr)
    return cell, leg, dict(source=source_digest(cell), observation=observation, codes=codes)


def same_binding(key, expected, actual):
    if expected != actual:
        fields = [k for k in expected.keys() | actual.keys() if expected.get(k) != actual.get(k)]
        raise Failure(f"{key}: changed binding record ({', '.join(sorted(fields))})")


def capture_oracles(record_path, scratch):
    original = load(record_path)
    keys(original, CELLS)
    for pair in original.values():
        keys(pair, ORACLES)
    versions = oracle_versions(scratch)
    data = {cell: {} for cell in CELLS}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for cell, leg, rec in pool.map(lambda pair: capture(*pair, scratch), [(c, l) for c in CELLS for l in ORACLES]):
            old = original[cell][leg]
            before = old["observation"]
            after = rec["observation"]
            prior = before["diagnostics"]
            if (old.get("version", versions[leg]) != versions[leg]
                    or rec["source"] != old["source"] or rec["codes"] != old["codes"]
                    or after["diagnostics"][:len(prior)] != prior
                    or any(d[0] != "error" for d in after["diagnostics"][len(prior):])
                    or dict(after, diagnostics=prior) != before):
                raise Failure(f"{cell}/{leg}: captured observation changed: {rec}")
            data[cell][leg] = dict(rec, version=versions[leg])
    tooling = scratch / "oracle-tools"
    tooling.mkdir()
    reader = Bindings(None, tooling)
    calls = {}
    for cell, pair in data.items():
        for leg, record in pair.items():
            value = reader.oracle(cell, leg, scratch / cell / leg, record["observation"])
            calls[f"{cell}/{leg}"] = value
            record["bindings"] = digest(value)
    return data, calls


def main():
    parser = argparse.ArgumentParser()
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--record", action="store_true")
    modes.add_argument("--record-bindings", action="store_true")
    modes.add_argument("--sample", action="store_true")
    args = parser.parse_args()
    started = time.monotonic()
    keys({p.name: 1 for p in (HERE / "cases").iterdir()}, CELLS)
    out = ROOT / "out/root-members"
    out.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(dir=out))
    os.environ.pop("TEQ_THREADS", None)
    os.environ.setdefault("TEQ_CACHE_DIR", str(out / "cache"))
    print(f"root-members transcripts in {scratch.relative_to(ROOT)} (node {node_version(scratch)})", flush=True)
    record_path = HERE / "oracles.json"
    teq = Path(os.environ.get("TEQ", ROOT / "target/fast/teq")).resolve(strict=True)
    lib = standard_library()
    if args.record:
        oracles, oracle_calls = capture_oracles(record_path, scratch)
    else:
        oracles = read_oracles(record_path)
    pending = load(HERE / "listed.json")
    cases = {}
    for cell in CELLS:
        producers = PRODUCERS if cell in CLIENTS else [None]
        for producer in producers:
            counts = (1, 8) if producer or cell == "standins" else [1]
            for n in counts:
                for leg in LEGS:
                    key = f"{cell}/{leg}"
                    if producer:
                        key = f"{cell}/{producer}/{n}/{leg}"
                    elif n != 1:
                        key = f"{cell}/{n}/{leg}"
                    cases[key] = (cell, leg, producer, n)
    allowed = set(cases) | {k + "/pickle" for k in cases}
    if not isinstance(pending, dict) or not set(pending) <= allowed:
        raise Failure("unknown listed cell or leg")
    if not args.record:
        for key, entry in pending.items():
            keys(entry, ("kind", "row", "oracle", "observed", "candidate"))
            cell, leg, _, _ = cases[key.removesuffix("/pickle")]
            expected = oracles[cell]["scalajs" if leg in ("lean", "library") else "scalac"]
            validate(entry["observed"])
            kind = ("unreadable pickle" if key.endswith("/pickle")
                    else difference(expected["observation"], entry["observed"]))
            if (kind == "pass" or entry["kind"] != kind or entry["row"] != ROW
                    or entry["oracle"] != digest(expected) or not isinstance(entry["candidate"], str)
                    or not re.fullmatch("[0-9a-f]{64}", entry["candidate"])):
                raise Failure(f"{key}: invalid listed record")
    listed = {}

    reader = Bindings(teq, scratch)
    pins = None if args.record or args.record_bindings else load(HERE / "calls.json")
    links = {}
    products = {}
    for n in (1, 8):
        folder = scratch / f"workers-{n}"
        prepare(teq, folder, n)
        for producer in PRODUCERS:
            key = f"pickle/{producer}/{n}"
            products[producer, n] = folder / producer
            links[key] = reader.product(folder, producer)
            if n == 8:
                same_binding(key, links[f"pickle/{producer}/1"], links[key])
    if pins is not None:
        keys(pins, cases.keys() | links.keys())
    if args.sample:
        cases = {key: case for key, case in cases.items() if case[1] in SAMPLE.get(case[0], ())}
    differences = count = 0
    for key, (cell, leg, producer, n) in cases.items():
        directory = scratch / key
        directory.mkdir(parents=True)
        actual = candidate(teq, lib, cell, leg, directory, n, products.get((producer, n)))
        actual = json.loads(json.dumps(actual))
        expected = oracles[cell]["scalajs" if leg in ("lean", "library") else "scalac"]
        try:
            stages = stage_records(directory, products.get((producer, n)))
            if args.record:
                validate(actual)
                kind = difference(expected["observation"], actual)
                if kind != "pass":
                    listed[key] = listed_entry(kind, expected, actual, stages)
            else:
                kind = judge(expected, actual, pending.get(key), stages)
            record = reader.executable(cell, leg, directory, actual)
            links[key] = record
        except Failure as exc:
            raise Failure(f"{key}: {exc}") from exc
        print(key, kind, flush=True)
        count += 1
        differences += kind != "pass"
    reader.instantiated(links)
    previous = {}
    for key, (cell, leg, producer, n) in cases.items():
        record = links[key]
        entry = pending.get(key + "/pickle")
        if "reader" in record:
            expected = oracles[cell]["scalajs" if leg in ("lean", "library") else "scalac"]
            actual = record["reader"]
            validate(actual)
            listed[key + "/pickle"] = listed_entry("unreadable pickle", expected, actual,
                                                   [record.pop("reader_stage")])
            if not args.record and entry != listed[key + "/pickle"]:
                raise Failure(f"{key}: unreadable pickle {actual}")
            differences += 1
            print(f"{key}/pickle unreadable pickle")
        elif entry is not None:
            raise Failure(f"{key}: stale unreadable pickle entry")
        if n == 8:
            same_binding(key, previous[cell, leg, producer], record)
        previous[cell, leg, producer] = record
    if pins is not None:
        for key, record in links.items():
            same_binding(key, pins[key], record)
    if args.record:
        if set(listed) != set(pending):
            raise Failure(f"changed listed legs: {sorted(set(listed) ^ set(pending))}")
        for key, entry in listed.items():
            if (entry["kind"], entry["row"]) != (pending[key]["kind"], pending[key]["row"]):
                raise Failure(f"{key}: changed listed verdict: {entry['kind']}")
            if "candidate" in pending[key] and entry["candidate"] != pending[key]["candidate"]:
                raise Failure(f"{key}: changed candidate observation")
        save_bindings(HERE / "oracle-calls.json", oracle_calls)
        save(PRODUCTS / "scalac.json", pickle_fixture(scratch / "product-hash/scalac/oracle-library"))
        save(record_path, oracles)
        save(HERE / "listed.json", listed)
        print(f"root-members: recorded {len(CELLS)} cells on both oracles, {len(listed)} listed differences")
        return
    from plants import self_test, summary
    counts = self_test(reader, lib, scratch, oracles, pending, links)
    plant_summary = summary(counts)
    if args.record_bindings:
        save_bindings(HERE / "calls.json", links)
    nsel = sum(len(v.get("selections", [])) for v in links.values())
    ntypes = sum(len(v.get("instantiated", [])) for v in links.values())
    nins = sum(len(v.get("instructions", [])) for v in links.values())
    print(f"root-members: {nsel} pickle selections, {ntypes} instantiated calls, {nins} lowered instruction records")
    print(f"root-members: {count} legs as listed, {differences} differences ({time.monotonic()-started:.1f} s)")
    print(plant_summary)


if __name__ == "__main__":
    try:
        main()
    except (Failure, OSError, ValueError) as exc:
        sys.exit(f"root-members: FAIL: {exc}")
