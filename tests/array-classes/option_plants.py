"""Check the options received by both array builds and the program JVM."""
import os
from unittest.mock import patch

from option_probe import call, wrappers
from program_observation import JVM_OPTIONS, jvm


def plants(root, parameter, listing, caller):
    from argparse import Namespace
    import run

    root.mkdir()
    library = root / "scala-library.jar"
    library.touch()
    for oracle in (False, True):
        side = "scalac" if oracle else "teq"
        work = root / side
        work.mkdir()
        commands = [] if oracle else [call("teq", "teq version", [("--version",)], "test compiler")]
        commands.append(call("javac", side + " launcher javac", [("-d", work)]))
        for step, stage in enumerate(("pieces", "entries"), 1):
            dest = work / f"classes{step}"
            if oracle:
                tool = "scala-cli"
                options = [("--power",), ("-S", "3.8.4"), ("--server=false",), ("--offline",), ("-q",), ("--jvm", "system"),
                           ("--workspace", work / "ws"), ("--classpath", library), ("-d", dest)]
            else:
                (work / f"diagnostics{step}.jsonl").touch()
                tool = "teq"
                options = [("--target", "jvm"), ("--classpath", library), ("--products", dest),
                           ("--diagnostics", work / f"diagnostics{step}.jsonl")]
            commands.append(call(tool, side + " " + stage, options))
        (work / "marked.txt").write_text('Compiled from "C000.scala"\n' + listing
                                         + 'Compiled from "P00_00.scala"\n' + caller)
        commands.append(call("java", side + " marked use",
                             [("-c",), ("-s",), ("-p",), ("-classpath", dest), ("-cp", work)]))
        cp = os.pathsep.join(map(str, (dest, library, work)))
        commands.append(call("java", side + " program JVM", [("-XX:TieredStopAtLevel=1",), ("-cp", cp)],
                             "class=[I\npassed\n"))
        tools = root / (side + "-tools")
        args = Namespace(check=False, tenth=False, oracle=oracle, measure=None)
        with wrappers(tools, commands) as receipts, patch.dict(os.environ, SL=str(library), TEQ=str(tools / "teq")), \
                patch.object(run, "mkdtemp", return_value=str(work)):
            run.collect(args, root / (side + "-results"), {"s00": ({}, {"P00_00": parameter})},
                        {"s00/P00_00"}, {})
        yield from receipts


def tier_plant(root, parameter, listing, caller):
    from collections import Counter
    import shlex
    import shutil
    import subprocess

    from check import check_cell
    from observe import measure_batch

    root.mkdir()
    source = root / "Launch.java"
    source.write_text("""import com.sun.management.HotSpotDiagnosticMXBean;
import java.lang.management.ManagementFactory;
class Launch {
    public static void main(String[] args) {
        System.out.println("class=[I");
        System.out.println(ManagementFactory.getPlatformMXBean(HotSpotDiagnosticMXBean.class)
            .getVMOption("TieredStopAtLevel").getValue());
    }
}
""")
    subprocess.run(jvm("javac", "-d", root, source), check=True, timeout=60)
    java = shlex.quote(shutil.which("java"))
    rows = []
    for drop in (False, True):
        work = root / ("drop" if drop else "control")
        work.mkdir()
        tools = work / "tools"
        for step in (1, 2):
            (work / f"diagnostics{step}.jsonl").touch()
        commands = [call("javac", "launcher", []), call("teq", "pieces", []), call("teq", "entries", [])]
        (work / "marked.txt").write_text('Compiled from "C000.scala"\n' + listing
                                         + 'Compiled from "P00_00.scala"\n' + caller)
        with wrappers(tools, commands):
            launcher = tools / "java"
            # The options every JVM of a table is started with come first: taken off, and handed on again.
            launcher.write_text(f'#!/bin/sh\nshift {len(JVM_OPTIONS)}\n[ "$3" = ListUses ] && exit 0\n'
                                + ('[ "$1" = -XX:TieredStopAtLevel=1 ] || exit 2\nshift\n' if drop else "")
                                + f'exec {java} -XX:TieredStopAtLevel=4 {" ".join(JVM_OPTIONS)} "$@"\n')
            launcher.chmod(0o755)
            row = measure_batch(work, {}, {"P00_00": parameter}, False, "teq", root, {})["P00_00"]
            rows.append(row)
    control, dropped = rows
    issues = check_cell("P00_00", parameter, control, control, dropped, Counter())
    reason = "P00_00 output: expected '1\\n', observed '4\\n'"
    if control["status"] or dropped["status"] or reason not in issues:
        raise ValueError(f"unexpected JVM tier observations: {rows}, {issues}")
    print("JVM tier drop: " + reason)
