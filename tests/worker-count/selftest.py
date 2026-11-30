import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import COUNTS, OUT, checked


def selftest(check, measure):
    OUT.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        oracle, observed, known = (work / name for name in ("scalac.tsv", "measured.tsv", "known.tsv"))
        names = ["c1"]
        reference = 'c1\toutput\t"ok\\n"\n'
        rows = [f"c1\t{n}\t" + reference.split("\t", 1)[1] for n in COUNTS]
        known.write_text("")

        def compare(ref=reference, records=rows):
            oracle.write_text(ref)
            observed.write_text("".join(records))
            return check(oracle, observed, known, names, names)

        def red(words, what, **kw):
            try:
                compare(**kw)
            except ValueError as error:
                if words not in str(error):
                    raise
            else:
                raise ValueError(what)

        if compare() != 0:
            raise ValueError("self-test: equal control")
        plants = [
            ("missing", rows[1:]),
            ("malformed", [rows[0].replace("output", "unknown"), *rows[1:]]),
            ("duplicate", [*rows, rows[0]]),
            ("unknown", [rows[0].replace("c1", "c2"), *rows[1:]]),
            ("expected", [rows[0].replace("ok", "wrong"), *rows[1:]]),
        ]
        for reason, records in plants:
            try:
                compare(records=records)
            except ValueError as error:
                if reason in str(error):
                    continue
                raise
            raise ValueError(f"self-test accepted {reason} record")

        # A failed oracle or JVM harness aborts measurement. Only a teq build can have a crash or timeout record.
        for command, limit, failure in [
            ("import time; time.sleep(10)", 0.1, subprocess.TimeoutExpired),
            ("import sys; sys.exit(7)", 5, subprocess.CalledProcessError),
        ]:
            try:
                checked([sys.executable, "-c", command], limit)
            except failure:
                pass
            else:
                raise ValueError("self-test accepted failed process")
        for command, kind, value in (("exec sleep 10", "timeout", "build"), ("exit 7", "crash", 7)):
            fake = work / "compiler"
            fake.write_text("#!/bin/sh\n" + command + "\n")
            fake.chmod(0o755)
            actual = measure(fake, "library", work / "c1.scala", "1", [], work, limit=0.1)
            if actual != (kind, value):
                raise ValueError(f"self-test: expected {kind}, got {actual}")
            field = f"{kind}\t{json.dumps(value)}\n"
            red("malformed", f"self-test accepted oracle {kind}", ref="c1\t" + field)
            # The review's first reproducer: a listing never turns an abnormal end into a pass, and unlisted it is red.
            known.write_text("c1\tplanted\t1\t" + field.rstrip("\n") + "\t" + reference.split("\t", 1)[1])
            red('malformed', 'self-test accepted a listed abnormal end', records=["c1\t1\t" + field, *rows[1:]])
            known.write_text("")
            red('ended abnormally', 'self-test accepted an abnormal end', records=["c1\t1\t" + field, *rows[1:]])
        # A case listed as an output whose compiler crashes instead is red: the list names the very kind (rule 7).
        known.write_text('c1\tplanted\t1\toutput\t"listed\\n"\t' + reference.split("\t", 1)[1])
        red("c1 1: the compiler ended abnormally", "self-test accepted a crash under a listed output", records=["c1\t1\tcrash\t101\n", *rows[1:]])
        # A listed answer is bound to the scalac record it was listed against.
        red('listed against', 'self-test accepted a changed record under a listing', ref='c1\toutput\t"changed\\n"\n', records=['c1\t1\toutput\t"listed\\n"\n', *rows[1:]])
        # The review's second reproducer: a refusal is its exit status and its first error whole, continuation lines kept.
        scalac_error = {"exit": 1, "error": [None, 2, 18, ['Found:    ("wrong" : String)', "Required: Int"]]}
        teq_error = {"exit": 1, "error": [None, 2, 18, ['Found:    "wrong"', "Required: Int"]]}
        corrupted = {"exit": 1, "error": [None, 2, 18, ['Found:    "wrong"', "Required: Boolean"]]}
        known.write_text(f"c1\tplanted\tall\trefused\t{json.dumps(teq_error)}\trefused\t{json.dumps(scalac_error)}\n")
        refusal_ref = f"c1\trefused\t{json.dumps(scalac_error)}\n"
        if compare(ref=refusal_ref, records=[f"c1\t{n}\trefused\t{json.dumps(teq_error)}\n" for n in COUNTS]) != 1:
            raise ValueError("self-test lost a listed refusal")
        red('expected', 'self-test accepted a refusal with another continuation line', ref=refusal_ref, records=[f"c1\t{n}\trefused\t{json.dumps(corrupted)}\n" for n in COUNTS])
        red('malformed', 'self-test accepted a refusal record without its exit status', ref=f"c1\trefused\t{json.dumps(dict(scalac_error, exit=None))}\n")
        known.write_text("")
        # Each count reaches the compiler: one failing only under `--threads 8` turns that leg red.
        fake.write_text('#!/bin/sh\ncase " $* " in *" --threads 8 "*) exit 7;; esac\nexit 5\n')
        if [measure(fake, "library", work / "c1.scala", n, [], work)[1] for n in ("8", "4")] != [7, 5]:
            raise ValueError("self-test: --threads 8 did not reach the compiler")
        red("c1 8: the compiler ended abnormally", "self-test accepted a failure under --threads 8", records=[*rows[:3], 'c1\t8\tcrash\t7\n', rows[4]])
    print("worker-count self-test: missing, malformed, duplicate, unknown, wrong value, timeout and failure rejected; "
          "a listed or unlisted abnormal end, a changed record under a listing, a crash under a listed output, a refusal's other "
          "continuation line or missing exit status and a failure under one count rejected")


if __name__ == "__main__":
    from run import check, measure
    selftest(check, measure)
