"""scalac 3.8.4's side of the lifted-members table: the oracle, defined once, and its compiler run. Every JVM starts
through tests/support/jvm.py, every process through program_observation.bounded."""
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "support"))
import jvm  # noqa: E402
import program_observation as po  # noqa: E402

M2 = Path(os.environ.get("COURSIER_CACHE", Path.home() / ".cache/coursier/v1")) / "https/repo1.maven.org/maven2"
SCALAC = "3.8.4"
SL = str(M2 / f"org/scala-lang/scala-library/{SCALAC}/scala-library-{SCALAC}.jar")
SC = [str(M2 / j) for j in (
    f"org/scala-lang/scala-library/{SCALAC}/scala-library-{SCALAC}.jar",
    f"org/scala-lang/scala3-compiler_3/{SCALAC}/scala3-compiler_3-{SCALAC}.jar",
    f"org/scala-lang/scala3-interfaces/{SCALAC}/scala3-interfaces-{SCALAC}.jar",
    f"org/scala-lang/tasty-core_3/{SCALAC}/tasty-core_3-{SCALAC}.jar",
    "org/scala-lang/modules/scala-asm/9.9.0-scala-1/scala-asm-9.9.0-scala-1.jar",
    "org/scala-sbt/compiler-interface/1.10.7/compiler-interface-1.10.7.jar")]
INSPECTOR = str(M2 / f"org/scala-lang/scala3-tasty-inspector_3/{SCALAC}/scala3-tasty-inspector_3-{SCALAC}.jar")
OPTIONS = ["-color:never"]
ORACLE = {"scalac": SCALAC, "library": SCALAC, "options": OPTIONS, "main": ["the cell's own"]}
LIMIT = {"scalac": 300, "teq": 180, "run": 60, "inspect": 300, "version": 120}


def bounded(args, limit, cwd=None):
    """Every process of the suite, through the tables' one launcher (program_observation.bounded: a session of its
    own, ended at its bound): (exit, or None where the bound fell, stdout, stderr)."""
    status, timed_out, out, err = po.bounded([str(a) for a in args], limit, cwd)
    return (None if timed_out else status), out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def emptied(d):
    """A build's own directory with nothing in it before the build: no output of an earlier build is left to be read
    as this one's."""
    d = Path(d)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    return d


def scalac_command(sources, out_dir, classpath=()):
    return jvm.java("-cp", ":".join(SC), "dotty.tools.dotc.Main", *OPTIONS, "-classpath", ":".join([SL, *map(str, classpath)]),
                    "-d", out_dir, *sources)


def scalac(sources, out_dir, classpath=()):
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    return bounded(scalac_command(sources, out_dir, classpath), LIMIT["scalac"])


def scalac_version(classpath):
    """scalac's `-version` run as tests/support/inputs.py's `compiler_faults` reads it: (exit, stdout and stderr)."""
    code, out, err = bounded(jvm.java("-cp", classpath, "dotty.tools.dotc.Main", "-version"), LIMIT["version"])
    return code, out + "\n" + err
