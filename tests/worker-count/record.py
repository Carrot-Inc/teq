"""Record the worker-count programs with scalac 3.8.4, one compiler JVM for the batch."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import HERE, OUT, cases, checked, read_answers, scala_library


def record():
    sources = cases()
    OUT.mkdir(parents=True, exist_ok=True)
    library = scala_library()
    with TemporaryDirectory(dir=OUT) as work:
        checked([
            "scala-cli", "--power", "run", "-S", "3.8.4", "--server=false", "--jvm", "system",
            "--workspace", str(Path(work, "workspace")), "--dep", "org.scala-lang:scala3-compiler_3:3.8.4",
            HERE / "Recorder.scala", "--", library, work, *sources.values(),
        ], 360)
        rows = []
        for name in sources:
            cell = Path(work, name)
            answer, = (file for file in cell.iterdir() if file.name != "classes")
            text = answer.read_text()
            if answer.name == "refused":
                place, _, message = text.partition("\n")
                line, col = place.split(":")
                text = {"exit": 1, "error": [None, int(line), int(col), message.split("\n")]}
            rows.append(f"{name}\t{answer.name}\t{json.dumps(text)}\n")
        path = Path(work, "scalac.tsv")
        path.write_text("".join(rows))
        read_answers(path, sources, oracle=True)
        path.replace(HERE / "scalac.tsv")
    print(f"worker-count: recorded {len(rows)} programs with scalac 3.8.4")


if __name__ == "__main__":
    try:
        record()
    except subprocess.CalledProcessError as error:
        sys.exit(f"FAIL worker-count recorder: {error}\n{error.stderr}")
