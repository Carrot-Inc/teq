"""Compare term references from independent compilations of each program."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from compare import Record, judge, pending_cells
from plants import self_test
from trees import Invalid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scala3-typing"))
from harness import scalac_diagnostics, teq_diagnostics


ROOT = Path("tests/ref-form")
CLIENT = ROOT / "client"
OUT = Path("out/ref-form")


@dataclass(frozen=True)
class Case:
    name: str
    cls: str
    read: str
    cells: tuple

    @property
    def sources(self):
        return sorted((ROOT / "cases" / self.name).glob("*.scala"))

    @property
    def fixture(self):
        return ROOT / "cases" / self.name / "C.tasty"


def cases():
    with open(ROOT / "cases.tsv") as f:
        rows = [Case(r["case"], r["class"], r["read"], tuple(r["cells"].split(",")))
                for r in csv.DictReader(f, delimiter="\t")]
    names = {c.name for c in rows}
    directories = {p.name for p in (ROOT / "cases").iterdir() if p.is_dir()}
    if not names or len(names) != len(rows) or names != directories:
        raise ValueError("case directories and inventory disagree")
    for c in rows:
        if not c.sources or len(set(c.cells)) != len(c.cells) or c.read not in {
            "reference", "eta-callee", "references", "body"
        }:
            raise ValueError(f"invalid case {c.name}")
    return rows


def process(command, env=None, seconds=60):
    return subprocess.run(["timeout", "-k", "5", str(seconds), *command],
                          capture_output=True, text=True, env=env)


def scalac(sources, dest, cp=()):
    dest.mkdir(parents=True)
    opts = ["--classpath", os.pathsep.join(map(str, cp))] if cp else []
    return process(["scala-cli", "compile", "-S", "3.8.4", "--server=false", "--jvm", "system",
                    "--workspace", dest.parent / "workspace", "-color:never", "-sourceroot", Path.cwd(),
                    *sources, "-d", dest, *opts])


def detail(result):
    return (result.stderr or result.stdout).strip() or f"exit {result.returncode}"


def inconsistent_exit(result, diagnostics):
    errors = any(d[0] == "error" for d in diagnostics(result.stderr + "\n" + result.stdout))
    if result.returncode == 0 and errors:
        return "exit 0 with an error diagnostic"
    if result.returncode == 1 and not errors:
        return "exit 1 without an error diagnostic"
    return ""


def oracle_error(result, product):
    return (inconsistent_exit(result, scalac_diagnostics)
            or (detail(result) if result.returncode else "")
            or ("" if product.is_file() else f"missing {product.name}"))


def record(corpus, work, workers):
    def capture(c):
        dest = work / c.name / "classes"
        result = scalac(c.sources, dest)
        return c, dest / (c.cls + ".tasty"), result

    files = []
    missing = 0
    with ThreadPoolExecutor(workers) as pool:
        for c, product, result in pool.map(capture, corpus):
            if reason := oracle_error(result, product):
                print(f"{c.name}: no oracle for {', '.join(c.cells)}: {reason}", flush=True)
                missing += len(c.cells)
            else:
                files.append((product, c.fixture))
    dest = work / "client" / "classes"
    result = scalac([CLIENT / "Lib.scala"], dest)
    if reason := oracle_error(result, dest / "lib/Lib.tasty"):
        print(f"client control: no oracle: {reason}")
        missing += 1
    else:
        files.extend((p, CLIENT / "fixture" / p.relative_to(dest)) for p in dest.rglob("*") if p.is_file())
    if not missing:
        for src, dst in files:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
    print(f"record: {len(corpus)} cases and client library, {missing} cells with no oracle")
    return 2 if missing else 0


def inventory(dest):
    return {p.relative_to(dest): p.read_bytes() for p in dest.rglob("*") if p.is_file()}


def compile_products(args, sources, work):
    products = {}
    errors = {}
    for threads in (1, 8):
        dest = work / str(threads)
        dest.mkdir(parents=True)
        result = process([args.teq, "compiler", "check", "--no-cache", "--std=scala-library",
                          "--classpath", args.library, "--products", dest, "--threads", str(threads), *sources],
                         env={**os.environ, "TEQ_TYPER_THRESHOLD": "0"},
                         seconds=int(os.environ.get("REF_FORM_CELL_SECONDS", 60)))
        mismatch = inconsistent_exit(result, teq_diagnostics)
        if result.returncode or mismatch:
            code = result.returncode
            if code in (125, 126, 127):
                raise Invalid(f"cannot run teq: {detail(result)}")
            if code == 124:
                reason = "compiler timeout"
            elif "panicked at" in detail(result):
                reason = "compiler panic"
            elif code < 0 or 128 < code < 193:
                reason = f"compiler signal {abs(code) if code < 0 else code-128}"
            elif mismatch:
                reason = "compiler " + mismatch
            elif code == 1:
                reason = "compiler refusal"
            else:
                reason = f"compiler exit {code}"
            errors[threads] = reason
            print(f"{work.name} --threads {threads}: {reason} {detail(result)}", flush=True)
        products[threads] = dest
    count = 0
    if errors:
        error = ", ".join(f"--threads {n}: {v}" for n, v in errors.items())
    else:
        one, eight = (inventory(p) for p in products.values())
        changed = [str(p) for p in sorted(one.keys() | eight.keys()) if one.get(p) != eight.get(p)]
        if not any(p.suffix == ".tasty" for p in one):
            raise Invalid(f"{work.name}: no TASTy products")
        count = len(one)
        error = "different " + ", ".join(changed) if changed else ""
    failure = errors.get(args.workers, "")
    return products[args.workers], failure, (work.name, count, error)


def collect_case(args, c, work):
    dest, failure, byte_result = compile_products(args, c.sources, work / c.name)
    records = []
    for side, path in (("scalac", c.fixture), ("teq", dest / (c.cls + ".tasty"))):
        error = dump = ""
        status = 0
        compiler_failure = failure if side == "teq" else ""
        if not compiler_failure:
            if not path.is_file():
                error = f"missing {path.name}"
            else:
                result = process([args.teq, "tasty", "--trees", path])
                status, dump = result.returncode, result.stdout
                error = detail(result) if status else ""
        records.extend(Record(c.name, k, side, dump, error, compiler_failure, status) for k in c.cells)
    return records, byte_result


def client(args, work):
    dest, failure, byte_result = compile_products(args, [CLIENT / "Lib.scala"], work / "client")
    if args.no_client:
        return None, byte_result
    shape = work / "shape" / "classes"
    result = scalac([CLIENT / "Shape.scala"], shape)
    if reason := inconsistent_exit(result, scalac_diagnostics) or (detail(result) if result.returncode else ""):
        raise Invalid(f"Shape compilation failed: {reason}")
    cells = {}
    for name, src, cp in (("control", "MacroClient", [CLIENT / "fixture", shape]),
                          ("macro", "MacroClient", [dest, shape]), ("ordinary", "Ordinary", [dest])):
        if name != "control" and failure:
            cells[name] = "fail", failure
            continue
        result = scalac([CLIENT / (src + ".scala")], work / name / "classes", cp)
        output = result.stdout + result.stderr
        info = next((line.partition("|")[2].strip() for line in output.splitlines() if "| " in line and "Typed(" in line), "")
        if mismatch := inconsistent_exit(result, scalac_diagnostics):
            cells[name] = "invalid", mismatch
        elif result.returncode == 0:
            cells[name] = "pass", info
        elif result.returncode == 1 and output.count("[E007]") == 1 and "1 error found" in output:
            mismatch = re.search(r"Found:\s*(\([^\n]+\))\s*\n[^\n]*Required:\s*(\([^\n]+\))", output)
            if mismatch:
                cells[name] = "fail", f"E007 Found: {mismatch[1]} Required: {mismatch[2]}"
            else:
                cells[name] = "fail", detail(result)
        else:
            cells[name] = "invalid", detail(result)
    return cells, byte_result


def run(args, corpus, work):
    if not args.teq.is_file():
        raise Invalid(f"missing teq: {args.teq}")
    if not args.library.is_file():
        raise Invalid(f"missing scala-library jar: {args.library}")
    if args.update and args.no_client:
        raise Invalid("board update requires the client")
    records, byte_results = [], []
    with ThreadPoolExecutor(args.workers) as pool:
        for rows, byte_result in pool.map(lambda c: collect_case(args, c, work), corpus):
            records.extend(rows)
            byte_results.append(byte_result)
    clients, lib_bytes = client(args, work)
    byte_results.append(lib_bytes)
    pending = pending_cells()

    def check(rows, verbose=True):
        return judge(corpus, rows, pending, byte_results, clients, verbose=verbose, update=args.update,
                     relist={tuple(name.split("/")) for name in args.relist})

    status = check(records)
    if status == 0 and args.self_test:
        return self_test(records, check, process, args.teq, args.library)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("teq", type=Path)
    parser.add_argument("library", type=Path)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--record", action="store_true")
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--relist", nargs="+", default=[], metavar="CASE/CELL",
                       help="bind the named pending entries to this run")
    parser.add_argument("--workers", type=int, choices=(1, 8), default=1)
    parser.add_argument("--no-client", action="store_true")
    parser.add_argument("--update", action="store_true")
    args = parser.parse_args()
    corpus = cases()
    OUT.mkdir(parents=True, exist_ok=True)
    if args.record:
        # Inlined source positions in the products contain scala-cli's workspace path.
        work = OUT / "record"
        work.mkdir()
        try:
            return record(corpus, work, args.workers)
        finally:
            shutil.rmtree(work)
    with tempfile.TemporaryDirectory(dir=OUT) as scratch:
        work = Path(scratch)
        return run(args, corpus, work)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        sys.exit(2)
