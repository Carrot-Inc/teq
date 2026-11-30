"""Compare each JVM program with scalac at each worker count."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import COUNTS, HERE, OUT, cases, checked, judge, known_answers, read_answers, scala_library


def measure(binary, library, source, count, pads, work, limit=180):
    with TemporaryDirectory(dir=work) as cell:
        product, report = Path(cell) / "program.jar", Path(cell) / "diagnostics"
        args = [binary, "compiler", "build", "--target", "jvm", "--classpath", library, "-o", product, "--diagnostics", report]
        if count != "default":
            args += ["--threads", count]
        try:
            result = subprocess.run(args + [source] + (pads if count == "default" else []),
                                    capture_output=True, text=True, timeout=limit)
        except subprocess.TimeoutExpired:
            return "timeout", "build"
        if result.returncode:
            # A refusal is exit 1 and its first error whole, its continuation lines kept; scalac's column is zero-based.
            errors = [json.loads(l) for l in report.read_text().splitlines()] if report.exists() else []
            first = next((d for d in errors if d.get("severity") == "error"), None)
            if result.returncode == 1 and first is not None:
                file = None if first.get("file") and Path(first["file"]).resolve() == source else first.get("file")
                col = first.get("col") or 1
                return "refused", {"exit": 1, "error": [file, first.get("line") or 0, col - 1, first["message"].split("\n")]}
            return "crash", result.returncode
        if not product.is_file():
            raise ValueError(f"{source.stem} {count}: build exited 0 without a jar")
        run = checked(["java", "-XX:-UsePerfData", "-cp", os.pathsep.join(map(str, (product, library))), "TeqMain"], 30)
        return "output", run.stdout


def check(reference, observations, known, selected, sources):
    answers = read_answers(reference, sources, oracle=True)
    wanted = {(name, count) for name in selected for count in COUNTS}
    measured = read_answers(observations, wanted)
    listed = known_answers(known, sources)
    return judge(answers, measured, listed)


def padding(work):
    """Four units past 512 KiB together, none of them half the whole: the default count's parallel typer."""
    pads = [Path(work, f"WorkerPad{k}.scala") for k in range(4)]
    for k, pad in enumerate(pads):
        pad.write_text(f"object WorkerPad{k}\n//{' ' * 131072}\n")
    return pads


def run(sample):
    sources = cases()
    selected = list(sources)[::10] if sample else list(sources)
    binary = Path(os.environ.get("TEQ", "target/release/teq")).resolve(strict=True)
    library = scala_library()
    jobs = int(os.environ.get("JOBS", "4"))
    OUT.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=OUT) as work:
        pads = padding(work)
        pad_sizes = [p.stat().st_size for p in pads]
        for name in selected:
            sizes = [*pad_sizes, sources[name].stat().st_size]
            if sum(sizes) < 512 * 1024 or max(sizes) * 2 > sum(sizes):
                raise ValueError(f"{name}: padding does not reach the automatic parallel typer")
        def one(key):
            name, count = key
            kind, value = measure(binary, library, sources[name], count, pads, work)
            return f"{name}\t{count}\t{kind}\t{json.dumps(value)}\n"
        records = Path(work, "measured.tsv")
        with ThreadPoolExecutor(max_workers=jobs) as pool, records.open("w") as out:
            out.writelines(pool.map(one, ((name, count) for name in selected for count in COUNTS)))
        unequal = check(HERE / "scalac.tsv", records, HERE / "known.tsv", selected, sources)
    print(f"worker-count: {len(selected)} cases at 1, 2, 4, 8 and default; "
          f"{len(selected) - unequal} equal, {unequal} listed unequal, 0 unexpected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    for option in ("--sample", "--whole", "--self-test"):
        mode.add_argument(option, action="store_true")
    args = parser.parse_args()
    try:
        from selftest import selftest
        selftest(check, measure)
        if not args.self_test:
            run(args.sample)
    except subprocess.CalledProcessError as error:
        sys.exit(f"FAIL worker-count: {error}\n{error.stderr}")
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        sys.exit(f"FAIL worker-count: {error}")
