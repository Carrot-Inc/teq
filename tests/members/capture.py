"""Record check and execution under Scala 3.8.4. Publish only a complete capture."""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from corpus import ADAPTATION, EXPECTED, HEADER, ROOT, cases, legs, main_class, sources

sys.path.insert(0, str(ROOT / "tests/scala3-typing"))
from harness import SUMMARY_COUNT, scalac_diagnostics
from run import read_records


def compile_group(files, work, name, library):
    command = ["scala-cli", "compile", "-S", "3.8.4", "--server=false", "--workspace",
               work / name, "-color:never", "--print-class-path", *files]
    if library:
        command += ["--classpath", library]
    # Scalac's recursion diagnostic prints the searches on the JVM stack.
    # Fix its stack size and use synchronous first-tier compilation to repeat that trace.
    options = os.environ.get("JAVA_TOOL_OPTIONS", "")
    env = dict(os.environ, JAVA_TOOL_OPTIONS=(
        options + " -Xss2m -XX:TieredStopAtLevel=1 -Xbatch -XX:ActiveProcessorCount=2").strip())
    proc = subprocess.run(command, capture_output=True, text=True, timeout=180, cwd=work, env=env)
    # A right-aligned source line number is another spelling of the numbered gutter.
    rendered = re.sub(r"^ +(\d+ \|)", r"\1", proc.stderr, flags=re.M)
    diags = []
    boxes = []
    for line in rendered.splitlines():
        if SUMMARY_COUNT.fullmatch(line):
            diags.extend(scalac_diagnostics("\n".join(boxes)))
            boxes.clear()
            diags.append(("warning", None, 0, 0, (line,)))
        else:
            boxes.append(line)
    diags.extend(scalac_diagnostics("\n".join(boxes)))
    if any((file and not column) or not msg for _, file, _, column, msg in diags):
        raise ValueError(f"incomplete diagnostic: {proc.stderr}")
    errors = sum(d[0] == "error" for d in diags)
    refused = errors > 0
    if refused and not re.search(rf"^{errors} errors? found$", rendered, re.M):
        raise ValueError(f"incomplete scalac refusal: {proc.stderr}")
    if proc.returncode != int(refused) or (refused and "Compilation failed" not in proc.stderr):
        raise ValueError(f"scalac exited {proc.returncode}: {proc.stderr}")
    return proc.stdout.strip(), diags, refused


def record(case, scratch):
    work = scratch / case.name
    work.mkdir()
    lib, client = sources(case)
    cp, diags, refused = "", [], False
    if lib:
        cp, diags, refused = compile_group(lib, work, "library", "")
    if not refused:
        cp, more, refused = compile_group(client, work, "client", cp)
        diags.extend(more)
    output = ""
    main = main_class(client)
    if main and not refused:
        r = subprocess.run(["java", "-cp", cp, main], cwd=work, text=True,
                           capture_output=True, timeout=60)
        if r.returncode:
            raise ValueError(f"oracle main exited {r.returncode}: {r.stderr}")
        output = r.stdout
    return [(case.name, leg, "refuse" if refused else "accept", diags,
             "" if leg == "check" else output) for leg in legs(case)]


def main(adaptation_only=False):
    start = time.monotonic()
    inventory = cases()
    selected = [c for c in inventory if c.parent == ADAPTATION] if adaptation_only else inventory
    scratch = ROOT / "out/members"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        rows = []
        failed = False
        with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("MEMBERS_JOBS", 4))) as pool:
            futures = {pool.submit(record, case, Path(tmp)): case for case in selected}
            for future in concurrent.futures.as_completed(futures):
                case = futures[future]
                try:
                    rows.extend(future.result())
                except (OSError, ValueError, subprocess.SubprocessError) as e:
                    print(f"{case.name}: recorder failed: {e}", file=sys.stderr, flush=True)
                    failed = True
        if failed:
            return 1
        output = Path(tmp) / "expected.tsv"
        lines = ["\t".join((case, leg, verdict, json.dumps(diagnostics), json.dumps(stdout)))
                 for case, leg, verdict, diagnostics, stdout in rows]
        if adaptation_only:
            selected_names = {case.name for case in selected}
            lines.extend(line for line in EXPECTED.read_text().splitlines()
                         if not line.startswith("#") and line.partition("\t")[0] not in selected_names)
        output.write_text(HEADER + "\n" + "\n".join(sorted(lines)) + "\n")
        read_records(output, {f"{case.name}/{leg}" for case in inventory for leg in legs(case)})
        output.replace(EXPECTED)
    print(f"scalac 3.8.4: recorded {len(rows)} cells for {len(selected)} cases in {time.monotonic()-start:.1f}s")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("section", nargs="?", choices=("adaptation",))
    sys.exit(main(parser.parse_args().section == "adaptation"))
