from collections import Counter
import copy
import json
import os
import sys
from unittest.mock import patch

from products import PRODUCTS, produce, restore
from measure import Failure, HERE, candidate, load, oracle, run, runtime, stage_records
from suite import judge, node_version, read_oracles, save, same_binding


def must_fail(label, check, reason=None):
    try:
        check()
    except Failure as exc:
        if reason and reason not in str(exc):
            raise Failure(f"{label}: expected {reason}, got {exc}") from exc
        return
    raise Failure(f"plant escaped: {label}")


def self_test(reader, lib, directory, oracles, pending, bindings):
    (directory / "real-compiler").symlink_to(reader.teq)

    def wrapper(label):
        path = directory / label
        path.symlink_to(HERE / "compiler-plant.py")
        return path

    counts = Counter()

    def held(kind, label):
        counts[kind] += 1
        print("root-members plant:", label)

    path = directory / "mutated.json"
    for damage in ("missing", "malformed", "duplicate", "unknown", "version"):
        data = copy.deepcopy(oracles)
        if damage == "missing":
            del data["identity"]["scalajs"]
        if damage == "malformed":
            data["identity"]["scalac"]["observation"]["status"] = "0"
        if damage == "unknown":
            data["identity"]["extra"] = data["identity"]["scalac"]
        if damage == "version":
            data["identity"]["scalajs"]["version"] = "1.21.0"
        save(path, data)
        if damage == "duplicate":
            path.write_text('{"identity": {},' + path.read_text()[1:])
        must_fail(damage, lambda: read_oracles(path))
        held(damage, damage + " oracle rejected")

    fixture = PRODUCTS / "scalac.json"
    tasty = json.dumps(load(fixture)["RootCalls.tasty"])
    path.write_text('{"RootCalls.tasty":' + tasty + ',' + fixture.read_text().lstrip()[1:])
    reason = "duplicate key RootCalls.tasty"
    must_fail("duplicate-product", lambda: restore(path, directory), reason)
    held("duplicate-product", f"duplicate-product: {reason}")

    wrapper("node")
    reason = "node v24.11.1: the suite's records are Node 22's and 25's"
    with patch.dict(os.environ, PATH=str(directory) + os.pathsep + os.environ["PATH"]):
        must_fail("node-major", lambda: node_version(directory), reason)
    held("node-major", f"node-major: {reason}")

    wrapper("scala-cli")
    with patch.dict(os.environ, PATH=str(directory) + os.pathsep + os.environ["PATH"]), \
            patch("measure.run", lambda args, dest: run(args, dest, .05)):
        must_fail("oracle timeout", lambda: oracle("identity", "scalajs", directory), "timed out")
    held("oracle-timeout", "oracle timeout rejected")
    must_fail("harness timeout", lambda: run([sys.executable, "-c", "import time; time.sleep(2)"], directory, .05))
    held("harness-timeout", "harness timeout rejected")
    failed = run([sys.executable, "-c", "print(11); raise SystemExit(1)"], directory)
    must_fail("failed program", lambda: runtime(failed, []))
    held("failed-program", "failed program rejected")

    expected = oracles["identity"]["scalac"]

    def client(label, leg, cell="identity", n=1, product=None):
        dest = directory / ("plant-" + label)
        dest.mkdir()
        return candidate(compiler, lib, cell, leg, dest, n, product)

    def producer(label, n):
        dest = directory / ("plant-" + label)
        dest.mkdir()
        produce(compiler, dest, n)

    for leg in ("library", "jvm", "interp"):
        label = "see-" + leg
        compiler = wrapper(label)
        must_fail(label, lambda: client(label, leg), "exited 77")
        if run([compiler, "--version"], directory).returncode:
            raise Failure(f"{label}: wrapper failed to forward its control")
        held(label, f"{label}: exit 77")

    for label, n, problem in (("strip-threads", 8, "absent"), ("raise-threads", 1, "present")):
        compiler = wrapper(label)
        for role in ("producer", "client"):
            plant = f"{label}-{role}"
            check = (lambda: producer(plant, n)) if role == "producer" else (
                lambda: client(plant, "jvm", "product-controls", n, directory / f"workers-{n}/new"))
            reason = f"{role} --threads {n}: workers section {problem}"
            must_fail(plant, check, reason)
            held(label, f"{plant}: {reason}")

    compiler = wrapper("strip-products")
    reason = "producer --products: missing product manifest"
    must_fail("strip-products", lambda: producer("strip-products", 1), reason)
    held("strip-products", reason)

    compiler = wrapper("strip-std")
    cell = "protected-finalize"
    dest = directory / "plant-strip-std"
    got = json.loads(json.dumps(client("strip-std", "library", cell)))
    must_fail("strip-std", lambda: judge(oracles[cell]["scalajs"], got, pending[cell + "/library"],
                                         stage_records(dest, None)), "different refusal")
    held("strip-std", "strip --std=scala-library: protected-finalize/library changed from run to refusal")

    compiler = wrapper("strip-target")
    must_fail("strip-target", lambda: client("strip-target", "jvm"), "ClassNotFoundException: TeqMain")
    held("strip-target", "strip --target jvm: ClassNotFoundException: TeqMain")
    compiler = wrapper("strip-interp")
    must_fail("strip-interp", lambda: client("strip-interp", "interp"), "teq: no verb")
    held("strip-interp", "strip interp: exit 2, teq: no verb")

    for label, leg, cell, reason in (
        ("value", "interp", "identity", "wrong value"),
        ("crash", "lean", "identity", "exited 101"),
        ("error-at-zero", "lean", "exports", "exited 0"),
        ("no-error-at-one", "interp", "identity", "exited 1"),
        ("second-error", "lean", "exports", "different refusal"),
        ("stderr", "lean", "exports", "different refusal"),
    ):
        compiler = wrapper(label)
        def check():
            actual = json.loads(json.dumps(client(label, leg, cell)))
            dest = directory / ("plant-" + label)
            judge(oracles[cell]["scalac" if leg == "interp" else "scalajs"], actual,
                  pending.get(cell + "/" + leg), stage_records(dest, None))
        must_fail(label, check, reason)
        held(label, f"{label}: {reason}")

    refused = oracles["final-identity"]["scalac"]
    entry = pending["exports/lean"]
    stale = dict(oracles["exports"]["scalajs"], codes=[])
    compiler = reader.teq
    actual = json.loads(json.dumps(client("control", "lean", "exports")))
    stages = stage_records(directory / "plant-control", None)
    judge(oracles["exports"]["scalajs"], actual, entry, stages)
    must_fail("stale digest", lambda: judge(stale, actual, entry, stages))
    held("stale-digest", "stale oracle digest rejected")

    refused = refused["observation"]
    must_fail("oracle exit", lambda: judge(dict(expected, observation=dict(refused, status=0)), refused, None))
    held("oracle-exit", "oracle exit rejected")
    truncated = copy.deepcopy(refused)
    truncated["diagnostics"][0][4].pop()
    must_fail("oracle diagnostic", lambda: judge(dict(expected, observation=truncated), refused, None))
    held("oracle-diagnostic", "truncated oracle diagnostic rejected")

    cell = "product-controls"
    label = "source-substituted"
    compiler = wrapper(label)
    actual = client(label, "interp", cell, product=directory / "workers-1/new")
    reason = "interp: phases reported 14 source lines, expected 7"
    must_fail(label, lambda: reader.executable(cell, "interp", directory / ("plant-" + label), actual), reason)
    held(label, f"{label}: {cell}/new/1/interp: {reason}")

    cell = "structural"
    label = "reflective-name"
    compiler = wrapper(label)
    dest = directory / ("plant-" + label)
    actual = json.loads(json.dumps(client(label, "library", cell)))
    key = cell + "/library"
    judge(oracles[cell]["scalajs"], actual, pending[key], stage_records(dest, None))
    record = reader.executable(cell, "library", dest, actual)
    reader.instantiated({dest.name: record})
    reason = f"{key}: changed binding record (instructions)"
    must_fail(label, lambda: same_binding(key, bindings[key], record), reason)
    held(label, f"{label}: {reason}")

    cell = "super-call"
    oracle_record = oracles[cell]["scalajs"]
    control = bindings[cell + "/lean"]
    for label in ("retargeted", "dropped", "body", "comment-line"):
        compiler = wrapper(label)
        actual = json.loads(json.dumps(client(label, "lean", cell)))
        dest = directory / ("plant-" + label)
        if label == "body":
            must_fail(label, lambda: judge(oracle_record, actual, None), "wrong value")
        else:
            record = reader.executable(cell, "lean", dest, actual)
            if label == "comment-line":
                judge(oracle_record, actual, None)
                reader.instantiated({dest.name: record})
                same_binding(label, control, record)
            else:
                must_fail(label, lambda: same_binding(label, {"instructions": control["instructions"]},
                                                      {"instructions": record["instructions"]}))
                if label == "retargeted":
                    judge(oracle_record, actual, None)
                    must_fail(label, lambda: same_binding(label, {"bodies": control["bodies"]},
                                                          {"bodies": record["bodies"]}))
        held(label, f"{label}: " + ("same full record" if label == "comment-line" else "binding change rejected"))
    return counts


def summary(counts):
    kinds = """missing malformed duplicate unknown version oracle-timeout harness-timeout failed-program
               see-library see-jvm see-interp strip-threads raise-threads strip-products strip-std strip-target
               strip-interp value crash error-at-zero no-error-at-one second-error stderr stale-digest oracle-exit
               oracle-diagnostic retargeted dropped body comment-line reflective-name source-substituted
               duplicate-product node-major""".split()
    if any(counts[k] <= 0 for k in kinds):
        raise Failure(f"missing self-test plant: {counts}")
    return "root-members self-test: " + ", ".join(f"{k} {counts[k]}" for k in kinds)
