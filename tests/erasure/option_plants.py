"""Option delivery on the matrix, source probes, fixture builds and launchers."""
import os

from generate import cases
from observe import measure, producer
from row_cases import collect
from option_probe import call, wrappers


def scala(leg, workspace, dest, extra=(), **reply):
    options = [("--power",), ("-S", "3.8.4"), ("--server=false",), ("--offline",), ("-q",), ("--jvm", "system"),
               ("--workspace", workspace), ("-d", dest), *extra]
    return call("scala-cli", leg, options, **reply)


def archive(leg, dest, classes):
    return call("jar", leg, [("--create",), ("--file", dest), ("-C", classes)])


def compiler_stop(action, *args):
    try:
        action(*args)
    except ValueError as error:
        if "compiler exit 7: end of option probe" not in str(error):
            raise
    else:
        raise ValueError("option receiver did not stop the compile")


def plants(root):
    library = root / "scala-library.jar"
    root.mkdir()
    directory = root / "fixture"
    directory.mkdir()
    jar = directory / "producer.jar"
    commands = [scala("matrix fixture scalac", directory / "macro-work", directory / "narrow"),
                archive("matrix fixture jar", jar, directory / "narrow")]
    with wrappers(root / "fixture-tools", commands) as receipts:
        producer(directory)
    yield from receipts

    stop = dict(stdout="end of option probe", status=7)
    cp = os.pathsep.join(map(str, (library, jar)))
    matrix = [next(cases())]
    for oracle in (False, True):
        work = root / ("matrix-scalac" if oracle else "matrix-teq")
        dest = work / "1"
        cmd = (scala("matrix scalac", work / "work", dest, [("--classpath", cp)], **stop) if oracle else
               call("teq", "matrix teq", [("--target", "jvm"), ("--products", dest), ("--classpath", cp),
                                          ("--diagnostics", work / "errors-1.jsonl")], **stop))
        with wrappers(work.with_suffix(".tools"), [cmd]) as receipts:
            compiler_stop(measure, work, matrix, oracle, "teq", library, jar, {})
        yield from receipts

    for mode, key in (("check", "check"), ("jvm", "s48-25"), ("js", "js"), ("split-js", "split")):
        for oracle in (False, True):
            work = root / (mode + ("-scalac" if oracle else "-teq"))
            args = mode if mode == "check" else mode + " Main"
            cell = (key, ("row", args, 0, "row"), "class Library\n// client\nobject Main")
            commands = []
            classpath = [library]
            if key == "s48-25":
                java = work / "java-classes"
                varargs = work / "java-varargs.jar"
                commands.extend([call("javac", "varargs javac", [("-d", java)]), archive("varargs jar", varargs, java)])
                classpath.append(varargs)
            if mode == "split-js":
                split = work / key
                commands.extend([scala("split producer", split / "lib-work", split / "lib"),
                                 archive("split producer jar", split / "library.jar", split / "lib")])
                classpath.append(split / "library.jar")
            cp = os.pathsep.join(map(str, classpath))
            batch = work / ("check" if mode == "check" else "jvm")
            dest = batch / "1"
            leg = mode + (" scalac" if oracle else " teq")
            if mode == "split-js" and oracle:
                dest = split / "client"
                commands.append(scala(leg, split / "client-work", dest, [("--classpath", classpath[-1])]))
            elif oracle:
                commands.append(scala(leg, batch / "work", dest, [("--classpath", cp)]))
            elif mode in ("js", "split-js"):
                directory = work if mode == "js" else split
                commands.append(call("teq", leg, [("--diagnostics", directory / (key + ".jsonl")),
                                                   ("-o", directory / (key + ".js")), ("--std", "scala-library"),
                                                   ("--classpath", cp)], **stop))
            else:
                build = [("--std", "scala-library")] if mode == "check" else [
                    ("--target", "jvm"), ("--all-mains",), ("--products", dest)]
                commands.append(call("teq", leg, [*build, ("--diagnostics", batch / "errors-1.jsonl"), ("--classpath", cp)]))
            if mode != "check" and (mode == "jvm" or oracle):
                commands.append(call("java", leg + " program JVM", [("-cp", os.pathsep.join(map(str, [dest, *classpath])))]))
            with wrappers(work.with_suffix(".tools"), commands) as receipts:
                if mode in ("js", "split-js") and not oracle:
                    compiler_stop(collect, work, [cell], oracle, library, "teq", {})
                else:
                    collect(work, [cell], oracle, library, "teq", {})
            yield from receipts
