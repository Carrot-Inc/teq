"""Faults injected through the same record reader, command builder and judge as the table."""
from collections import Counter
from copy import deepcopy
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from table import ORACLE, OUT, ROOT, bound, capture, judge, load_records, pending, require, save


KINDS = ("missing", "malformed", "duplicate", "unknown-cell", "failed-process", "refusal-without-error",
         "accepted-with-error", "timed-out", "compiled-then-threw", "counts", "wrong-value", "js-std",
         "jvm", "interp", "listed-panic", "listed-record-changed", "accepted-run-fails", "listed-tail-changed",
         "exit0-with-error", "exit1-without-error", "option-dropped", "target-dropped", "oracle-version",
         "harmless-shift")


def self_test(teq, cells, oracles, listed):
    name = "inorder"
    one = {name: cells[name]}
    oracle, sha = oracles["scalac-jvm"][name]
    passed = Counter()

    def rejected(label, check, error):
        try:
            check()
        except ValueError as ex:
            require(error in str(ex), f"plant {label}: unexpected failure: {ex}")
        else:
            raise ValueError(f"plant {label} passed")
        passed[label] += 1

    with TemporaryDirectory(dir=OUT) as scratch:
        work = Path(scratch)
        records = work / "records"
        records.mkdir()
        path = records / f"{name}.scalac-jvm.json"

        def read():
            return load_records(one, "scalac-jvm", records)

        rejected("missing", read, "missing scalac-jvm record")
        path.write_text("{")
        rejected("malformed", read, str(path))
        save(path, oracle)
        extra = records / "other.scalac-jvm.json"
        save(extra, oracle)
        rejected("duplicate", read, "duplicate record")
        save(extra, dict(oracle, cell="other"))
        rejected("unknown-cell", read, "unknown cell")
        extra.unlink()
        bad = deepcopy(oracle)
        bad["compile"].update(exit=None, signal=9)
        save(path, bad)
        rejected("failed-process", read, "failed oracle process")

        refusal = deepcopy(oracles["scalac-jvm"]["localtostring"][0])
        refusal.update(cell=name, source_sha256=cells[name])
        bad = deepcopy(refusal)
        bad["compile"]["diagnostics"] = []
        save(path, bad)
        rejected("refusal-without-error", read, "inconsistent refusal")
        bad = deepcopy(oracle)
        bad["compile"]["diagnostics"] = refusal["compile"]["diagnostics"]
        save(path, bad)
        rejected("accepted-with-error", read, "inconsistent refusal")

        save(path, dict(oracle, version="0.0.0"))
        rejected("oracle-version", read, "wrong oracle version")

        wrapper = ROOT / "plant_teq.py"
        os.environ["PLANT_TEQ"] = str(Path(teq).resolve())
        os.environ["PLANT_LEG"] = "js"
        os.environ["PLANT_FAULT"] = "timeout"
        js, js_sha = oracles["scalajs"][name]
        slow = capture(wrapper, name, "js", cells[name], js_sha, work, limit=0.1)
        require((judge(slow, js) or "").startswith("timed out "), "timeout plant passed")
        passed["timed-out"] += 1

        actual = capture(teq, name, "interp", cells[name], sha, work)
        require(judge(actual, oracle) is None, "inorder@interp plant control failed")
        threw_oracle, threw_sha = oracles["scalac-jvm"]["orderthrow"]
        thrown = capture(teq, "orderthrow", "jvm", cells["orderthrow"], threw_sha, work)
        require(judge(thrown, threw_oracle) is None and any(line.startswith("threw ") for line in thrown["run"]["stdout"]),
                "orderthrow@jvm plant control failed")
        refusal.update(cell="orderthrow", source_sha256=cells["orderthrow"])
        require((judge(thrown, refusal) or "").startswith("accepted "), "run treated as refusal")
        passed["compiled-then-threw"] += 1

        def planted(fault, cell, leg):
            os.environ["PLANT_FAULT"] = fault
            os.environ["PLANT_LEG"] = leg
            expected, record_sha = oracles[ORACLE[leg]][cell]
            got = capture(wrapper, cell, leg, cells[cell], record_sha, work)
            return judge(got, expected)

        count_note = planted("counts", name, "interp")
        require(count_note and count_note.startswith(f"stdout line {len(oracle['run']['stdout'])}:"),
                "counts plant passed")
        passed["counts"] += 1

        wrong_value = deepcopy(oracle)
        wrong_value["run"]["stdout"][-2] = "0"
        save(path, wrong_value)
        expected_wrong, wrong_sha = read()[name]
        got = capture(teq, name, "interp", cells[name], wrong_sha, work)
        note = judge(got, expected_wrong)
        require(note and note.startswith("stdout line "), "wrong-value plant passed")
        passed["wrong-value"] += 1
        test = f"{name}@interp"
        wrong_value_list = {test: note}

        os.environ["PLANT_FAULT"] = "panic"
        for target in ("js-std", "jvm", "interp"):
            os.environ["PLANT_LEG"] = target
            for leg, oracle_leg in ORACLE.items():
                expected, record_sha = oracles[oracle_leg][name]
                if leg == target == "interp":
                    expected, record_sha = expected_wrong, wrong_sha
                got = capture(wrapper, name, leg, cells[name], record_sha, work)
                result = judge(got, expected)
                require((result or "").split()[:1] == (["panic"] if leg == target else []),
                        f"plant {target}: {name}@{leg}: {result}")
                if leg == target == "interp":
                    rejected("listed-panic", lambda: bound({test: result}, wrong_value_list), "listed as")
            passed[target] += 1

        changed = deepcopy(wrong_value)
        changed["compile"]["command"] += ["-verbose"]
        save(path, changed)
        expected, changed_sha = read()[name]
        got = capture(teq, name, "interp", cells[name], changed_sha, work)
        rejected("listed-record-changed", lambda: bound({test: judge(got, expected)}, wrong_value_list), "listed as")

        for label, fault, cell, leg in (("accepted-run-fails", "accepted-throw", "defaultarity", "interp"),
                                        ("listed-tail-changed", "tail", "explicit", "js")):
            test = f"{cell}@{leg}"
            old = listed[test]
            result = planted(fault, cell, leg)
            require(result is not None, f"{label}: {test} passed")
            if fault == "tail":
                require(pending.clean(result).rsplit(" [teq ", 1)[0] == old.rsplit(" [teq ", 1)[0],
                        f"{label}: {test} changed its first difference or oracle")
            else:
                require(result.startswith("accepted, run exit 3 [oracle "), f"{label}: {test}: {result}")
            rejected(label, lambda: bound({test: result}, {test: old}), "listed as")

        for label, cell, leg, kind in (
                ("exit0-with-error", "named", "js", "compile: exit 0 with an error"),
                ("exit1-without-error", "inorder", "js", "compile: exit 1 without an error"),
                ("option-dropped", "named", "js-std", "std: lean under --std=scala-library"),
                ("target-dropped", "named", "jvm", "refused: missing artifact")):
            result = planted(label, cell, leg)
            require(result and result.startswith(kind + " [oracle "), f"{label}: {cell}@{leg}: {result}")
            passed[label] += 1

        result = planted("harmless-shift", "named", "js")
        require(result is None, f"harmless-shift: named@js: {result}")
        passed["harmless-shift"] += 1

    print("eval-order: plants: " + ", ".join(f"{kind} {passed[kind]}" for kind in KINDS), flush=True)
    require(all(passed[kind] for kind in KINDS), "missing plant")
