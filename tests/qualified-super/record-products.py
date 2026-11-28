#!/usr/bin/env python3
"""Record Scala 3.8.4's JVM and Scala.js clients, regenerated class members and qualifier pickles."""
from pathlib import Path
import re
import subprocess
import tempfile

from products import (LEGS, OUT, PAIR_LEGS, PAIRS, REFERENCE, SCALA, compile_jvm_client, copy_pair, from_tasty,
                      jvm_command, libraries, pickle_members, require, run_jvm_client, scala_command, scalac_library,
                      split_library)
from run import field


def pair_reference(row, target, args):
    result = subprocess.run(args, cwd=row, capture_output=True, text=True, timeout=120)
    if result.returncode == 0:
        return field(result.stdout.removesuffix("\n"))
    log = result.stderr + result.stdout
    if result.returncode == 1 and target == "jvm":
        error = re.search(r'(?m)^Exception in thread "main" .+$', log)
        if error:
            return "PIN\t" + field(error[0])
    if result.returncode == 1 and target == "js" and "org.scalajs.linker.interface.LinkingException:" in log:
        return "PIN\t" + field(log.lstrip().splitlines()[0])
    raise ValueError(f"{row.name} {target} reference: exit {result.returncode}\n{log}")


def record_pair(row):
    classes = scalac_library(row)
    client = row / "client-scalac"
    require(row, "scalac client", compile_jvm_client(row, classes, client))
    jvm = pair_reference(row, "jvm", jvm_command("run", client, classes))
    js_library = row / "scalajs"
    require(row, "Scala.js library", scala_command(row, [*SCALA, "--js", "Library.scala", "-d", js_library]))
    js = pair_reference(row, "js", ["scala-cli", "run", "--js", "-S", "3.8.4", "--server=false", "-color:never",
                                    "--classpath", js_library, "Client.scala"])
    for leg, targets in PAIR_LEGS.items():
        for target in targets:
            yield f"{row.name}\t{leg}/{target}\t{jvm if target == 'jvm' else js}"


def main():
    lines = ["# library\tleg\tscalac 3.8.4 observable"]
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        for name, source in libraries():
            row = split_library(Path(tmp), name, source)
            classes = scalac_library(row)
            client = row / "client-scalac"
            require(row, "scalac client", compile_jvm_client(row, classes, client))
            jvm = require(row, LEGS[0], run_jvm_client(row, client, classes))
            js = require(row, "Scala.js", scala_command(row, ["scala-cli", "run", "--js", "-S", "3.8.4",
                         "--server=false", "-color:never", "Library.scala", "Client.scala"]))
            if not jvm or len(jvm.splitlines()) != 1 or "\t" in jvm or jvm != js:
                raise ValueError(f"{name}: JVM {jvm!r}, Scala.js {js!r}")
            regenerated, members = from_tasty(row, classes, client)
            listing, entry = pickle_members(row, classes)
            values = (jvm, require(row, LEGS[1], regenerated), js, require(row, LEGS[3], listing),
                      require(row, LEGS[4], members), require(row, LEGS[5], entry))
            lines.extend(f"{name}\t{leg}\t{field(value)}" for leg, value in zip(LEGS, values))
        for name in PAIRS:
            lines.extend(record_pair(copy_pair(Path(tmp), name)))
    REFERENCE.write_text("\n".join(lines) + "\n")
    print(f"record-products.py: {len(lines) - 1} rows; expected-products.tsv written")


if __name__ == "__main__":
    main()
