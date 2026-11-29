#!/usr/bin/env bash
# `teq` over a small hand-written export (docs/TARGETS.md, "The export and the project verbs"): a JVM project `app`
# with a test configuration over a project `core` and a command generator, its libraries
# scala-library and scala3-library pinned from the coursier cache. The first compile starts the
# daemon and the resident of app/test, whose class files hold core's; a warm compile writes
# nothing; an error fails it with the diagnostic and a fix passes it; an export changed in a
# project's flags is read again by the same daemon, while one whose `teq` line changed (a branch
# switch) has the next client start a new daemon and the old one end; two clients starting at
# once start one daemon; the generator runs again when its input changes; a changed build
# definition warns, and refuses under --strict, one that differs by line ends alone (a CRLF
# checkout of an export of LF, or the reverse) with a note naming it and the remedy; a request
# without the token of `daemon.json` is refused; `stop` ends the daemon. Then `test` over app's
# munit suites (the jars of the example
# fixture's jvmapp tests, from the coursier cache): the suites sbt's discovery would define, the
# exclusion, the patterns, a runner per invocation (the next started once one ends, a listing's spent with it), an
# edit between two runs and a resource's, `--changed`, a jar
# rewritten in place read afresh by the next run, a runner killed and one whose client left, a JVM older
# than the export's classes refused, `stop` ending the runner. Then the forked runner's contract, held on sbt
# 2.0.8's own worker and on teq's runner over the probe framework's suites (javac's, from
# tests/support/probe_framework), and the runner's pool and the run's class loader through teq over exports of
# their own (the lock's `parallelism`, the test class path's layout), each section saying what it holds. Then `run` (an alias and a main
# class, the run block's options, variables and directory, a resource of the runtime classpath,
# the arguments and the exit code, the refusals, the main class implied without a word as sbt's
# `run` implies it: the declared one, the single one among the products, a package object's
# `@main` among them, the refusals naming several or none; SIGINT passed on, the bound on a
# program that does not end, an old JVM) and `stage` (the artifacts copied, the products' jars from their own
# class files and resources, a linked directory's among them, the start script
# run from the staged tree, what it held before removed, a jar left alone when unchanged, the
# refusals; the main class implied as `run` implies it when the block declares none: the single
# product main for the script and the manifest, the manifest left alone where the build set the
# key to None, several or none refused in the stage's words, the block's class winning over
# several). Then an export under the root's target/teq/ (a build without the native driver)
# recording generators sbt alone runs: the verbs that need them refused, the others run, a compile of
# every project naming those it left out and exiting 2. Then an artifact fetched
# over loopback http into the shared cache, verified, and one whose pinned sha1 is wrong refused.
# Then a Scala.js project's `build` and `dev` over an export of their own (needs node). Then the
# launcher tools/launcher/teq under each shell present, coursier's copy of each URL of
# tests/support/coursier-files.txt among its checks, and teq.cmd under wine's cmd where wine is
# installed (its section says what wine cannot show); then vite-plugin-teq's own test and
# bench/ptyper-vite-loop.mjs's six steps over the Scala.js export. Without scala-library or munit's
# jars in the coursier cache it fails as incomplete validation, as it does without sbt's worker and the gson it
# shades, or without a javac.
# Last, a closure of two modules of their own source versions, one's root nested in the other's, compiled by the
# resident and built to JavaScript (each file under its innermost root's module's version).
cd "$(dirname "$0")/.."
TEQ=${TEQ:-./target/release/teq}
TEQ=$(cd "$(dirname "$TEQ")" && pwd)/$(basename "$TEQ")
. tests/support/jars.sh
work=$(cd "$(mktemp -d)" && pwd -P)
export TEQ_CACHE_DIR=$work/cache/teq
# The lock's writer and reader, the example's check-export.py's.
export LOCK_PY=$PWD/integrations/sbt/example/check-export.py
# edit_lock <file> <statements>: the lock read as `e`, the statements run on it, written again.
edit_lock() {
  python3 - "$1" "$2" <<'PY'
import importlib.util, os, sys
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
file, statements = sys.argv[1:]
e = lock.parse(open(file, encoding="utf-8").read())
exec(statements)
open(file, "w", encoding="utf-8").write(lock.canonical(e))
PY
}
b=$work/b
status=0
pass() { echo "task: $1"; }
fail() { echo "FAIL task: $1"; status=1; }
daemons() { grep -c '^daemon ' "$b/target/teq/task.log" 2> /dev/null || echo 0; }
last_daemon() { sed -nE 's/^daemon ([0-9]+) .*/\1/p' "$b/target/teq/task.log" | tail -1; }
alive() { kill -0 "$1" 2> /dev/null; }
cleanup() {
  [ -f "$b/teq.lock" ] && (cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
  [ -f "$work/r/target/teq/teq.lock" ] && (cd "$work/r" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
  [ -f "$work/js/teq.lock" ] && (cd "$work/js" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
  [ -f "$work/e/target/teq/teq.lock" ] && (cd "$work/e" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
  [ -f "$work/pool/target/teq/teq.lock" ] && (cd "$work/pool" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
  [ -f "$work/ld/target/teq/teq.lock" ] && (cd "$work/ld" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
  [ -n "${server:-}" ] && kill "$server" 2> /dev/null
  rm -rf "$work"
}
trap cleanup EXIT

lib=$(jar_of scala-library)
lib3=$M2/org/scala-lang/scala3-library_3/3.8.4/scala3-library_3-3.8.4.jar
if [ ! -f "$lib" ] || [ ! -f "$lib3" ]; then
  echo "FAIL: scala-library or scala3-library 3.8.4 is not in the coursier cache (incomplete validation)"
  exit 1
fi
mkdir -p "$b/core/src/core" "$b/app/src/app" "$b/app/test/app" "$b/solo/src/solo" "$b/pair/src/pair" "$b/util/src/util" "$b/nest/src/nest" "$b/pkg/src/pkg" "$b/project"
cat > "$b/core/src/core/Core.scala" <<'EOF'
package core

object Core:
  def answer: Int = 42
EOF
# A trait whose `main` an object inherits, as ZIOAppDefault's objects do: the JVM's entry point
# is the object's static forwarder.
cat > "$b/core/src/core/Entry.scala" <<'EOF'
package core

trait Entry:
  def run(args: Array[String]): Unit
  final def main(args: Array[String]): Unit = run(args)

object CoreMain extends Entry:
  def run(args: Array[String]): Unit = println("core" + args.map(" " + _).mkString)
EOF
cat > "$b/app/src/app/Main.scala" <<'EOF'
package app

object Main:
  def main(args: Array[String]): Unit = println((core.Core.answer + Labels.count).toString + args.map(" " + _).mkString)
EOF
# Projects declaring no main class: solo's products hold one (inherited through core's trait),
# pair's two (an object's own `main` and a `@main` method's class), util's none, nest's one (a `@main`
# of an object, whose class scalac writes as it writes a top-level one's), pkg's one, a `@main` of a
# package object (a block the analysis answers under the file's path, as the resident's other
# readers expect).
cat > "$b/solo/src/solo/Solo.scala" <<'EOF'
package solo

object Solo extends core.Entry:
  def run(args: Array[String]): Unit = println("solo" + args.map(" " + _).mkString)
EOF
cat > "$b/pair/src/pair/Pair.scala" <<'EOF'
package pair

object A extends core.Entry:
  def run(args: Array[String]): Unit = println("a")

@main def b(): Unit = println("b")
EOF
cat > "$b/pkg/src/pkg/package.scala" <<'EOF'
package pkg

package object q:
  @main def hi(args: String*): Unit = println("hi" + args.map(" " + _).mkString)
EOF
cat > "$b/util/src/util/Util.scala" <<'EOF'
package util

object Util:
  val n: Int = 1
EOF
cat > "$b/nest/src/nest/Nest.scala" <<'EOF'
package nest

// A `@main` method of an object: its class `nest.inner` is nest's single main class (Holder has
// no static main), as sbt runs it.
object Holder:
  @main def inner(): Unit = println("inner")
EOF
cat > "$b/app/src/app/Exit.scala" <<'EOF'
package app

object Exit:
  def main(args: Array[String]): Unit =
    val stream = getClass.getResourceAsStream("/app.txt")
    val resource = if stream == null then "none" else new String(stream.readAllBytes()).trim
    val dir = java.nio.file.Paths.get("").toAbsolutePath.getFileName
    println(System.getProperty("run.option") + " " + System.getenv("RUN_VAR") + " " + dir + " " + resource + " " + args.mkString(","))
    if args.nonEmpty then System.exit(args(0).toInt)

object Sleep:
  def main(args: Array[String]): Unit =
    println("sleeping")
    Thread.sleep(60000)

object Stubborn:
  def main(args: Array[String]): Unit =
    Runtime.getRuntime.addShutdownHook(new Thread(() => Thread.sleep(60000)))
    println("stubborn")
    Thread.sleep(60000)
EOF
mkdir -p "$b/app/resources" "$b/core/resources" "$b/shared-assets"
echo packaged > "$b/app/resources/app.txt"
echo shared > "$b/shared-assets/message.txt"
ln -s ../../shared-assets "$b/app/resources/assets"
echo core > "$b/core/resources/core.txt"
cat > "$b/app/test/app/MainTest.scala" <<'EOF'
package app

class MainTest extends munit.FunSuite:
  test("the answer") { assertEquals(core.Core.answer, 42) }
EOF
cat > "$b/app/test/app/Suites.scala" <<'EOF'
package app

abstract class Base extends munit.FunSuite

class ViaBase extends Base:
  test("a suite through its base") { assertEquals(1 + 1, 2) }

class Excluded extends munit.FunSuite:
  test("excluded") { fail("an excluded suite ran") }

class Helper:
  def help: Int = 1

class Resources extends munit.FunSuite:
  test("a resource of the test configuration") {
    assertEquals(scala.io.Source.fromURL(getClass.getResource("/greeting.txt")).mkString.trim, "hello")
  }
  test("a resource of a jar on the class path") {
    assertEquals(scala.io.Source.fromURL(getClass.getResource("/extra.txt")).mkString.trim, "one")
  }

class Sleeper extends munit.FunSuite:
  override def munitTimeout = scala.concurrent.duration.Duration(120, "s")
  test("sleeps while target/sleep exists") {
    if java.nio.file.Files.exists(java.nio.file.Paths.get("target/sleep")) then Thread.sleep(60000)
  }
EOF
# A `@main` of the test sources, which `run` must not count among app's products.
cat > "$b/app/test/app/Tool.scala" <<'EOF'
package app

@main def tool(): Unit = println("tool")
EOF
mkdir -p "$b/app/test-resources" "$b/lib"
echo hello > "$b/app/test-resources/greeting.txt"
extra_jar() { python3 -c 'import sys, zipfile; z = zipfile.ZipFile(sys.argv[1], "w"); z.writestr("extra.txt", sys.argv[2] + "\n"); z.close()' "$b/lib/extra.jar" "$1"; }
extra_jar one
echo 'lazy val app = project' > "$b/build.sbt"
echo 'sbt.version=2.0.8' > "$b/project/build.properties"
echo 'one two three' > "$b/labels.txt"
cat > "$b/gen.sh" <<'EOF'
mkdir -p "$2/app"
printf 'package app\n\nobject Labels:\n  val count: Int = %s\n' "$(wc -w < "$1" | tr -d ' ')" > "$2/app/Labels.scala.new"
cmp -s "$2/app/Labels.scala.new" "$2/app/Labels.scala" && rm "$2/app/Labels.scala.new" || mv "$2/app/Labels.scala.new" "$2/app/Labels.scala"
EOF
# The export, canonical; `$1` the compiler's version, `$2` app's maxInlines, `$3` a root only app's
# description names (teqExtraSources), when given; OUTPUT_VERSION the export's java.outputVersion,
# EXTRA_FRAMEWORK a test framework app's tests name besides munit's, JAVA_OPTIONS their JVM's one
# option, STAGE_DIRECTORY the directory of app's Docker stage.
# app also declares `app/more`, which does not exist at first. The main classes are the plugin's
# shape: app's `mainClasses` the sorted union of the declared class and the aliases' targets, its
# run block's `mainClass` the declared one; core, solo, pair and util have a block without one.
# nest and pkg are two more. solo, pair and util are packaged too, with a stage block without `mainClass`
# and without `Main-Class` in their own jar's manifest, the plugin's shape for a build that leaves
# `Compile / mainClass` alone (an inference fixture: no plugin wrote a stage without the field
# before): their products decide (one, two, none). STAGE_NONE gives solo's block `mainClassNone`,
# the shape for a build that sets the key to None. OLD_SHAPE writes the export as a plugin before
# them did: no `mainClass` in the run block (the stage block kept its own, which such a plugin
# required), and no block for core. TEST_GROUPS gives app's test configuration its `groups` (a JSON list).
write_export() {
  python3 - "$b" "$lib" "$lib3" "$1" "$2" "${3:-}" "${OUTPUT_VERSION:-17}" "$PWD/integrations/sbt/example/teq.lock" "${EXTRA_FRAMEWORK:-}" "${JAVA_OPTIONS:-}" "${STAGE_DIRECTORY:-app/target/docker/stage}" <<'PY'
import hashlib, json, sys
import importlib.util, os
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
b, lib, lib3, version, inlines, extra, output, fixture, framework, option, stage = sys.argv[1:]
m2 = lib[: lib.index("/maven2/") + len("/maven2/")]
# A jar of the coursier cache by its key in the table, its record the Maven layout's.
def maven_path(key):
    organization, name, version = key.split(":")[:3]
    return f"{organization.replace('.', '/')}/{name}/{version}/{name}-{version}{''.join('-' + c for c in key.split(':')[3:])}.jar"
def artifact(path):
    data = open(path, "rb").read()
    parts = path[len(m2):].split("/")
    return ":".join([".".join(parts[:-3]), parts[-3], parts[-2]]), f"maven-central {hashlib.sha1(data).hexdigest()} {len(data)}"
table = dict([artifact(lib3), artifact(lib)])
jars = list(table)
example = lock.parse(open(fixture, encoding="utf-8").read())
munit = [e for e in example["projects"]["jvmapp"]["configurations"]["test"]["classpath"] if isinstance(e, str) and e not in table]
table.update({key: example["jars"][key] for key in munit})
path_of = lambda key: (example["jars"][key].split(" ")[3:] or [maven_path(key)])[0]
missing = [maven_path(key) for key in munit if not os.path.isfile(m2 + path_of(key))]
if missing:
    sys.exit("missing from the coursier cache: " + ", ".join(missing))
flags = lambda n: {"ignoredScalacOptions": [], "kindProjector": False, "maxInlines": n, "strictEquality": False, "werror": False}
gen = "target/teq/app/compile/src_managed"
def description(p, sources):
    return {"cacheableState": [], "excludes": [], "hot": False, "keys": {}, "macroState": "ordered", "modulePerFile": [], "out": p + "/target/teq/out", "production": {"excludes": [], "sources": []}, "release": False, "sources": sources}
inputs = {f: hashlib.sha256(open(os.path.join(b, f), "rb").read()).hexdigest() for f in ["build.sbt", "project/build.properties"]}
lib_name = lambda key: "lib/" + key.split(":")[0] + "." + key.split(":")[1] + "-" + key.split(":")[2] + ".jar"
manifest = lambda p, main: {"Implementation-Title": p, "Implementation-Version": "1.0", **({"Main-Class": main} if main else {})}
product = lambda p: {"configuration": "compile", "project": p}
staged = [("app", "lib/app.app-1.0.jar"), ("core", "lib/core.core-1.0.jar"), ("extra", "lib/extra.jar")] + [(a, lib_name(a)) for a in jars]
old = bool(os.environ.get("OLD_SHAPE"))
def stage_of(p):
    paths = [(p, f"lib/{p}.{p}-1.0.jar"), ("core", "lib/core.core-1.0.jar")] + [(a, lib_name(a)) for a in jars]
    return {"directory": p + "/target/docker/stage", "exposedPorts": [], "kind": "docker", "name": p, **({"mainClassNone": True} if p == "solo" and os.environ.get("STAGE_NONE") else {}), "layers": {
        "2": [{"from": a, "to": "opt/docker/" + lib_name(a)} for a in jars],
        "4": [{"from": product(p), "manifest": manifest(p, None), "to": "opt/docker/" + paths[0][1]},
              {"from": product("core"), "manifest": manifest("core", None), "to": "opt/docker/lib/core.core-1.0.jar"},
              {"classpath": [path for _, path in paths], "script": "opt/docker/bin/" + p}]}}
def runnable(p, staged=False):
    return {"base": p, "platform": "jvm", "scalaVersion": "3.8.4", "description": description(p, ["core/src", p + "/src"]),
            "configurations": {"compile": {"classpath": [product("core")] + jars, "flags": flags(80), "generators": [], "mainClasses": [], "resources": [], "sources": [p + "/src"]},
                               "runtime": {"classpath": [product(p), product("core")] + jars, "resources": [], "sources": []}},
            "run": {"aliases": {}, "baseDirectory": ".", "envVars": {}, "javaOptions": []}, **({"stage": stage_of(p)} if staged else {})}
export = {
    "teq": version,
    "format": 1,
    "binaries": {},
    "inputs": {"files": inputs, "sha256": hashlib.sha256("".join(f"{k}\0{v}\n" for k, v in sorted(inputs.items())).encode()).hexdigest()},
    "java": {"outputVersion": int(output)},
    "projects": {
        "core": {"base": "core", "platform": "jvm", "scalaVersion": "3.8.4", "description": description("core", ["core/src"]),
                 "configurations": {"compile": {"classpath": jars, "flags": flags(80), "generators": [], "mainClasses": [], "resources": ["core/resources"], "sources": ["core/src"]},
                                    "runtime": {"classpath": [product("core")] + jars, "resources": [], "sources": []}},
                 **({} if old else {"run": {"aliases": {}, "baseDirectory": ".", "envVars": {}, "javaOptions": []}})},
        "app": {"base": "app", "platform": "jvm", "scalaVersion": "3.8.4", "description": description("app", ["core/src", "app/src", "app/more", gen] + ([extra] if extra else [])),
                "configurations": {
                    "compile": {"classpath": [{"configuration": "compile", "project": "core"}] + jars, "flags": flags(int(inlines)), "mainClasses": ["app.Exit", "app.Main", "app.Sleep", "app.Stubborn"], "resources": ["app/resources"], "sources": ["app/src", "app/more", gen],
                                "generators": [{"cwd": ".", "inputs": ["labels.txt"], "kind": "command", "outputs": [gen], "run": ["sh", "gen.sh", "labels.txt", gen]}]},
                    "test": {"classpath": [{"configuration": "compile", "project": "app"}, {"configuration": "compile", "project": "core"}, {"file": "lib/extra.jar"}] + jars + munit, "flags": flags(int(inlines)), "resources": ["app/test-resources"], "sources": ["app/test"],
                             "baseDirectory": ".", "envVars": {}, "exclude": ["app.Excluded"], "fork": False, "javaOptions": [option] if option else [],
                             "frameworks": [{"arguments": [], "class": "munit.Framework"}] + ([{"arguments": [], "class": framework}] if framework else []),
                             **({"groups": json.loads(os.environ["TEST_GROUPS"])} if os.environ.get("TEST_GROUPS") else {})},
                    "runtime": {"classpath": [product("app"), product("core"), {"file": "lib/extra.jar"}] + jars, "resources": [], "sources": []}},
                "run": {"aliases": {"exit": "app.Exit", "main": "app.Main", "sleep": "app.Sleep", "stubborn": "app.Stubborn"}, "baseDirectory": "app", "envVars": {"RUN_VAR": "var"}, "javaOptions": ["-Drun.option=opt"], **({} if old else {"mainClass": "app.Main"})},
                "stage": {"directory": stage, "exposedPorts": [9000], "kind": "docker", "mainClass": "app.Main", "name": "app", "layers": {
                    "2": [{"from": {"file": "lib/extra.jar"}, "to": "opt/docker/lib/extra.jar"}] + [{"from": a, "to": "opt/docker/" + lib_name(a)} for a in jars],
                    "4": [{"from": product("app"), "manifest": manifest("app", "app.Main"), "to": "opt/docker/lib/app.app-1.0.jar"},
                          {"from": product("core"), "manifest": manifest("core", None), "to": "opt/docker/lib/core.core-1.0.jar"},
                          {"classpath": [path for _, path in staged], "script": "opt/docker/bin/app"}]}}},
        "solo": runnable("solo", staged=True),
        "pair": runnable("pair", staged=True),
        "util": runnable("util", staged=True),
        "nest": runnable("nest"),
        "pkg": runnable("pkg"),
    },
    "jars": table,
    "repositories": [{"id": "maven-central", "url": "https://repo1.maven.org/maven2/"}],
}
open(os.path.join(b, "teq.lock"), "w", encoding="utf-8").write(lock.canonical(export))
PY
}
write_export 0.1.7-check.1 80 || { echo "FAIL: munit's jars are not in the coursier cache (incomplete validation)"; exit 1; }
task() { (cd "$b" && timeout 150 "$TEQ" "$@" 2>&1); }
# What a command says on stderr of a build that has not answered within its first second (src/task/client.rs, `tick`;
# docs/TOOLING.md, "What compile and run print"), taken out: a machine's speed decides whether those lines are there,
# and `task` gives both streams as one. A check of a build's line reads the output without them, and with every other
# line it holds: a warning before the result line is still in its way.
untold() { grep -v -E '^compiling .+ \([0-9]+ of [0-9]+\)(, started now)?$'; }
first_compile_said() { [[ "$(untold <<< "$1")" == "app: compiled main and test, "*" classes written, in "* ]]; }

out=$(task)
case "$out" in *"projects of $b"*"app (jvm), core (jvm)"*) pass "without a verb, the verbs and the projects" ;; *) fail "the verbs and projects: $out" ;; esac
out=$(task compile app)
if [ $? = 0 ] && first_compile_said "$out" && [ -f "$b/target/teq/app/test/classes/app/Main.class" ] && [ -f "$b/target/teq/app/test/classes/core/Core\$.class" ] && [ -f "$b/target/teq/app/test/classes/app/MainTest.class" ]; then
  pass "the first compile: the resident of app/test writes the closure's class files, core's among them"
else
  fail "the first compile: $out"
fi
# That reading, on what a slow machine and a stale export put before the line (the words are held to teq's own
# further down: the slow builds' stderr, the changed build definition's warning, the wait for a daemon's end).
result='app: compiled main and test, 31 classes written, in 75 ms'
if first_compile_said "$result" && first_compile_said $'compiling app, core (1 of 1), started now\n'"$result" && first_compile_said $'compiling app, core (1 of 1)\n'"$result" &&
  ! first_compile_said $'teq: warning: teq.lock was written before build.sbt changed; run sbt teqExportAll and commit the file\n'"$result" &&
  ! first_compile_said $'compiling app\n'"$result" && ! first_compile_said $'compiling app, core (1 of 1), started now\napp: 1 error' &&
  ! first_compile_said $'teq: waiting for the previous teq daemon to stop\n'"$result"; then
  pass "a build's line is read after the lines of a build that has not answered, and after no other line"
else
  fail "the reading of a build's line past the lines of a build that has not answered"
fi
# The resident starts as `teq @<file>` (docs/TARGETS.md, "Argument files"): its class path, past
# Windows' cap for a few hundred jars, is in target/teq/app/test/resident.args, not on its command line.
args_file=$b/target/teq/app/test/resident.args
cmdline_of() { if [ -r "/proc/$1/cmdline" ]; then tr '\0' '\n' < "/proc/$1/cmdline"; else ps -ww -o args= -p "$1"; fi; }
resident_pids() { pgrep -f "@$args_file" || true; }
# The daemon's task.log names the file and what it holds; under load the line can trail the
# resident's start, so it is waited for, ten seconds at most.
logged() { grep -qF "@$args_file, which holds compiler watch " "$b/target/teq/task.log" 2> /dev/null; }
for _ in $(seq 100); do logged && break; sleep 0.1; done
pid=$(resident_pids | head -1)
if [ -n "$pid" ] && [ "$(head -2 "$args_file" | tr '\n' ' ')" = "compiler watch " ] && grep -A1 -x -- --classpath "$args_file" | grep -qF "$lib3" && cmdline_of "$pid" | grep -qF -- "@$args_file" && ! cmdline_of "$pid" | grep -q -- --classpath && logged; then
  pass "the resident starts as teq @target/teq/app/test/resident.args, which holds its arguments, its class path among them; its command line holds no --classpath"
else
  fail "the resident's argument file ($pid, $(logged && echo "task.log names it" || echo "no task.log line")): $(head -c 300 "$args_file" 2> /dev/null) / $( [ -n "$pid" ] && cmdline_of "$pid" | head -c 300)"
fi
first=$(last_daemon)
out=$(task compile app)
if [ $? = 0 ] && [ "$(untold <<< "$out")" = "app: up to date" ] && [ "$(last_daemon)" = "$first" ]; then pass "a warm compile writes nothing and says the project is up to date, through the same daemon"; else fail "a warm compile: $out"; fi
# The line names the project asked for; which configuration's build served it is the outcome's record.
out=$(task compile core --diagnostics "$work/core.records")
if [ "$(untold <<< "$out")" = "core: up to date" ] && grep '"severity":"outcome"' "$work/core.records" | grep '"key":"app/test"' | grep -q '"projects":\["core"\]'; then
  pass "core is compiled by the resident whose closure holds it: the line names core, the outcome's record app/test"
else
  fail "core's compile: $out // $(cat "$work/core.records")"
fi
refused=$(python3 - "$b/target/teq/daemon.json" <<'PY'
import json, socket, sys
info = json.load(open(sys.argv[1]))
s = socket.create_connection(("127.0.0.1", info["port"]), timeout=10)
s.sendall(b'{"token": "not the token", "verb": "stop"}\n')
print(s.makefile().read())
PY
)
if [[ "$refused" == *"refused: the request does not carry the daemon's token"* ]] && alive "$first" && [ "$(stat -c %a "$b/target/teq/daemon.json" 2> /dev/null || stat -f %Lp "$b/target/teq/daemon.json")" = 600 ]; then
  pass "a request without the daemon's token is refused; daemon.json is its owner's alone"
else
  fail "the token: $refused"
fi
out=$(printf 'quit\n' | task watch app | head -1)
if [[ "$out" == '{"ok":true'* ]]; then pass "watch: the project's resident on stdin and stdout, its first answer"; else fail "watch: $out"; fi
# `teq watch` becomes the same resident through a file of its own, named by what it holds: the
# resident's arguments and its options, here from an argument file of the client's, where a literal
# `@absent` is an argument and no file, and stays one in the resident's file; the daemon's file is
# left as it was.
before=$(cat "$args_file")
printf '%s\n' watch app --threads 1 --exclude @absent > "$work/watch.call"
mkfifo "$work/watch.in"
(cd "$b" && timeout 150 "$TEQ" "@$work/watch.call" < "$work/watch.in" > "$work/watch.out" 2>&1) &
watching=$!
exec 7> "$work/watch.in"
for _ in $(seq 300); do [ -s "$work/watch.out" ] && break; sleep 0.1; done
watch_pid=$(pgrep -f "@$b/target/teq/app/test/watch-" | head -1)
watch_file=$(cmdline_of "$watch_pid" | grep -o "$b/target/teq/app/test/watch-[0-9a-f]*\.args" | head -1)
line=$(cmdline_of "$watch_pid")
echo quit >&7
exec 7>&-
wait $watching
if [[ "$(head -1 "$work/watch.out")" == '{"ok":true'* ]] && [ -n "$watch_file" ] && ! grep -q -- --classpath <<< "$line" && [ "$(cat "$watch_file")" = "$(printf '%s\n' "$before" --threads 1 --exclude @absent)" ] && [ "$(cat "$args_file")" = "$before" ]; then
  pass "watch starts as teq @target/teq/app/test/watch-<digest>.args, the resident's arguments and its options, a literal @absent among them; the daemon's file is left as it was"
else
  fail "watch's argument file ($watch_pid, $watch_file): $line / $(tail -4 "$watch_file" 2> /dev/null | tr '\n' ' ') / $(head -c 300 "$work/watch.out")"
fi
cp "$b/app/src/app/Main.scala" "$work/Main.scala"
echo '  val broken: Int = "no"' >> "$b/app/src/app/Main.scala"
out=$(task compile app)
code=$?
if [ $code = 1 ] && [[ "$out" == *"app/src/app/Main.scala:5:"*"error: "* ]] && [[ "$out" == *$'\n'"app: 1 error" ]]; then pass "an error fails the compile with its diagnostic, the count under the project's name"; else fail "the error ($code): $out"; fi
cp "$work/Main.scala" "$b/app/src/app/Main.scala"
out=$(task compile app)
if [ $? = 0 ]; then pass "the fix passes it"; else fail "the fix: $out"; fi
mkdir -p "$b/app/more"
echo 'object More:
  val wrong: Int = "more"' > "$b/app/more/More.scala"
out=$(task compile app)
code=$?
rm -rf "$b/app/more"
if [ $code = 1 ] && [[ "$out" == *"app/more/More.scala:2:"*"error: "* ]] && task compile app > /dev/null; then pass "a declared root created after the resident started is typed by the next compile, and its removal too"; else fail "a root created later ($code): $out"; fi
write_export 0.1.7-check.1 80 app/extra
mkdir -p "$b/app/extra"
echo 'object Extra:
  val wrong: Int = "extra"' > "$b/app/extra/Extra.scala"
out=$(task compile app)
code=$?
rm -rf "$b/app/extra"
write_export 0.1.7-check.1 80
if [ $code = 1 ] && [[ "$out" == *"app/extra/Extra.scala:2:"*"error: "* ]]; then pass "a root only the project's description names (teqExtraSources) is among the resident's sources"; else fail "the description's extra root ($code): $out"; fi
echo 'one two three four' > "$b/labels.txt"
task compile app > /dev/null
if grep -q 'count: Int = 4' "$b/target/teq/app/compile/src_managed/app/Labels.scala"; then pass "the generator runs again when its input changes"; else fail "the generator: $(cat "$b/target/teq/app/compile/src_managed/app/Labels.scala")"; fi

write_export 0.1.7-check.1 81
out=$(task compile app)
if [ $? = 0 ] && [ "$(last_daemon)" = "$first" ] && grep -q '^stopping app/test: the export changed its command line' "$b/target/teq/task.log" && [[ "$(untold <<< "$out")" == "app: compiled main and test, "* ]]; then
  pass "an export changed in a project's flags is read again by the same daemon, the project's resident started anew"
else
  fail "the export read again: $out"
fi
write_export 0.1.7-check.9 81
out=$(task compile app)
code=$?
second=$(last_daemon)
sleep 1
if [ $code = 0 ] && [ -n "$second" ] && [ "$second" != "$first" ] && ! alive "$first" && alive "$second"; then
  pass "an export pinning another compiler has the next client start a new daemon, the old one ended"
else
  fail "the branch switch: daemons $first and $second: $out"
fi

# Without a client: an export pinning another compiler, then target/teq removed, each end the
# daemon within its watch's period.
gone_within() { for _ in $(seq 40); do alive "$1" || return 0; sleep 0.25; done; return 1; }
write_export 0.1.7-check.8 81
if gone_within "$second"; then pass "the daemon watches the export: another compiler pinned, it ends with no client asking"; else fail "the daemon outlived a branch switch"; fi
task compile app > /dev/null
third=$(last_daemon)
cp "$b/target/teq/task.log" "$work/task.log"
rm -rf "$b/target/teq"
if gone_within "$third"; then pass "target/teq removed: the daemon ends rather than outlive its daemon.json"; else fail "the daemon outlived target/teq"; fi
mkdir -p "$b/target/teq" && cp "$work/task.log" "$b/target/teq/task.log"
write_export 0.1.7-check.9 81
echo '// changed' >> "$b/build.sbt"
out=$(task compile app)
if [ $? = 0 ] && [[ "$out" == *"warning: teq.lock was written before build.sbt changed; run sbt teqExportAll"* ]]; then pass "a changed build definition warns, naming the file"; else fail "the stale warning: $out"; fi
out=$(task --strict compile app)
if [ $? = 2 ] && [[ "$out" == *"refusing a stale export"* ]]; then pass "--strict refuses a stale export"; else fail "--strict: $out"; fi
write_export 0.1.7-check.9 81
# A build file git ignores (Metals' project/metals.sbt) is a tool's, not the build's: no warning.
git -C "$b" init -q && echo 'metals.sbt' > "$b/.gitignore" && mkdir -p "$b/project" && echo '// metals' > "$b/project/metals.sbt"
out=$(task compile app)
if [ $? = 0 ] && [[ "$out" != *"was written before"* ]]; then pass "a build file git ignores is not the build's: no stale warning"; else fail "a git-ignored project/metals.sbt counted: $out"; fi
rm -rf "$b/.git" "$b/.gitignore" "$b/project/metals.sbt"
out=$(task compile app)
if [ $? = 0 ] && [[ "$out" != *"was written before"* ]]; then pass "the export current again once the ignored file is gone"; else fail "after the ignored file: $out"; fi
# build.sbt checked out with CRLF where the export read LF (Git for Windows' default), and the
# reverse: stale all the same, --strict refusing, with a note naming the file and the remedy in the
# place of the command (an export there would record those line ends); an edit beside the line
# ends gets the command and no note.
crlf() { python3 -c 'import sys; p = sys.argv[1]; t = open(p, "rb").read().replace(b"\r\n", b"\n"); open(p, "wb").write(t.replace(b"\n", b"\r\n") if sys.argv[2] == "crlf" else t)' "$1" "$2"; }
note="teq: note: build.sbt differs from teq.lock's record by line ends alone, LF against CRLF: .gitattributes keeps the build's files LF in every checkout with *.sbt text eol=lf, project/**/*.scala text eol=lf and project/build.properties text eol=lf: add them, delete the files and check them out again, then export again"
crlf "$b/build.sbt" crlf
out=$(task --strict compile app)
if [ $? = 2 ] && [[ "$out" == *"refusing a stale export: teq.lock was written before build.sbt changed"* ]] && [[ "$out" != *"sbt teqExportAll"* ]] && [[ "$out" == *"$note"* ]]; then
  pass "a build file checked out with CRLF where the export read LF is stale, --strict refusing it, with the note on its line ends and the remedy"
else
  fail "the CRLF checkout: $out"
fi
printf '// edited\r\n' >> "$b/build.sbt"
out=$(task --strict compile app)
if [ $? = 2 ] && [[ "$out" == *"build.sbt changed; run sbt teqExportAll"* ]] && [[ "$out" != *"line ends alone"* ]]; then pass "an edit beside the line ends: stale, the command and no note"; else fail "the edit beside the line ends: $out"; fi
crlf "$b/build.sbt" lf
sed -i '$d' "$b/build.sbt"
crlf "$b/build.sbt" crlf
write_export 0.1.7-check.9 81
crlf "$b/build.sbt" lf
out=$(task compile app)
if [ $? = 0 ] && [[ "$out" == *"warning: teq.lock was written before build.sbt changed"* ]] && [[ "$out" != *"sbt teqExportAll"* ]] && [[ "$out" == *"$note"* ]]; then
  pass "an export of a CRLF checkout read where the file is LF: the warning, with the note"
else
  fail "the export of the CRLF checkout: $out"
fi
write_export 0.1.7-check.9 81

last=$(last_daemon)
out=$(task stop)
sleep 1
if [[ "$out" == *"stopped the daemon"* ]] && ! alive "$last" && [ ! -f "$b/target/teq/daemon.json" ]; then pass "stop ends the daemon and its residents"; else fail "stop: $out"; fi
out=$(task stop)
if [[ "$out" == *"no daemon runs"* ]]; then pass "stop without a daemon says so"; else fail "the second stop: $out"; fi
before=$(daemons)
(task compile core > "$work/one.out") &
(task compile core > "$work/two.out") &
wait
if [ $(( $(daemons) - before )) = 1 ] && grep -q '^core: ' "$work/one.out" && grep -q '^core: ' "$work/two.out"; then pass "two clients starting at once start one daemon"; else fail "two clients: $(cat "$work/one.out" "$work/two.out") ($(( $(daemons) - before )) daemons)"; fi
task stop > /dev/null
# Where the system gives no mapping for the type store's overlays (an address-space limit here,
# which the daemon and its resident inherit), one worker types the resident's build and its answer
# says so, which the client prints: the resident's stderr is kept for its end.
out=$(ulimit -v 8000000 && TEQ_THREADS=2 task compile core)
if [ $? = 0 ] && [[ "$out" == *"teq: core: no memory mapping for the type store's overlays; one worker types the build"* ]]; then pass "a refused mapping's note reaches the client"; else fail "the refused mapping's note: $out"; fi
task stop > /dev/null
# The number of the products a resident's class directory holds, in the marker beside it (classes.abi): a resident
# about to start empties a directory whose marker names another number, or none (a teq up to 0.1.11 wrote it).
abi=$("$TEQ" --version --verbose | sed -n 's/^products ABI //p')
classes=$b/target/teq/app/test/classes
if [ -n "$abi" ] && [ "$(cat "$classes.abi" 2> /dev/null)" = "$abi" ]; then pass "the resident's class directory is marked with the products' number, $abi"; else fail "the class directory's marker: $(cat "$classes.abi" 2> /dev/null) (the binary's number: $abi)"; fi
for marker in 99 none; do
  mkdir -p "$classes/stale" && echo stale > "$classes/stale/Old.class"
  if [ $marker = none ]; then rm -f "$classes.abi"; else echo $marker > "$classes.abi"; fi
  out=$(task compile app)
  if [ $? = 0 ] && [ ! -e "$classes/stale/Old.class" ] && [ "$(cat "$classes.abi" 2> /dev/null)" = "$abi" ] && [ -f "$classes/app/Main.class" ] && [ -f "$classes/core/Core\$.class" ] &&
    grep -qF "emptying $classes: its class files are of products ABI $([ $marker = none ] && echo "0 (no marker)" || echo $marker)" "$b/target/teq/task.log"; then
    pass "a class directory marked $marker is emptied before the resident starts, the class files written again and the marker this teq's"
  else
    fail "the class directory marked $marker: $out ($(ls "$classes" | tr '\n' ' '); marker $(cat "$classes.abi" 2> /dev/null))"
  fi
  task stop > /dev/null
done
# Across a bump, where TEQ_BUMPED names the same tree built with TEQ_PRODUCTS_ABI_BUMP (tests/products-abi.sh's N+1):
# its compile empties the directory this teq's resident wrote and writes it again under its own number, its second
# compile is incremental (up to date, nothing emptied), and this teq's next compile empties it back.
if [ -n "${TEQ_BUMPED:-}" ]; then
  bumped=$("$TEQ_BUMPED" --version --verbose | sed -n 's/^products ABI //p')
  log=$b/target/teq/task.log
  emptied() { grep -cF "emptying $classes: its class files are of products ABI $1" "$log" 2> /dev/null; }
  before=$(emptied "$abi")
  out=$( (cd "$b" && timeout 150 "$TEQ_BUMPED" compile app 2>&1) )
  code=$?
  if [ $code = 0 ] && [ "$bumped" = $((abi + 1)) ] && [ "$(cat "$classes.abi" 2> /dev/null)" = "$bumped" ] && [ "$(emptied "$abi")" = $((before + 1)) ] &&
    [ -f "$classes/app/Main.class" ] && [ -f "$classes/core/Core\$.class" ]; then
    pass "across a bump: the resident of ABI $bumped empties the class directory of ABI $abi, writes it again and marks it $bumped"
  else
    fail "across a bump: exit $code: $out (marker $(cat "$classes.abi" 2> /dev/null), emptied $(emptied "$abi") after $before)"
  fi
  out=$( (cd "$b" && timeout 150 "$TEQ_BUMPED" compile app 2>&1) )
  if [ $? = 0 ] && [ "$(untold <<< "$out")" = "app: up to date" ] && [ "$(emptied "$abi")" = $((before + 1)) ] && [ "$(emptied "$bumped")" = 0 ]; then
    pass "across a bump: the second compile is incremental, up to date and nothing emptied"
  else
    fail "across a bump, the second compile: $out (emptied of $bumped: $(emptied "$bumped"))"
  fi
  (cd "$b" && timeout 30 "$TEQ_BUMPED" stop > /dev/null 2>&1)
  out=$(task compile app)
  if [ $? = 0 ] && [ "$(cat "$classes.abi" 2> /dev/null)" = "$abi" ] && [ "$(emptied "$bumped")" = 1 ]; then
    pass "across a bump back: this teq empties the directory of ABI $bumped and marks it $abi"
  else
    fail "across a bump back: $out (marker $(cat "$classes.abi" 2> /dev/null))"
  fi
  task stop > /dev/null
fi

# `test`: app's munit suites on the daemon's runner, a JVM for each run, the next started once a run ends.
runner_pid() { pgrep -f "$b/target/teq/app/test/runner.args" | head -1; }
# The runner the daemon launched for the next run before it answered, once the spent one has quit (ten seconds at
# most).
next_runner() {
  for _ in $(seq 100); do
    [ "$(pgrep -f "$b/target/teq/app/test/runner.args" | wc -l | tr -d ' ')" = 1 ] && break
    sleep 0.1
  done
  runner_pid
}
# This command starts a daemon right after the `stop` of the one before it. Where that one is still there a second
# later the client says so once on stderr (src/task/client.rs, `PREVIOUS`, told by the same `tick`), then tells of the
# build as of any slow one: a machine's speed decides both, and here both are taken out. In every other check the
# line is in the way.
out=$(task test app --list)
expected='Test app.MainTest : subclass(false, munit.Suite)
Test app.Resources : subclass(false, munit.Suite)
Test app.Sleeper : subclass(false, munit.Suite)
Test app.ViaBase : subclass(false, munit.Suite)'
if [ "$(grep -v -E '^teq: waiting for the previous teq daemon to stop$' <<< "$out" | untold)" = "$expected" ]; then pass "test --list: the suites a run would run as sbt's definedTests shows them, a base's subclass among them, the abstract base, a plain class and the excluded suite not"; else fail "test --list: $out"; fi
# The listing's runner, whose class loader holds this build's classes, is spent with the listing: the one launched for
# the next invocation, with nothing of the class path loaded, runs the suites.
log_count() { grep -c "$1" "$b/target/teq/task.log"; }
listed=$(next_runner)
started=$(log_count '^starting the test runner of app/test: ')
out=$(task test app)
if [ $? = 0 ] && [[ "$out" == *"app: 4 suites, 5 passed, 0 failed in "* ]] && [[ "$out" == *"app.MainTest"* ]] && [[ "$out" != *"excluded"* ]]; then pass "test runs the suites but the excluded one on the runner, the framework's output then the summary"; else fail "test: $out"; fi
pid=$(next_runner)
# The spent one quits on the daemon's thread, which reaps it.
for _ in $(seq 50); do alive "$listed" || break; sleep 0.1; done
if [ -n "$listed" ] && [ -n "$pid" ] && [ "$pid" != "$listed" ] && ! alive "$listed" && [ "$(log_count '^starting the test runner of app/test: ')" = "$started" ] \
  && [ "$(log_count '^stopping the test runner of app/test: its run is done')" -ge 2 ] && [ "$(log_count '^starting the test runner of app/test for the next run')" -ge 2 ]; then
  pass "a runner serves one invocation: the listing's quits once it has listed, the one launched then runs the suites and quits, the next launched before the answer"
else
  fail "the runner per invocation: the listing's successor $listed, the next $pid"
fi
cp "$b/app/test/app/MainTest.scala" "$work/MainTest.scala"
sed -i.bak 's/core.Core.answer, 42/core.Core.answer, 41/' "$b/app/test/app/MainTest.scala"
out=$(task test app app.MainTest)
code=$?
cp "$work/MainTest.scala" "$b/app/test/app/MainTest.scala"
again=$(task test app app.MainTest)
if [ $code = 1 ] && [[ "$out" == *"[fail] app.MainTest.the answer: "* ]] && [[ "$out" == *"app: 1 suite, 0 passed, 1 failed"* ]] && [[ "$again" == *"1 suite, 1 passed, 0 failed"* ]]; then
  pass "an edit to a suite between two runs changes the outcome, and its revert"
else
  fail "the edit between runs ($code): $out // $again"
fi
echo bye > "$b/app/test-resources/greeting.txt"
out=$(task test app '*Resources')
code=$?
echo hello > "$b/app/test-resources/greeting.txt"
if [ $code = 1 ] && [[ "$out" == *"1 suite, 1 passed, 1 failed"* ]]; then pass "a resource of the test configuration is read afresh by the next run"; else fail "the resource: $out"; fi
out=$(task test app '*Via*' -app.MainTest)
if [[ "$out" == *"app: 1 suite, 1 passed"* ]] && [[ "$out" == *"app.ViaBase"* ]]; then pass "testOnly's patterns select the suites"; else fail "the patterns: $out"; fi
out=$(task test app --list '*Via*' -app.MainTest 'app.Excluded')
if [ "$(untold <<< "$out")" = 'Test app.ViaBase : subclass(false, munit.Suite)' ]; then pass "--list prints what the patterns select, an excluded suite not though a pattern names it"; else fail "--list with patterns: $out"; fi
TEST_GROUPS='[{"name": "via", "patterns": ["*Via*"]}, {"name": "empty", "patterns": ["none.*"]}, {"name": "rest", "patterns": ["-*Sleeper", "app.*"]}]' write_export 0.1.7-check.9 81
out=$(task test app --list)
expected='Group via
Test app.ViaBase : subclass(false, munit.Suite)
Group empty
Group rest
Test app.MainTest : subclass(false, munit.Suite)
Test app.Resources : subclass(false, munit.Suite)
Ungrouped
Test app.Sleeper : subclass(false, munit.Suite)'
listed_groups=$(task test app --list -app.Resources)
write_export 0.1.7-check.9 81
if [ "$(untold <<< "$out")" = "$expected" ] && [[ "$listed_groups" != *"app.Resources"* ]] && [[ "$listed_groups" == *"Group rest"* ]]; then
  pass "--list with groups: each group's suites under its header in the lock's order, an empty one shown, an exclusion leaving a suite to the ungrouped, the patterns applied first"
else
  fail "--list with groups: $out // $listed_groups"
fi
task test app > /dev/null
out=$(task test app --changed)
if [[ "$(untold <<< "$out")" == "app: no suite depends on what changed" ]]; then pass "--changed after a run of every suite, nothing written since: no suite"; else fail "--changed with nothing written: $out"; fi
cp "$b/core/src/core/Core.scala" "$work/Core.scala"
sed -i.bak 's/def answer: Int = 42/def answer: Int = "42".toInt/' "$b/core/src/core/Core.scala"
listed=$(task test app --list --changed 2> /dev/null)
task test app --list > /dev/null
out=$(task test app --changed)
if [ "$(untold <<< "$listed")" = 'Test app.MainTest : subclass(false, munit.Suite)' ]; then pass "--list --changed prints the suite whose classes depend on the class an edit changed, alone"; else fail "--list --changed after an edit: $listed"; fi
if [[ "$out" == *"app: 1 suite, 1 passed, 0 failed"* ]] && [[ "$out" == *"app.MainTest"* ]]; then pass "--changed runs the suite whose classes depend on the class an edit changed, alone, the listings before it leaving the history alone"; else fail "--changed after an edit: $out"; fi
cp "$work/Core.scala" "$b/core/src/core/Core.scala"
task compile app > /dev/null
out=$(task test app --changed)
if [[ "$out" == *"app: 1 suite, 1 passed, 0 failed"* ]]; then pass "--changed counts what a compile wrote since the last run of every suite"; else fail "--changed after a compile: $out"; fi
changed=$(log_count '^stopping the test runner of app/test: what it was started with changed')
extra_jar two
out=$(task test app '*Resources')
if [[ "$out" == *"1 suite, 1 passed, 1 failed"* ]] && [ "$(log_count '^stopping the test runner of app/test: what it was started with changed')" = "$changed" ]; then
  pass "a jar of the class path rewritten in place is read afresh by the next run's class loader, the runner launched before it kept"
else
  fail "the jar rewritten: $out"
fi
extra_jar one
task test app '*Resources' > /dev/null
# A runner kept for the next invocation serves a client of the environment it was started with alone: a client of
# another environment has it stopped and runs on a runner of its own environment, the one kept after it of that one.
changed=$(log_count '^stopping the test runner of app/test: what it was started with changed')
TEQ_TASK_PROBE=one task test app '*Via*' > /dev/null
probe_of() { tr '\0' '\n' < "/proc/$1/environ" 2> /dev/null | grep '^TEQ_TASK_PROBE='; }
out=$(TEQ_TASK_PROBE=two task test app '*Via*')
kept=$(next_runner)
# The kept runner's own environment, read while it waits (the next run retires it); a system without /proc
# (macOS) is held to the log's count alone.
if [ -d /proc ]; then seen=$(probe_of "$kept"); else seen='TEQ_TASK_PROBE=two'; fi
TEQ_TASK_PROBE=two task test app '*Via*' > /dev/null
if [[ "$out" == *"app: 1 suite, 1 passed"* ]] && [ "$(log_count '^stopping the test runner of app/test: what it was started with changed')" = $((changed + 2)) ] \
  && [ "$seen" = 'TEQ_TASK_PROBE=two' ]; then
  pass "a runner kept for the next invocation is stopped for a client of another environment, kept for one of the same"
else
  fail "the client's environment: $out // stopped for a change $(( $(log_count '^stopping the test runner of app/test: what it was started with changed') - changed )) times, the kept runner's $seen"
fi
# The runner kept for what follows is one of the suite's own environment again.
task test app '*Via*' > /dev/null
pid=$(next_runner)
kill "$pid"
for _ in $(seq 100); do alive "$pid" || break; sleep 0.1; done
out=$(task test app app.MainTest)
if [ $? = 0 ] && grep -q '^stopping the test runner of app/test: it ended' "$b/target/teq/task.log"; then pass "a runner that died is started again by the next test"; else fail "the runner died: $out"; fi
touch "$b/target/sleep"
(cd "$b" && exec timeout 150 "$TEQ" test app '*Sleeper' > "$work/sleeper.out" 2>&1) &
client=$!
for _ in $(seq 100); do grep -q 'app.Sleeper' "$work/sleeper.out" 2> /dev/null && break; sleep 0.1; done
{ kill "$client"; wait "$client"; } 2> /dev/null
rm -f "$b/target/sleep"
sleep 0.5
out=$(task test app app.MainTest)
if [ $? = 0 ] && grep -q '^killing the test runner of app/test: its client left during the run' "$b/target/teq/task.log"; then pass "a client that leaves during a run has the runner killed, and the next test starts another"; else fail "the client that left: $out"; fi
OUTPUT_VERSION=99 write_export 0.1.7-check.1 80
out=$(task test app)
code=$?
write_export 0.1.7-check.1 80
if [ $code = 2 ] && [[ "$out" == *"older than the 99 the export's classes are for (java.outputVersion)"* ]]; then pass "a JVM older than the export's java.outputVersion is refused"; else fail "the old JVM ($code): $out"; fi
EXTRA_FRAMEWORK=munit.NoSuchFramework write_export 0.1.7-check.1 80
out=$(task test app)
code=$?
again=$(task test app)
code2=$?
write_export 0.1.7-check.1 80
if [ $code = 1 ] && [ $code2 = 1 ] && [[ "$again" == *"the test framework munit.NoSuchFramework does not load"* ]] && [[ "$again" == *"4 suites, 5 passed, 0 failed"* ]]; then
  pass "a framework the export names that does not load fails every test, the other frameworks' suites run"
else
  fail "the framework that does not load ($code, $code2): $again"
fi
JAVA_OPTIONS=-agentlib:jdwp=transport=dt_socket,server=y,suspend=y,address=127.0.0.1:0 write_export 0.1.7-check.1 80
(cd "$b" && exec timeout 150 "$TEQ" test app > "$work/suspended.out" 2>&1) &
client=$!
for _ in $(seq 100); do pgrep -f "suspend=y.*$b/target/teq/app/test/runner.args" > /dev/null && break; sleep 0.1; done
sleep 1
{ kill "$client"; wait "$client"; } 2> /dev/null
write_export 0.1.7-check.1 80
out=$(task test app app.MainTest)
if [ $? = 0 ] && [ "$(grep -c '^killing the test runner of app/test' "$b/target/teq/task.log")" = 2 ]; then pass "a client that leaves while its runner's JVM has not started has it killed, and the next test runs"; else fail "the runner killed at its start: $out"; fi
task test app > /dev/null
mkdir -p "$b/app/more"
echo 'object Added { val n: Int = "bad" }' > "$b/app/more/Added.scala"
out=$(task test app --changed)
code=$?
echo 'object Added { val n: Int = 1 }' > "$b/app/more/Added.scala"
again=$(task test app --changed)
rm -rf "$b/app/more"
if [ $code = 1 ] && [[ "$again" == *"every suite, its resident started anew since the last run"* ]] && [[ "$again" == *"4 suites, 5 passed"* ]]; then pass "--changed after a resident started anew runs every suite, its first build failing or not"; else fail "--changed after a restart ($code): $again"; fi
task test app > /dev/null
pid=$(next_runner)
task stop > /dev/null
sleep 1
if [ -n "$pid" ] && ! alive "$pid" && ! pgrep -f "$b/target/teq/app/test/runner.args" > /dev/null; then pass "stop ends the test runner launched for the next run"; else fail "stop left the runner $pid"; fi

# The forked runner's contract (docs/TOOLING.md, "Tests."), pinned on sbt 2.0.8's own worker (ForkTestMain of
# worker-2.0.8.jar, as sbt's ForkTests sends it a run) over the suites of the probe framework
# (tests/support/probe_framework, compiled by the javac at hand under --release 17): one worker runs a wave's tasks
# in order, then the tasks they returned (OrderA, OrderB, OrderChild); the loggers are forwarded as called, two
# workers' lines interleaved (LogA, LogB); a task's events are published once it returns, and a task that throws
# publishes, after its logged error, one Error of a SuiteSelector and no duration, its own events dropped (Throw;
# ThrowOne and ThrowTwo at once, each with its own exception and frames); the tasks a task returns wait for its
# whole wave though a worker is free (WaveA, WaveB, WaveChild); done() is called once the last wave is drained,
# what it returns printed nowhere; an event's getters read as it comes, a throwing one the task's throw though its
# selector is of no kind the worker writes (OddDuration); the debug lines' reads, a task error's event read as any
# event's, and an error whose report throws (DebugAudit, Audit, BrokenReport, BrokenTasks); the suites carrying
# fingerprints' copies, a throwable copied by its message, class and frames, a logger's null message, a definition
# serialized, a trace of null, the loggers' array emptied (Shown, OddReads); an event of no status (NullStatus); a
# framework of sbt's older interface runs through the worker's FrameworkWrapper (Legacy); a framework whose
# fingerprints cannot be had (Unprinted); in the worker's virtual layout, slf4j's provider registered in a resources
# directory beside slf4j-api is found (probe.ext.Provider). The lines each side writes are compared as
# tests/support/runner_contract.py makes them. teq's runner plays sbt's host too, of sbt's export (`load 1`): where
# the host's calls show, its own lines follow `=== teq`: once its worker has answered with no fork error, sbt's host
# asks each of its runners' done() and shows the summaries (Defaults.allTestGroupsTask, TestResultLogger), the probe
# framework's printing `probe: done` again and its summary; what the host throws (making a runner, discovering the
# fingerprints) fails the run before any worker, with no line of the worker's.
javac=${JAVAC:-${JAVA_HOME:+$JAVA_HOME/bin/}javac}
java=${JAVA_HOME:+$JAVA_HOME/bin/}java
interface=$M2/org/scala-sbt/test-interface/1.0/test-interface-1.0.jar
worker=$M2/org/scala-sbt/worker/2.0.8/worker-2.0.8.jar
gson=$M2/org/scala-sbt/gson/shaded-gson/2.13.1/shaded-gson-2.13.1.jar
probe=$work/probe
mkdir -p "$probe/classes"
if [ ! -f "$interface" ] || [ ! -f "$worker" ] || [ ! -f "$gson" ]; then
  fail "test-interface 1.0, sbt 2.0.8's worker or shaded-gson 2.13.1 is not in the coursier cache (incomplete validation)"
elif ! timeout 120 "$javac" --release 17 -nowarn -cp "$interface:$worker:$gson" -d "$probe/classes" $(find tests/support/probe_framework -name '*.java' | sort) > "$probe/javac.log" 2>&1; then
  fail "the probe framework does not compile: $(tail -5 "$probe/javac.log")"
else
  # contract <name> exact|relaxed <threads: 1, n or auto> <framework or suite>...: the expected lines on stdin, held
  # to the pinned worker's and to those of teq's runner (the committed classes teq embeds) given the same frameworks
  # and suites, a framework `<class>|<argument>|<suite>,<suite>...` and a bare suite the probe framework's, its
  # argument empty. teq's runner has test-interface alone on its class path and the probe framework's classes as the
  # run's class path (`load`); with CONTRACT_PATHS (entries separated by `:`), both sides take those entries as the
  # run's class path besides, the worker in its virtual layout (probe.Pinned's `probe.classpath`).
  contract() {
    local name=$1 mode=$2 threads=$3 bare= arg specs=() i class argument names suite entry virtual=()
    shift 3
    for arg; do case $arg in *"|"*) specs+=("$arg") ;; *) bare=${bare:+$bare,}$arg ;; esac; done
    [ -z "$bare" ] || specs+=("probe.Framework||$bare")
    cat > "$probe/$name.want"
    [ -z "${CONTRACT_PATHS:-}" ] || virtual=("-Dprobe.classpath=$CONTRACT_PATHS")
    timeout 60 "$java" "${virtual[@]}" -cp "$probe/classes:$interface:$worker:$gson" probe.Pinned "$threads" "${specs[@]}" > "$probe/$name.sbt" 2>&1
    {
      printf 'path\t%s\n' "$probe/classes"
      for entry in ${CONTRACT_PATHS//:/ }; do printf 'path\t%s\n' "$entry"; done
      for i in "${!specs[@]}"; do IFS='|' read -r class argument names <<< "${specs[$i]}"; printf 'framework\t%s\t%s\n' "$class" "$argument"; done
      # As sbt's host, of sbt's export: the suites as the definitions its selection starts from, one filter of them all,
      # as `testOnly` without patterns has (IncrementalTest.selectedFilter).
      printf 'load\t1\nrun\t0\t0\t%s\t1\n' "$threads"
      local defs=() suites=() filter=filter
      for i in "${!specs[@]}"; do
        IFS='|' read -r class argument names <<< "${specs[$i]}"
        for suite in ${names//,/ }; do
          filter+=$(printf '\t%s' "${#defs[@]}")
          defs+=("$(printf 'def\t%s\t0\t%s' "$i" "$suite")")
          suites+=("$(printf 'suite\t%s\t0\t0\t0\t%s' "$i" "$suite")")
        done
      done
      printf '%s\n' "${defs[@]}" "$filter" "${suites[@]}"
      printf 'go\nquit\n'
    } | timeout 60 "$java" -cp "src/task/runner:$interface" dev.teq.runner.Runner TOKEN7f3a > "$probe/$name.teq" 2>&1
    local sbt teq sbt_code teq_code teq_mode=$mode
    # Where teq's runner departs from the worker (docs/TOOLING.md, "Tests."), the lines after `=== teq <mode>` are its
    # own, held in that mode.
    if grep -q '^=== teq ' "$probe/$name.want"; then
      teq_mode=$(sed -n 's/^=== teq //p' "$probe/$name.want")
      sed '1,/^=== teq /d' "$probe/$name.want" > "$probe/$name.teq-want"
      sed -i '/^=== teq /,$d' "$probe/$name.want"
    else
      cp "$probe/$name.want" "$probe/$name.teq-want"
    fi
    sbt=$(python3 tests/support/runner_contract.py sbt - "$mode" "$probe/$name.want" < "$probe/$name.sbt")
    sbt_code=$?
    teq=$(python3 tests/support/runner_contract.py teq TOKEN7f3a "$teq_mode" "$probe/$name.teq-want" < "$probe/$name.teq")
    teq_code=$?
    if [ $sbt_code = 0 ] && [ $teq_code = 0 ]; then
      pass "teq's runner keeps the pinned worker's contract: $name"
    else
      fail "the contract $name: $sbt $teq"
    fi
  }
  contract order exact 1 probe.pin.OrderA probe.pin.OrderB <<'WANT'
exec probe.pin.OrderA
event probe.pin.OrderA Success probe.pin.OrderA test case 1 -
exec probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB test case 1 -
exec probe.pin.OrderChild
event probe.pin.OrderChild Success probe.pin.OrderChild test case 1 -
probe: done
=== teq exact
exec probe.pin.OrderA
event probe.pin.OrderA Success probe.pin.OrderA test case 1 -
exec probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB test case 1 -
exec probe.pin.OrderChild
event probe.pin.OrderChild Success probe.pin.OrderChild test case 1 -
probe: done
probe: done
probe: the summary done() returns
WANT
  contract logs relaxed 2 probe.pin.LogA probe.pin.LogB <<'WANT'
A begin
B between
A end
event probe.pin.LogA Success probe.pin.LogA test case 1 -
event probe.pin.LogB Success probe.pin.LogB test case 1 -
probe: done
=== teq relaxed
A begin
B between
A end
event probe.pin.LogA Success probe.pin.LogA test case 1 -
event probe.pin.LogB Success probe.pin.LogB test case 1 -
probe: done
probe: done
probe: the summary done() returns
WANT
  contract throw exact 1 probe.pin.Throw <<'WANT'
[error] Uncaught exception when running probe.pin.Throw: java.lang.RuntimeException: boom
forkError java.lang.RuntimeException: boom @ probe.pin.Throw.run
event probe.pin.Throw Error probe.pin.Throw suite 0 java.lang.RuntimeException: boom @ probe.pin.Throw.run
probe: done
WANT
  contract throws relaxed 2 probe.pin.ThrowOne probe.pin.ThrowTwo <<'WANT'
[error] Uncaught exception when running probe.pin.ThrowOne: java.lang.IllegalStateException: one
[error] Uncaught exception when running probe.pin.ThrowTwo: java.lang.IllegalArgumentException: two
forkError java.lang.IllegalStateException: one @ probe.pin.ThrowOne.one,probe.pin.ThrowOne.run
forkError java.lang.IllegalArgumentException: two @ probe.pin.ThrowTwo.two,probe.pin.ThrowTwo.run
event probe.pin.ThrowOne Error probe.pin.ThrowOne suite 0 java.lang.IllegalStateException: one @ probe.pin.ThrowOne.one,probe.pin.ThrowOne.run
event probe.pin.ThrowTwo Error probe.pin.ThrowTwo suite 0 java.lang.IllegalArgumentException: two @ probe.pin.ThrowTwo.two,probe.pin.ThrowTwo.run
probe: done
WANT
  # The review's counter-probe: an event of a selector that is not Serializable, refused by the worker's ForkEvent
  # before it is buffered, so that the task throws.
  contract selector exact 1 probe.pin.BadSelector <<'WANT'
[error] Uncaught exception when running probe.pin.BadSelector: java.lang.UnsupportedOperationException: Selector implementation must be Serializable, but probe.pin.BadSelector$1 is not.
forkError java.lang.UnsupportedOperationException: Selector implementation must be Serializable, but probe.pin.BadSelector$1 is not. @ probe.pin.BadSelector.run
event probe.pin.BadSelector Error probe.pin.BadSelector suite 0 java.lang.UnsupportedOperationException: Selector implementation must be Serializable, but probe.pin.BadSelector$1 is not. @ probe.pin.BadSelector.run
probe: done
WANT
  # Two frameworks of one fingerprint: the worker gives the suite to each (ForkTestMain.runTests' matches), the twin
  # running it after the probe framework; the worker calls the probe framework's done() before the twin runs, teq's
  # runner every framework's done() once the run's last phase has drained, as sbt runs its groups in process.
  contract twin exact 1 'probe.Framework||probe.pin.OrderB' 'probe.Twin||' <<'WANT'
exec probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB test case 1 -
probe: done
twin probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB suite 1 -
=== teq exact
exec probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB test case 1 -
twin probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB suite 1 -
probe: done
probe: done
probe
probe: the summary done() returns
WANT
  # The review's counter-probes: a framework that fails to make its runner, or its tasks, or whose done() throws, ends
  # the run, no framework after it run (the probe framework's OrderB never runs); done()'s hook, left in place, calls
  # it again as the JVM ends, which prints its exception. sbt's host makes the runners first (createTestRunners), so
  # that one that cannot be made fails the run there, before the worker.
  contract runner exact 1 'probe.Failing|runner|probe.pin.FailingCase' probe.pin.OrderB <<'WANT'
[error] Uncaught exception when running tests: java.lang.IllegalStateException: runner-error
forkError java.lang.IllegalStateException: runner-error
=== teq exact
forkError java.lang.IllegalStateException: runner-error
WANT
  contract tasks exact 1 'probe.Failing|tasks|probe.pin.FailingCase' probe.pin.OrderB <<'WANT'
[error] Uncaught exception when running tests: java.lang.IllegalStateException: tasks-error
forkError java.lang.IllegalStateException: tasks-error
WANT
  # teq's runner runs the probe framework's suite before the done() calls, the probe framework's done() never called
  # by the run once the failing one has thrown, its hook calling it as the JVM ends, beside the failing one's, in
  # either order.
  contract done exact 1 'probe.Failing|done|probe.pin.FailingCase' probe.pin.OrderB <<'WANT'
exec probe.pin.FailingCase
event probe.pin.FailingCase Success probe.pin.FailingCase suite 1 -
[error] Uncaught exception when running tests: java.lang.IllegalStateException: done-error
forkError java.lang.IllegalStateException: done-error
Exception in thread "Thread-0" java.lang.IllegalStateException: done-error
=== teq unordered
exec probe.pin.FailingCase
event probe.pin.FailingCase Success probe.pin.FailingCase suite 1 -
exec probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB test case 1 -
[error] Uncaught exception when running tests: java.lang.IllegalStateException: done-error
forkError java.lang.IllegalStateException: done-error
Exception in thread "Thread-0" java.lang.IllegalStateException: done-error
probe: done
WANT
  # The second review's counter-probe: past its fork error the worker goes on, its framework's done() releasing the
  # resource the throwing task acquired.
  contract cleanup exact 1 probe.pin.Cleanup <<'WANT'
[error] Uncaught exception when running probe.pin.Cleanup: java.lang.IllegalStateException: cleanup-error
forkError java.lang.IllegalStateException: cleanup-error @ probe.pin.Cleanup.run
event probe.pin.Cleanup Error probe.pin.Cleanup suite 0 java.lang.IllegalStateException: cleanup-error @ probe.pin.Cleanup.run
probe: done
probe: resource released
WANT
  # The second review's counter-probe: an event of a Serializable selector of none of test-interface's kinds is taken,
  # and fails when the task's events are sent, outside the task's catch: the future's failure logged, no fork error,
  # the task's events and the task it returned lost, the run reaching done().
  contract odd exact 1 probe.pin.OddKind <<'WANT'
odd accepted
[error] Failed to execute task java.util.concurrent.FutureTask[Completed exceptionally: cannot serialize probe.pin.OddSelector; did you forget to register a subtype?]
probe: done
=== teq exact
odd accepted
[error] Failed to execute task java.util.concurrent.FutureTask[Completed exceptionally: cannot serialize probe.pin.OddSelector; did you forget to register a subtype?]
probe: done
probe: done
probe: the summary done() returns
WANT
  # A counter-probe: an event of a Serializable selector of an unknown kind whose duration cannot be had: ForkEvent
  # reads every getter as the event comes, before gson refuses the selector, so the task throws.
  contract duration exact 1 probe.pin.OddDuration <<'WANT'
[error] Uncaught exception when running probe.pin.OddDuration: java.lang.IllegalStateException: duration-error
forkError java.lang.IllegalStateException: duration-error @ probe.pin.OddDuration.run
event probe.pin.OddDuration Error probe.pin.OddDuration suite 0 java.lang.IllegalStateException: duration-error @ probe.pin.OddDuration.run
probe: done
WANT
  # The review's counter-probe: a throwable given to the loggers' trace is the worker's fork error, verbose or not.
  contract trace exact 1 probe.pin.Trace <<'WANT'
forkError java.lang.IllegalStateException: trace-error @ probe.pin.Trace.run
event probe.pin.Trace Success probe.pin.Trace test case 1 -
probe: done
WANT
  contract wave relaxed 2 probe.pin.WaveA probe.pin.WaveB <<'WANT'
exec probe.pin.WaveA
exec probe.pin.WaveB ends
exec probe.pin.WaveChild
event probe.pin.WaveA Success probe.pin.WaveA test case 1 -
event probe.pin.WaveB Success probe.pin.WaveB test case 1 -
event probe.pin.WaveChild Success probe.pin.WaveChild test case 1 -
probe: done
=== teq relaxed
exec probe.pin.WaveA
exec probe.pin.WaveB ends
exec probe.pin.WaveChild
event probe.pin.WaveA Success probe.pin.WaveA test case 1 -
event probe.pin.WaveB Success probe.pin.WaveB test case 1 -
event probe.pin.WaveChild Success probe.pin.WaveChild test case 1 -
probe: done
probe: done
probe: the summary done() returns
WANT
  # Counter-probes of the worker's task and reporting branches: a returned task whose definition's fingerprint cannot
  # be shown throws at the debug line made before it runs, never running (ForkTestMain.runTest); a task that throws, its
  # definition's fingerprint failing a getter, fails its future making its Error event (testError, testEvent,
  # ForkEvent), no event of it sent; a framework's error whose report throws is the worker's internal error (Run.run,
  # internalError).
  contract debugread exact 1 'probe.DebugAudit||probe.Root' <<'WANT'
[error] Uncaught exception when running probe.Child: java.lang.IllegalStateException: debug-read-error
forkError java.lang.IllegalStateException: debug-read-error
event probe.Child Error probe.Child suite 0 java.lang.IllegalStateException: debug-read-error
WANT
  contract errorread exact 1 'probe.Audit||probe.Root' <<'WANT'
[error] Uncaught exception when running probe.Child: java.lang.IllegalStateException: task-error
forkError java.lang.IllegalStateException: task-error
[error] Failed to execute task java.util.concurrent.FutureTask[Completed exceptionally: fingerprint-read-error]
WANT
  # BrokenReport's throw comes from its fingerprints(), which sbt's host asks first, reflectively: its discovery fails
  # with what wraps it, whose report does not throw, before any worker.
  contract internal exact 1 'probe.BrokenReport||probe.Root' <<'WANT'
Internal error when running tests: java.lang.IllegalArgumentException: report-error
=== teq exact
forkError java.lang.reflect.InvocationTargetException: null
WANT
  # A framework's error whose report throws in the worker, past sbt's host: the worker's internal error, after which it
  # answers as at its end (the probe framework's OrderB never runs), and sbt's host, its run done, asks its runners'
  # done() and shows the summaries (Defaults.allTestGroupsTask, TestResultLogger).
  contract internalrun exact 1 'probe.BrokenTasks||probe.pin.BrokenCase' probe.pin.OrderB <<'WANT'
Internal error when running tests: java.lang.IllegalArgumentException: report-error
=== teq exact
Internal error when running tests: java.lang.IllegalArgumentException: report-error
probe: done
probe
probe: the summary done() returns
WANT
  # Counter-probes: a fingerprint that cannot be hashed reaches no definition, the suites carrying sbt's copies
  # (ForkTests.forkFingerprint), and one of no suite whose requireNoArgConstructor throws is never asked it, so the
  # suite runs; a throwable whose cause cannot be shown is copied by its message, class and frames (ForkError), its fork
  # error sent; a logger's message of null shows nothing; a definition serializes, its copy Serializable; a trace of
  # null throws back to the framework (a pin: it did before); the loggers' array emptied by a task leaves the worker's
  # own lines alone.
  contract fingerscan exact 1 'probe.Shown||probe.Root' <<'WANT'
ROOT RAN
WANT
  contract causeread exact 1 'probe.OddReads|cause|probe.Root' <<'WANT'
[error] Uncaught exception when running probe.Root: java.lang.RuntimeException: x
forkError java.lang.RuntimeException: x
event probe.Root Error probe.Root suite 0 java.lang.RuntimeException: x
WANT
  contract nulllog exact 1 'probe.OddReads|nulllog|probe.Root' <<'WANT'
LOGGED
WANT
  contract serialize exact 1 'probe.OddReads|serialize|probe.Root' <<'WANT'
SERIALIZED
WANT
  contract tracenull exact 1 'probe.OddReads|tracenull|probe.Root' <<'WANT'
TRACE THREW java.lang.NullPointerException
WANT
  contract nulllogger exact 1 'probe.OddReads|nulllogger|probe.Root' <<'WANT'
event probe.Root Success probe.Root test case 1 -
WANT
  # An event of no status: the worker's ForkEvent carries it (sbt's host counting it as none, SuiteResult.apply), and
  # the task's other events with it.
  contract nullstatus exact 1 probe.pin.NullStatus <<'WANT'
event probe.pin.NullStatus null probe.pin.NullStatus test none 1 -
event probe.pin.NullStatus Success probe.pin.NullStatus test case 1 -
probe: done
=== teq exact
event probe.pin.NullStatus null probe.pin.NullStatus test none 1 -
event probe.pin.NullStatus Success probe.pin.NullStatus test case 1 -
probe: done
probe: done
probe: the summary done() returns
WANT
  # Counter-probes: the worker's loop over its framework's fingerprints reads each member as it reaches it, so that one
  # a getter replaces meanwhile is the one met (LoopMutating: its first fingerprint's first module read replaces the
  # second by a third), teq's runner first making sbt's host's calls of its own instance; and every framework's
  # definition of a suite holds the suite's one selectors array (SelA writing into it, SelB seeing what it wrote). On
  # sbt's side the harness's copy of the definition's fingerprint reads instance 1's; on teq's, sbt's host's discovery
  # reads its own instance's two (the array's members as they were when asked, toList), then filteredFrameworks' first
  # match and the copy, the worker's instance 2 after.
  contract loopread exact 1 'probe.LoopMutating||probe.pin.OrderB' <<'WANT'
instance 1 A isModule
instance 2 A isModule
instance 2 C isModule
exec probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB test case 1 -
probe: done
=== teq exact
instance 1 A isModule
instance 1 B isModule
instance 1 A isModule
instance 1 A isModule
instance 1 A isModule
instance 2 A isModule
instance 2 C isModule
exec probe.pin.OrderB
event probe.pin.OrderB Success probe.pin.OrderB test case 1 -
probe: done
probe: done
probe: the summary done() returns
WANT
  contract selectors exact 1 'probe.SelA||probe.pin.OrderB' 'probe.SelB||' <<'WANT'
A sees [TestSelector(mutated-by-A)]
B sees [TestSelector(mutated-by-A)]
WANT
  # sbt's host's selection over 20,000 definitions, processOptions' distinct finding a definition's equals by its hash
  # (a HashSet's bucket): under 100 ms by the runner's own count, which no worker joins, no suite being selected, the
  # frameworks loaded and nothing thrown, so that the selection ran over them all (some 20 to 35 ms here; comparing each
  # definition with every one kept before it took some 800 ms).
  {
    printf 'path\t%s\nframework\tprobe.Framework\t\nload\t1\nrun\t0\t0\t1\t1\n' "$probe/classes"
    seq 0 19999 | awk '{printf "def\t0\t0\tprobe.Suite%d\n", $1}'
    printf 'filter\ngo\nquit\n'
  } | timeout 60 "$java" -cp "src/task/runner:$interface" dev.teq.runner.Runner TOKEN7f3a > "$probe/selection.teq" 2>&1
  ms=$(awk -F'\t' '$1 == "TOKEN7f3a" && $2 == "done" {print $3}' "$probe/selection.teq")
  if [ -n "$ms" ] && [ "$ms" -lt 100 ] && grep -q '^TOKEN7f3a	loaded$' "$probe/selection.teq" \
    && ! grep -qE '^TOKEN7f3a	(throwable|forkError|missing)(	|$)' "$probe/selection.teq"; then
    pass "sbt's host's selection of 20,000 definitions in ${ms} ms, a definition compared only with those of its hash"
  else
    fail "the host's selection of 20,000 definitions (${ms:-no} ms): $(tail -3 "$probe/selection.teq")"
  fi
  # A framework of sbt's older interface (org.scalatools.testing), which the worker runs through its FrameworkWrapper
  # (ForkTestMain.runTests): its event a TestSelector of the test's name, with no duration.
  contract legacy exact 1 'probe.Legacy|argument|probe.pin.OrderB' <<'WANT'
legacy probe.pin.OrderB argument
event probe.pin.OrderB Success probe.pin.OrderB test legacy case -1 -
WANT
  # A framework whose fingerprints cannot be had: the worker's run error, no framework after it run (the probe
  # framework's OrderB never runs); sbt's host, asking them reflectively first (Tests.discover,
  # TestFramework.getFingerprints), fails its discovery with what wraps the throw, before any worker.
  contract fingerprints exact 1 'probe.Unprinted||probe.pin.FailingCase' probe.pin.OrderB <<'WANT'
[error] Uncaught exception when running tests: java.lang.IllegalStateException: fingerprints-error
forkError java.lang.IllegalStateException: fingerprints-error
=== teq exact
forkError java.lang.reflect.InvocationTargetException: null
WANT
  # slf4j-api below the runner, in the run's class loader beside a resources directory registering slf4j-simple's
  # provider (its jar without the registration): slf4j finds it through its own class loader, as the worker's virtual
  # layout does (WorkerMain.test), where a JVM class path holding slf4j-api above the run's loader gives slf4j's no-op
  # factory.
  slf4j=$M2/org/slf4j/slf4j-api/2.0.18/slf4j-api-2.0.18.jar
  simple=$M2/org/slf4j/slf4j-simple/2.0.18/slf4j-simple-2.0.18.jar
  if [ ! -f "$slf4j" ] || [ ! -f "$simple" ]; then
    fail "slf4j-api 2.0.18 or slf4j-simple 2.0.18 is not in the coursier cache (incomplete validation)"
  elif ! timeout 120 "$javac" --release 17 -nowarn -cp "$probe/classes:$interface:$slf4j" -d "$probe/provider" tests/support/probe_provider/probe/ext/Provider.java > "$probe/provider.log" 2>&1; then
    fail "the provider suite does not compile: $(tail -5 "$probe/provider.log")"
  else
    mkdir -p "$probe/provider-resources/META-INF/services"
    echo org.slf4j.simple.SimpleServiceProvider > "$probe/provider-resources/META-INF/services/org.slf4j.spi.SLF4JServiceProvider"
    python3 - "$simple" "$probe/simple-unregistered.jar" <<'PY'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1]) as src, zipfile.ZipFile(sys.argv[2], "w") as dst:
    for entry in src.infolist():
        if entry.filename != "META-INF/services/org.slf4j.spi.SLF4JServiceProvider":
            dst.writestr(entry, src.read(entry.filename))
PY
    CONTRACT_PATHS="$probe/provider:$slf4j:$probe/simple-unregistered.jar:$probe/provider-resources" contract provider exact 1 probe.ext.Provider <<'WANT'
factory org.slf4j.simple.SimpleLoggerFactory
event probe.ext.Provider Success probe.ext.Provider test provider 1 -
probe: done
=== teq exact
factory org.slf4j.simple.SimpleLoggerFactory
event probe.ext.Provider Success probe.ext.Provider test provider 1 -
probe: done
probe: done
probe: the summary done() returns
WANT
  fi
fi

# The pool through teq (docs/TOOLING.md, "Tests."), over an export of its own: a project `pool` whose suites are the
# probe framework's (its jar on the test class path), its test configuration's `parallelism` each scenario's. Its
# runner's first argument names the record its tasks append to (each start and end with its thread, done() the most
# tasks at once and the threads), which the scenarios read: four suites meeting in pairs on a pool of 2, at most 2 at
# once on 2 threads; four meeting at once once the lock says 4; one worker's order (a task, the next, then the task
# the first returned) and a pool of 3's waves (the child after its wave, a worker free); a task that reports a success
# then throws, as the worker reports it, its fork error ending the run as sbt's harness; an event of a selector that
# is not Serializable refused, its task throwing, and one of a Serializable selector of an unknown kind taken, the
# task's events lost when sent, the run going on; two tasks throwing at once, the first fork error ending the run with
# its own frames; past a fork error, the run's tasks in flight finishing and its framework's done() releasing what a
# task acquired, out of the client's sight; a throwable traced by the loggers failing the run; a framework that fails
# to make its runner or its tasks ending the run before the next framework, one whose done() throws ending it once
# every framework's suites have run; a suite of two
# frameworks' fingerprint run by each; eight suites of 50 events each on 4 threads, the counts whole and each suite's
# events together; two suites' log lines as their loggers were called; a run's pool alone alive in its JVM, the run's
# loader its threads'; a library's state that would outlive a run in a JVM kept across runs (an executor whose thread
# took the first run's class loader as its context loader, a count of uses), which the next run, in a JVM of its own,
# does not inherit; a spent runner a shutdown hook holds as it quits, which `stop` waits for within its bound and
# kills; an absent field the processors the runner's JVM counts (3, by -XX:ActiveProcessorCount); a malformed one
# refused on its line.
pl=$work/pool
if [ -f "$probe/classes/probe/Framework.class" ]; then
  mkdir -p "$pl/pool/src/pool" "$pl/pool/test/pool" "$pl/project" "$pl/target/teq" "$pl/lib"
  python3 - "$probe/classes" "$pl/lib/probe.jar" <<'PY'
import os, sys, zipfile
classes, jar = sys.argv[1:]
with zipfile.ZipFile(jar, "w", zipfile.ZIP_DEFLATED) as z:
    for root, _, files in sorted(os.walk(classes)):
        for f in sorted(files):
            z.write(os.path.join(root, f), os.path.relpath(os.path.join(root, f), classes))
PY
  printf 'package pool\n\nobject Pool:\n  val n: Int = 1\n' > "$pl/pool/src/pool/Pool.scala"
  cat > "$pl/pool/test/pool/Suites.scala" <<'SCALA'
package pool

import probe.{Context, Suite}

abstract class Meet(barrier: String, parties: Int) extends Suite:
  def run(c: Context): Unit =
    c.arrive(barrier, parties)
    c.pass("met")

class Pair1 extends Meet("pair", 2)
class Pair2 extends Meet("pair", 2)
class Pair3 extends Meet("pair", 2)
class Pair4 extends Meet("pair", 2)
class Quad1 extends Meet("quad", 4)
class Quad2 extends Meet("quad", 4)
class Quad3 extends Meet("quad", 4)
class Quad4 extends Meet("quad", 4)
class Trio1 extends Meet("trio", 3)
class Trio2 extends Meet("trio", 3)
class Trio3 extends Meet("trio", 3)
class Trio4 extends Meet("trio", 3)
class Trio5 extends Meet("trio", 3)
class Trio6 extends Meet("trio", 3)

class Parent extends Suite:
  def run(c: Context): Unit =
    c.pass("case")
    c.nest("pool.Child")
    c.signal("parent")

class Sibling extends Suite:
  def run(c: Context): Unit =
    c.await("parent")
    Thread.sleep(300)
    c.record("sibling ends")
    c.pass("case")

class Child extends Suite:
  def run(c: Context): Unit = c.pass("case")

class Boom extends Suite:
  def run(c: Context): Unit =
    c.pass("before")
    throw new RuntimeException("boom")

class Cleanup extends Suite:
  def run(c: Context): Unit =
    c.resource()
    throw new IllegalStateException("cleanup-error")

class Slow extends Suite:
  def run(c: Context): Unit =
    c.signal("slow")
    Thread.sleep(1500)
    c.record("slow completed")
    c.pass("case")

class Tracing extends Suite:
  def run(c: Context): Unit =
    c.await("slow")
    Thread.sleep(300)
    c.trace(new IllegalStateException("wave-error"))
    c.pass("case")

class Traced extends Suite:
  def run(c: Context): Unit =
    c.trace(new IllegalStateException("trace-error"))
    c.pass("case")

class BadSelector extends Suite:
  def run(c: Context): Unit = c.event(new sbt.testing.Selector {}, sbt.testing.Status.Success, null)

class OddSelector extends sbt.testing.Selector with java.io.Serializable

class OddKind extends Suite:
  def run(c: Context): Unit =
    try
      c.event(new OddSelector, sbt.testing.Status.Success, null)
      c.record("odd accepted")
    catch case _: UnsupportedOperationException => c.record("odd caught")
    c.pass("case")

class FailingCase extends probe.FailingSuite

class Hook extends Suite:
  def run(c: Context): Unit =
    Runtime.getRuntime.addShutdownHook(new Thread(() => Thread.sleep(60000)))
    c.record("hook pid " + ProcessHandle.current.pid)
    c.pass("hook")

class Clash1 extends Suite:
  def run(c: Context): Unit =
    c.arrive("clash", 2)
    one()
  def one(): Unit = throw new IllegalStateException("one")

class Clash2 extends Suite:
  def run(c: Context): Unit =
    c.arrive("clash", 2)
    two()
  def two(): Unit = throw new IllegalArgumentException("two")

abstract class Many extends Suite:
  def run(c: Context): Unit =
    for i <- 1 to 50 do
      c.pass(s"case $i")
      Thread.`yield`()

class Many1 extends Many
class Many2 extends Many
class Many3 extends Many
class Many4 extends Many
class Many5 extends Many
class Many6 extends Many
class Many7 extends Many
class Many8 extends Many

class Talk1 extends Suite:
  def run(c: Context): Unit =
    c.info("one begins")
    c.signal("one")
    c.await("two")
    c.info("one ends")
    c.pass("case")

class Talk2 extends Suite:
  def run(c: Context): Unit =
    c.await("one")
    c.info("two between")
    c.signal("two")
    c.pass("case")

class Pools extends Suite:
  def run(c: Context): Unit =
    c.record("pools " + c.pools())
    c.pass("case")

class Outlives extends Suite:
  def run(c: Context): Unit =
    val found = outlive.Outlive.found("pool-resource.txt")
    c.record(found)
    if !found.startsWith("found true ") then throw new IllegalStateException(s"pool-resource.txt not found through the library thread's context loader: $found")
    c.pass("found")
SCALA
  mkdir -p "$pl/pool/test-resources"
  echo resource > "$pl/pool/test-resources/pool-resource.txt"
  echo 'lazy val pool = project' > "$pl/build.sbt"
  echo 'sbt.version=2.0.8' > "$pl/project/build.properties"
  # pool_export <parallelism, or absent> [<java option>]; FAILING names where the failing framework, listed first,
  # fails; TWIN lists the twin framework, of the probe framework's fingerprint, last.
  pool_export() {
    python3 - "$pl" "$lib" "$lib3" "$interface" "$1" "${2:-}" <<'PY'
import hashlib, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
root, lib, lib3, interface, parallelism, option = sys.argv[1:]
m2 = lib[: lib.index("/maven2/") + len("/maven2/")]
def artifact(path):
    data = open(path, "rb").read()
    parts = path[len(m2):].split("/")
    return ":".join([".".join(parts[:-3]), parts[-3], parts[-2]]), f"maven-central {hashlib.sha1(data).hexdigest()} {len(data)}"
table = dict([artifact(lib3), artifact(lib), artifact(interface)])
flags = {"ignoredScalacOptions": [], "kindProjector": False, "strictEquality": False, "werror": False}
test = {"classpath": [{"configuration": "compile", "project": "pool"}] + list(table) + [{"file": "lib/probe.jar"}], "flags": flags, "resources": ["pool/test-resources"], "sources": ["pool/test"],
        "baseDirectory": ".", "envVars": {}, "exclude": [], "fork": True, "javaOptions": [option] if option else [],
        "frameworks": ([{"arguments": [os.environ["FAILING"]], "class": "probe.Failing"}] if os.environ.get("FAILING") else []) + [{"arguments": ["record.txt"], "class": "probe.Framework"}]
                      + ([{"arguments": [], "class": "probe.Twin"}] if os.environ.get("TWIN") else [])}
if parallelism != "absent":
    test["parallelism"] = int(parallelism) if parallelism.lstrip("-").isdigit() else parallelism
project = {"base": "pool", "platform": "jvm", "scalaVersion": "3.8.4", "configurations": {
    "compile": {"classpath": [k for k in table if "test-interface" not in k], "flags": flags, "generators": [], "mainClasses": [], "resources": [], "sources": ["pool/src"]}, "test": test}}
inputs = {f: hashlib.sha256(open(os.path.join(root, f), "rb").read()).hexdigest() for f in ["build.sbt", "project/build.properties"]}
digest = hashlib.sha256("".join(f"{f}\0{d}\n" for f, d in sorted(inputs.items())).encode()).hexdigest()
export = {"teq": "0.1.7-check.1", "format": 1, "binaries": {}, "inputs": {"files": inputs, "sha256": digest}, "java": {"outputVersion": 17},
          "repositories": [{"id": "maven-central", "url": "https://repo1.maven.org/maven2/"}], "jars": table, "projects": {"pool": project}}
open(os.path.join(root, "target/teq/teq.lock"), "w", encoding="utf-8").write(lock.canonical(export))
PY
  }
  pt() { : > "$pl/record.txt"; (cd "$pl" && timeout 150 "$TEQ" test pool "$@" 2>&1); }
  pool_export 2
  out=$(pt 'pool.Pair*' --verbose)
  code=$?
  if [ $code = 0 ] && [[ "$out" == *"pool: 4 suites, 4 passed, 0 failed"* ]] && [[ "$out" == *"[debug] Create a test executor with a thread pool of 2 threads."* ]] && [ "$(grep '^done ' "$pl/record.txt" | tr '\n' ',')" = "done 2 2,done 0 0," ]; then
    pass "a pool of the lock's 2: four suites meeting in pairs, at most 2 at once on 2 threads"
  else
    fail "the pool of 2: $out // $(cat "$pl/record.txt")"
  fi
  pool_export 4
  out=$(pt 'pool.Quad*')
  code=$?
  if [ $code = 0 ] && [[ "$out" == *"pool: 4 suites, 4 passed, 0 failed"* ]] && [ "$(grep '^done ' "$pl/record.txt" | tr '\n' ',')" = "done 4 4,done 0 0," ]; then
    pass "a count changed in the lock is the next run's"
  else
    fail "the changed count: $out // $(cat "$pl/record.txt")"
  fi
  pool_export 1
  out=$(pt pool.Parent pool.Sibling)
  code=$?
  order=$(sed -E 's/ pool-[0-9]+-thread-[0-9]+$//' "$pl/record.txt" | tr '\n' ',')
  if [ $code = 0 ] && [[ "$out" == *"pool: 2 suites, 3 passed, 0 failed"* ]] && [ "$order" = "start pool.Parent,end pool.Parent,start pool.Sibling,sibling ends,end pool.Sibling,start pool.Child,end pool.Child,done 1 1,done 0 0," ]; then
    pass "one thread: a wave's tasks in order, then the task the first returned"
  else
    fail "one thread's order: $out // $order"
  fi
  pool_export 3
  out=$(pt pool.Parent pool.Sibling)
  code=$?
  child=$(grep -n '^start pool.Child ' "$pl/record.txt" | cut -d: -f1)
  ends=$(grep -n '^sibling ends' "$pl/record.txt" | cut -d: -f1)
  if [ $code = 0 ] && [[ "$out" == *"pool: 2 suites, 3 passed, 0 failed"* ]] && [ -n "$child" ] && [ -n "$ends" ] && [ "$child" -gt "$ends" ] && grep -q '^start pool.Child pool-[0-9]*-thread-' "$pl/record.txt" && [ "$(tail -1 "$pl/record.txt" | cut -d' ' -f1)" = done ]; then
    pass "a pool of 3: the task a task returns waits for its whole wave on the pool, a worker free, and done() after it"
  else
    fail "the waves: $out // $(cat "$pl/record.txt")"
  fi
  pool_export 2
  : > "$work/pool-events"
  out=$(pt pool.Boom --events "$work/pool-events")
  code=$?
  if [ $code = 1 ] && [[ "$out" == *"[error] Uncaught exception when running pool.Boom: java.lang.RuntimeException: boom"* ]] && [[ "$out" == *"[error] java.lang.RuntimeException: boom"* ]] \
    && [[ "$out" == *"[error]     at pool.Boom.run("* ]] && [[ "$out" == *"pool: the run failed: java.lang.RuntimeException: boom (built in "* ]] && [[ "$out" != *" suite, "* ]] && [ ! -s "$work/pool-events" ]; then
    pass "a task that reports a success then throws: its error logged, its fork error ending the run as sbt's harness, no summary"
  else
    fail "the throwing task ($code): $out // $(cat "$work/pool-events")"
  fi
  out=$(pt 'pool.Clash*')
  code=$?
  failed=$(printf '%s\n' "$out" | sed -n 's/^pool: the run failed: \(.*\) (built in .*$/\1/p')
  frame=$(printf '%s\n' "$out" | grep -A1 "^\[error\] $failed\$" | tail -1)
  case $failed in
    "java.lang.IllegalStateException: one") want="[error]     at pool.Clash1.one(" ;;
    "java.lang.IllegalArgumentException: two") want="[error]     at pool.Clash2.two(" ;;
    *) want=none ;;
  esac
  if [ $code = 1 ] && [[ "$frame" == "$want"* ]] && [[ "$out" != *" suites, "* ]]; then
    pass "two tasks throwing at once: the first fork error ends the run, with its own exception and frames"
  else
    fail "the two throws ($code, $failed): $out"
  fi
  # The second review's counter-probes: the runner of a run that failed at its fork error is retired as sbt's ForkTests
  # leaves its worker once it has closed its input, its tasks in flight finishing and its framework's done() running,
  # what it writes past the error never reaching the client; killed only past the stop bound.
  pool_export 1
  out=$(pt pool.Cleanup)
  code=$?
  for _ in $(seq 100); do [ ! -e "$pl/record.txt.resource" ] && grep -q '^done ' "$pl/record.txt" && break; sleep 0.1; done
  if [ $code = 1 ] && [[ "$out" == *"pool: the run failed: java.lang.IllegalStateException: cleanup-error"* ]] && [[ "$out" != *"resource released"* ]] \
    && grep -q '^resource acquired' "$pl/record.txt" && [ ! -e "$pl/record.txt.resource" ]; then
    pass "a run that failed at its fork error still has its framework's done() release what the task acquired, out of the client's sight"
  else
    fail "the cleanup after the fork error ($code): $out // $(cat "$pl/record.txt")"
  fi
  pool_export 2
  out=$(pt pool.Slow pool.Tracing)
  code=$?
  for _ in $(seq 100); do grep -q '^done ' "$pl/record.txt" && break; sleep 0.1; done
  if [ $code = 1 ] && [[ "$out" == *"pool: the run failed: java.lang.IllegalStateException: wave-error"* ]] && [[ "$out" != *"probe: done"* ]] \
    && grep -q '^slow completed' "$pl/record.txt" && grep -q '^done ' "$pl/record.txt"; then
    pass "a task in flight at another's fork error finishes, and done() runs, after the run's end is reported"
  else
    fail "the task in flight at the fork error ($code): $out // $(cat "$pl/record.txt")"
  fi
  out=$(pt pool.BadSelector)
  code=$?
  if [ $code = 1 ] && [[ "$out" == *"[error] Uncaught exception when running pool.BadSelector: java.lang.UnsupportedOperationException: Selector implementation must be Serializable, but pool.BadSelector\$\$anon\$"*" is not."* ]] \
    && [[ "$out" == *"pool: the run failed: java.lang.UnsupportedOperationException: Selector implementation must be Serializable"* ]] && [[ "$out" != *"1 passed"* ]]; then
    pass "an event of a selector that is not Serializable is refused before it is buffered, its task throwing"
  else
    fail "the refused selector ($code): $out"
  fi
  out=$(pt pool.OddKind)
  code=$?
  if [ $code = 0 ] && [[ "$out" == *"[error] Failed to execute task java.util.concurrent.FutureTask@"*"[Completed exceptionally: java.lang.UnsupportedOperationException: cannot serialize pool.OddSelector; did you forget to register a subtype?]"* ]] \
    && [[ "$out" == *"pool: 1 suite, 0 passed, 0 failed"* ]] && [[ "$out" != *"the run failed"* ]] && grep -q '^odd accepted' "$pl/record.txt"; then
    pass "an event of a Serializable selector of an unknown kind is taken, its task's events lost when sent, the run going on to its end"
  else
    fail "the selector of an unknown kind ($code): $out // $(cat "$pl/record.txt")"
  fi
  ended=
  for where in runner tasks done; do
    FAILING=$where pool_export 2
    out=$(pt pool.FailingCase pool.Pools)
    code=$?
    # done() is called once every framework's suites have run, the next framework's among them.
    if [ "$where" = done ]; then next=1; else next=0; fi
    # sbt's host makes the runners before its worker starts: one that cannot be made fails the run there, with no
    # line of the worker's.
    if [ "$where" = runner ]; then worker=0; else worker=1; fi
    [ $code = 1 ] && [ "$([[ "$out" == *"[error] Uncaught exception when running tests: java.lang.IllegalStateException: $where-error"* ]] && echo 1 || echo 0)" = "$worker" ] \
      && [[ "$out" == *"pool: the run failed: java.lang.IllegalStateException: $where-error"* ]] && [ "$(grep -c '^start pool.Pools' "$pl/record.txt")" = "$next" ] || break
    ended="$ended $where"
  done
  if [ "$ended" = " runner tasks done" ]; then
    pass "a framework that fails to make its runner fails the run in sbt's host, its tasks ends the worker's run, the next framework not run; one whose done() throws, once every framework's suites have run, ends it after them"
  else
    fail "the failing framework ($where, $code): $out // $(cat "$pl/record.txt")"
  fi
  TWIN=1 pool_export 2
  out=$(pt pool.Child)
  code=$?
  if [ $code = 0 ] && [[ "$out" == *"twin pool.Child"* ]] && [[ "$out" == *"pool: 1 suite, 2 passed, 0 failed"* ]] && grep -q '^start pool.Child ' "$pl/record.txt"; then
    pass "a suite of two frameworks' fingerprint runs on each, as the worker matches them"
  else
    fail "the twin frameworks ($code): $out"
  fi
  pool_export 2
  out=$(pt pool.Traced)
  code=$?
  if [ $code = 1 ] && [[ "$out" == *"[error] java.lang.IllegalStateException: trace-error"* ]] && [[ "$out" == *"[error]     at pool.Traced.run("* ]] \
    && [[ "$out" == *"pool: the run failed: java.lang.IllegalStateException: trace-error"* ]] && [[ "$out" != *"1 passed"* ]]; then
    pass "a throwable given to the loggers' trace fails the run, verbose or not, though its suite reported a success"
  else
    fail "the traced throwable ($code): $out"
  fi
  pool_export 4
  : > "$work/pool-events"
  out=$(pt 'pool.Many*' --events "$work/pool-events")
  code=$?
  # A case's line has five fields, a suite's that ran three (`<project> <suite> ran`, after the cases).
  runs=$(awk -F'\t' 'NF > 3' "$work/pool-events" | cut -f2 | uniq | wc -l | tr -d ' ')
  ran=$(awk -F'\t' 'NF == 3 && $3 == "ran"' "$work/pool-events" | cut -f2 | sort -u | wc -l | tr -d ' ')
  if [ $code = 0 ] && [[ "$out" == *"pool: 8 suites, 400 passed, 0 failed"* ]] && [ "$(awk -F'\t' 'NF > 3' "$work/pool-events" | wc -l | tr -d ' ')" = 400 ] && [ "$runs" = 8 ] && [ "$ran" = 8 ]; then
    pass "eight suites on 4 threads: the counts whole, each suite's events together, each suite's run named"
  else
    fail "the counts under the pool ($runs runs of suites): $out"
  fi
  pool_export 2
  out=$(pt 'pool.Talk*')
  code=$?
  if [ $code = 0 ] && [ "$(printf '%s\n' "$out" | grep -E '^(one|two) ' | tr '\n' ',')" = "one begins,two between,one ends," ]; then
    pass "two suites' loggers forwarded as called, their lines interleaved"
  else
    fail "the interleaved loggers: $out"
  fi
  for _ in 1 2 3; do
    out=$(pt pool.Pools)
    pools=$(grep '^pools ' "$pl/record.txt")
    [ "$pools" = "pools 1 own-loader" ] || break
  done
  if [ "$pools" = "pools 1 own-loader" ]; then
    pass "a run's pool alone alive in its JVM, three runs over, the run's class loader its threads' context loader"
  else
    fail "the pools left alive: $pools // $out"
  fi
  pool_export 1
  out=$(pt pool.Outlives)
  code=$?
  first=$(grep '^found ' "$pl/record.txt")
  again=$(pt pool.Outlives)
  code2=$?
  second=$(grep '^found ' "$pl/record.txt")
  if [ $code = 0 ] && [ $code2 = 0 ] && [[ "$first" == "found true uses 1 pid "* ]] && [[ "$second" == "found true uses 1 pid "* ]] && [ "$first" != "$second" ]; then
    pass "the test verb twice: the second run inherits no library state of the first, its JVM another"
  else
    fail "the second run ($code, $code2): $first // $second // $again"
  fi
  pool_export absent -XX:ActiveProcessorCount=3
  out=$(pt 'pool.Trio*')
  code=$?
  if [ $code = 0 ] && [[ "$out" == *"pool: 6 suites, 6 passed, 0 failed"* ]] && [ "$(grep '^done ' "$pl/record.txt" | tr '\n' ',')" = "done 3 3,done 0 0," ]; then
    pass "no parallelism in the lock: the processors the runner's JVM counts, 3"
  else
    fail "the absent field: $out // $(cat "$pl/record.txt")"
  fi
  pool_export 0
  line=$(grep -n '^ *parallelism: 0$' "$pl/target/teq/teq.lock" | cut -d: -f1)
  out=$(pt 'pool.Pair*')
  code=$?
  if [ $code = 2 ] && [[ "$out" == *"line $line: projects.pool.configurations.test.parallelism is auto or a number of threads from 1 to 2147483647, not 0"* ]]; then
    pass "a parallelism of 0 refused on its line"
  else
    fail "the refused parallelism ($code, line $line): $out"
  fi
  # The review's counter-probe: a spent runner whose JVM a shutdown hook holds for a minute as it quits, and `stop` at
  # once; the daemon waits for it within its stop bound and kills it, so that it does not outlive the daemon.
  pool_export 1
  pt pool.Hook > /dev/null
  hooked=$(sed -n 's/^hook pid //p' "$pl/record.txt")
  daemon=$(sed -nE 's/^daemon ([0-9]+) .*/\1/p' "$pl/target/teq/task.log" | tail -1)
  (cd "$pl" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
  for _ in $(seq 300); do alive "$daemon" || break; sleep 0.1; done
  if [ -n "$hooked" ] && [ -n "$daemon" ] && ! alive "$daemon" && ! alive "$hooked"; then
    pass "stop waits for a spent runner still quitting, a shutdown hook holding it, and kills it within the bound"
  else
    fail "the spent runner at stop: the daemon $daemon, the runner $hooked: $(ps -o pid,ppid,etime,args -p "$hooked" 2> /dev/null | tail -1)"
  fi
fi

# The run's class loader through teq (docs/TOOLING.md, "Tests."), over an export of its own: a project `ld` whose
# suites are the probe framework's, the runner's JVM holding its own classes and test-interface alone, every entry of
# the test class path in one class loader made once the build is done, as sbt 2's worker in its virtual layout. Its
# scenarios: fifteen suites sharing a top-level object, made once, through one class loader, on one thread and on
# fifteen, and fifteen suites each making a member object of their own through that same loader (as scalac's products
# give under sbt's worker: a count of objects is no count of loaders); slf4j-api's provider registered in the
# configuration's resources found by slf4j through its own loader; an assembly jar holding test-interface beside
# slf4j-api, of which the runner's class path takes the interface's two packages alone, the provider found still; the
# framework in a directory of the class path, loaded through the run's loader; a framework whose fingerprints cannot be
# had, or whose constructor throws, ending the run as the worker's run error; a runner spent by a selection of nothing
# as by a run; a class path without test-interface refused; and the groups, phases of one run (each case says what it
# holds).
ld=$work/ld
if [ -f "$pl/lib/probe.jar" ] && [ -f "$probe/simple-unregistered.jar" ] && [ -f "${slf4j:-}" ]; then
  mkdir -p "$ld/ld/src/ld" "$ld/ld/test/ld" "$ld/project" "$ld/target/teq" "$ld/lib" "$ld/ld/test-resources/META-INF/services"
  cp "$pl/lib/probe.jar" "$probe/simple-unregistered.jar" "$ld/lib/"
  cp -r "$probe/classes" "$ld/lib/probe-classes"
  # The assembly: test-interface's classes and slf4j-api's in one jar.
  python3 - "$interface" "$slf4j" "$ld/lib/assembly.jar" <<'PY'
import sys, zipfile
*sources, out = sys.argv[1:]
seen = set()
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
    for source in sources:
        with zipfile.ZipFile(source) as src:
            for entry in src.infolist():
                if entry.filename.endswith(".class") and entry.filename not in seen:
                    seen.add(entry.filename)
                    dst.writestr(entry.filename, src.read(entry.filename))
PY
  echo org.slf4j.simple.SimpleServiceProvider > "$ld/ld/test-resources/META-INF/services/org.slf4j.spi.SLF4JServiceProvider"
  printf 'package ld\n\nobject Ld:\n  val n: Int = 1\n' > "$ld/ld/src/ld/Ld.scala"
  {
    cat <<'SCALA'
package ld

import probe.{Context, Suite}

/** Made once by each class loader that defines it, its count the JVM's (a system property). */
object Shared:
  val id: Int =
    val n = Option(System.getProperty("ld.shared")).fold(0)(_.toInt) + 1
    System.setProperty("ld.shared", n.toString)
    n

abstract class Sharing extends Suite:
  def run(c: Context): Unit =
    c.record(s"shared ${Shared.id} ${System.identityHashCode(Shared.getClass.getClassLoader)}")
    c.pass("shared")

abstract class Holding extends Suite:
  object Member:
    val id: Int =
      val n = Option(System.getProperty("ld.member")).fold(0)(_.toInt) + 1
      System.setProperty("ld.member", n.toString)
      n
  def run(c: Context): Unit =
    c.record(s"member ${Member.id} ${System.identityHashCode(Member.getClass.getClassLoader)}")
    c.pass("member")

class Provider extends Suite:
  def run(c: Context): Unit =
    c.record("provider " + org.slf4j.LoggerFactory.getILoggerFactory.getClass.getName)
    c.pass("provider")

/** A suite of a first group, which returns a task of LaterNamed, a suite a later group's patterns name. */
class GroupOne extends Suite:
  def run(c: Context): Unit =
    c.record(s"one ${Shared.id}")
    c.nest("ld.LaterNamed")
    c.pass("one")

class LaterNamed extends Suite:
  def run(c: Context): Unit =
    c.record(s"later ${Shared.id}")
    c.pass("later")

class GroupTwo extends Suite:
  def run(c: Context): Unit =
    c.record(s"two ${Shared.id}")
    c.pass("two")

class Fails extends Suite:
  def run(c: Context): Unit =
    c.record("fails")
    c.fail("fails", new AssertionError("expected"))

class Boom extends Suite:
  def run(c: Context): Unit =
    c.record("boom")
    throw new RuntimeException("boom")

class Explicit extends Suite:
  def run(c: Context): Unit =
    c.record(s"explicit ${c.explicit()}")
    c.pass("explicit")

/** An event of no status, then a success. */
class NullStatus extends Suite:
  def run(c: Context): Unit =
    c.event("none", null, null)
    c.pass("case")

class Exits extends Suite:
  def run(c: Context): Unit =
    c.record("exits")
    System.exit(7)

class FailingOne extends probe.FailingSuite
class IdleOne extends probe.IdleSuite
class BrokenOne extends probe.BrokenSuite
class CountedOne extends probe.CountedSuite
class CountedTwo extends probe.CountedSuite
SCALA
    for i in $(seq -w 1 15); do printf 'class Shared%s extends Sharing\nclass Member%s extends Holding\n' "$i" "$i"; done
  } > "$ld/ld/test/ld/Suites.scala"
  # A configuration of one suite, for the frameworks LD_FRAMEWORKS names alone.
  mkdir -p "$ld/ld/one/ld"
  printf 'package ld\n\nimport probe.{Context, Suite}\n\nclass One extends Suite:\n  def run(c: Context): Unit = c.pass("one")\n' > "$ld/ld/one/ld/One.scala"
  echo 'lazy val ld = project' > "$ld/build.sbt"
  echo 'sbt.version=2.0.8' > "$ld/project/build.properties"
  # ld_export <parallelism>; LD_ASSEMBLY puts test-interface and slf4j-api in lib/assembly.jar, LD_DIR the probe
  # framework in the directory lib/probe-classes, LD_UNPRINTED lists probe.Unprinted first, LD_UNMADE probe.Unmade,
  # whose constructor throws, LD_UNSHOWN probe.Unshown, whose fingerprint cannot be shown, LD_NO_INTERFACE leaves
  # test-interface out, LD_FAILING lists probe.Failing first with its argument, LD_IDLE probe.Idle, LD_BROKEN
  # probe.BrokenTasks, LD_BROKENREPORT probe.BrokenReport, LD_COUNTED probe.Counted and probe.CountedTwin, LD_FRAMEWORKS
  # names the frameworks instead (separated by spaces), LD_SOURCES the test sources' root instead of ld/test, LD_GROUPS gives
  # the test configuration its groups (a JSON list); LD_MILL writes the lock as Mill's export (its inputs a build.mill
  # at the root, which the caller writes).
  ld_export() {
    python3 - "$ld" "$lib" "$lib3" "$interface" "$slf4j" "$1" <<'PY'
import hashlib, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
import json
root, lib, lib3, interface, slf4j, parallelism = sys.argv[1:]
m2 = lib[: lib.index("/maven2/") + len("/maven2/")]
def artifact(path):
    data = open(path, "rb").read()
    parts = path[len(m2):].split("/")
    return ":".join([".".join(parts[:-3]), parts[-3], parts[-2]]), f"maven-central {hashlib.sha1(data).hexdigest()} {len(data)}"
assembly = bool(os.environ.get("LD_ASSEMBLY"))
libraries = [lib3, lib] + ([] if assembly or os.environ.get("LD_NO_INTERFACE") else [interface]) + ([] if assembly else [slf4j])
table = dict(artifact(p) for p in libraries)
files = (["lib/assembly.jar"] if assembly else []) + ["lib/probe-classes" if os.environ.get("LD_DIR") else "lib/probe.jar", "lib/simple-unregistered.jar"]
flags = {"ignoredScalacOptions": [], "kindProjector": False, "strictEquality": False, "werror": False}
test = {"classpath": [{"configuration": "compile", "project": "ld"}] + list(table) + [{"file": f} for f in files], "flags": flags, "resources": ["ld/test-resources"], "sources": [os.environ.get("LD_SOURCES", "ld/test")],
        "baseDirectory": ".", "envVars": {}, "exclude": [], "fork": True, "javaOptions": [], "parallelism": int(parallelism),
        "frameworks": [{"arguments": [], "class": c} for c in os.environ["LD_FRAMEWORKS"].split()] if os.environ.get("LD_FRAMEWORKS") else
                      ([{"arguments": [], "class": "probe.Unprinted"}] if os.environ.get("LD_UNPRINTED") else [])
                      + ([{"arguments": [], "class": "probe.Unshown"}] if os.environ.get("LD_UNSHOWN") else [])
                      + ([{"arguments": [], "class": "probe.Unmade"}] if os.environ.get("LD_UNMADE") else [])
                      + ([{"arguments": [os.environ["LD_FAILING"]], "class": "probe.Failing"}] if os.environ.get("LD_FAILING") else [])
                      + ([{"arguments": [], "class": "probe.Idle"}] if os.environ.get("LD_IDLE") else [])
                      + ([{"arguments": [], "class": "probe.BrokenTasks"}] if os.environ.get("LD_BROKEN") else [])
                      + ([{"arguments": [], "class": "probe.BrokenReport"}] if os.environ.get("LD_BROKENREPORT") else [])
                      + ([{"arguments": [], "class": "probe.Counted"}, {"arguments": [], "class": "probe.CountedTwin"}] if os.environ.get("LD_COUNTED") else [])
                      + [{"arguments": ["record.txt"], "class": "probe.Framework"}],
        **({"groups": json.loads(os.environ["LD_GROUPS"])} if os.environ.get("LD_GROUPS") else {})}
compile_table = {k: v for k, v in table.items() if "test-interface" not in k and "slf4j" not in k}
project = {"base": "ld", "platform": "jvm", "scalaVersion": "3.8.4", "configurations": {
    "compile": {"classpath": list(compile_table), "flags": flags, "generators": [], "mainClasses": [], "resources": [], "sources": ["ld/src"]}, "test": test}}
inputs = {f: hashlib.sha256(open(os.path.join(root, f), "rb").read()).hexdigest() for f in (["build.mill"] if os.environ.get("LD_MILL") else ["build.sbt", "project/build.properties"])}
digest = hashlib.sha256("".join(f"{f}\0{d}\n" for f, d in sorted(inputs.items())).encode()).hexdigest()
export = {"teq": "0.1.7-check.1", "format": 1, "binaries": {}, "inputs": {"files": inputs, "sha256": digest}, "java": {"outputVersion": 17},
          "repositories": [{"id": "maven-central", "url": "https://repo1.maven.org/maven2/"}], "jars": table, "projects": {"ld": project},
          **({"exporter": "mill"} if os.environ.get("LD_MILL") else {})}
open(os.path.join(root, "target/teq/teq.lock"), "w", encoding="utf-8").write(lock.canonical(export))
PY
  }
  lt() { : > "$ld/record.txt"; (cd "$ld" && timeout 150 "$TEQ" test ld "$@" 2>&1); }
  ld_runner() { pgrep -f "$ld/target/teq/ld/test/runner.args" | head -1; }
  # The runner's JVM class path but its own classes: the interface's directory, whose packages are listed.
  ld_interface() { sed -n 2p "$ld/target/teq/ld/test/runner.args" | tr -d '"' | cut -d: -f2-; }
  ld_export 1
  out=$(lt 'ld.Shared*' 'ld.Member*' ld.Provider)
  code=$?
  shared=$(grep '^shared ' "$ld/record.txt" | sort -u)
  members=$(grep -c '^member ' "$ld/record.txt")
  member_loaders=$(grep '^member ' "$ld/record.txt" | cut -d' ' -f3 | sort -u)
  member_ids=$(grep '^member ' "$ld/record.txt" | cut -d' ' -f2 | sort -n | tr '\n' ' ')
  packages=$(cd "$(ld_interface)" 2> /dev/null && find . -name '*.class' | sed 's|/[^/]*$||' | sort -u | tr '\n' ' ')
  if [ $code = 0 ] && [[ "$out" == *"ld: 31 suites, 31 passed, 0 failed"* ]] && [ "$(grep -c '^shared ' "$ld/record.txt")" = 15 ] && [ "$(printf '%s\n' "$shared" | wc -l | tr -d ' ')" = 1 ] \
    && [[ "$shared" == "shared 1 "* ]] && [ "$members" = 15 ] && [ "$member_loaders" = "${shared#shared 1 }" ] && [ "$member_ids" = "$(seq 1 15 | tr '\n' ' ')" ] \
    && grep -qx 'provider org.slf4j.simple.SimpleLoggerFactory' "$ld/record.txt" && [ "$packages" = "./org/scalatools/testing ./sbt/testing " ]; then
    pass "one class loader for a run's suites: a top-level object made once for fifteen suites, fifteen member objects through that loader, slf4j's provider in the resources found, test-interface alone above"
  else
    fail "the run's class loader ($code; $members members $member_ids; loaders $member_loaders; $packages): $shared // $(cat "$ld/record.txt") // $out"
  fi
  ld_export 15
  out=$(lt 'ld.Shared*')
  code=$?
  if [ $code = 0 ] && [ "$(grep -c '^shared 1 ' "$ld/record.txt")" = 15 ] && [ "$(grep '^shared ' "$ld/record.txt" | sort -u | wc -l | tr -d ' ')" = 1 ]; then
    pass "fifteen suites at once on fifteen threads: the top-level object made once, through one class loader"
  else
    fail "the shared object on fifteen threads ($code): $(cat "$ld/record.txt") // $out"
  fi
  LD_ASSEMBLY=1 ld_export 1
  out=$(lt ld.Provider)
  code=$?
  packages=$(cd "$(ld_interface)" 2> /dev/null && find . -name '*.class' | sed 's|/[^/]*$||' | sort -u | tr '\n' ' ')
  if [ $code = 0 ] && grep -qx 'provider org.slf4j.simple.SimpleLoggerFactory' "$ld/record.txt" && [ "$packages" = "./org/scalatools/testing ./sbt/testing " ]; then
    pass "an assembly holding test-interface and slf4j-api: the runner's class path takes the interface alone, slf4j's provider in the resources found"
  else
    fail "the assembly ($code; $packages): $(cat "$ld/record.txt") // $out"
  fi
  LD_DIR=1 ld_export 1
  out=$(lt ld.Shared01)
  code=$?
  if [ $code = 0 ] && [[ "$out" == *"ld: 1 suite, 1 passed, 0 failed"* ]]; then
    pass "a framework in a directory of the test class path loaded through the run's class loader"
  else
    fail "the framework in a directory ($code): $out"
  fi
  LD_UNPRINTED=1 ld_export 1
  out=$(lt ld.Shared01)
  code=$?
  if [ $code = 1 ] && [[ "$out" == *"ld: the run failed: java.lang.reflect.InvocationTargetException"* ]] \
    && [[ "$out" != *"Uncaught exception"* ]] && [ ! -s "$ld/record.txt" ]; then
    pass "a framework whose fingerprints cannot be had fails the run as sbt's host's discovery fails, asking them reflectively, no worker's line, no suite run"
  else
    fail "the framework without fingerprints ($code): $out"
  fi
  ld_export 1
  lt ld.Explicit > /dev/null
  whole=$(grep '^explicit ' "$ld/record.txt")
  lt 'ld.Explici*' > /dev/null
  pattern=$(grep '^explicit ' "$ld/record.txt")
  if [ "$whole" = "explicit true" ] && [ "$pattern" = "explicit false" ]; then
    pass "a suite named whole is explicitly specified, one a pattern selects not, as testOnly marks them"
  else
    fail "explicitly specified: named whole $whole, by a pattern $pattern"
  fi
  LD_UNSHOWN=1 ld_export 1
  out=$(lt ld.Shared01)
  code=$?
  if [ $code = 1 ] && [[ "$out" == *"ld: the run failed: java.lang.IllegalStateException: shown-error"* ]] && [ ! -s "$ld/record.txt" ]; then
    pass "a framework whose fingerprint cannot be shown fails discovery, which shows it in a debug line, no suite run"
  else
    fail "the fingerprint that cannot be shown ($code): $out"
  fi
  LD_UNMADE=1 ld_export 1
  out=$(lt ld.Shared01)
  code=$?
  if [ $code = 1 ] && [[ "$out" != *"Uncaught exception"* ]] \
    && [[ "$out" == *"ld: the run failed: java.lang.reflect.InvocationTargetException"* ]] && [ ! -s "$ld/record.txt" ]; then
    pass "a framework whose constructor throws fails the run as sbt's host fails making it, no worker's line, no suite run"
  else
    fail "the framework that cannot be made ($code): $out"
  fi
  ld_export 1
  lt ld.Shared01 > /dev/null
  for _ in $(seq 100); do [ "$(pgrep -f "$ld/target/teq/ld/test/runner.args" | wc -l | tr -d ' ')" = 1 ] && break; sleep 0.1; done
  warm=$(ld_runner)
  out=$(lt 'ld.NoSuch*')
  code=$?
  for _ in $(seq 50); do alive "$warm" || break; sleep 0.1; done
  for _ in $(seq 100); do [ "$(pgrep -f "$ld/target/teq/ld/test/runner.args" | wc -l | tr -d ' ')" = 1 ] && break; sleep 0.1; done
  next=$(ld_runner)
  if [ $code = 0 ] && [[ "$out" == *"ld: no suite to run"* ]] && [ -n "$warm" ] && [ -n "$next" ] && [ "$warm" != "$next" ] && ! alive "$warm"; then
    pass "a selection of nothing, after the frameworks were loaded, spends the runner as a run does"
  else
    fail "the runner after a selection of nothing ($code; $warm, then $next): $out"
  fi
  LD_NO_INTERFACE=1 ld_export 1
  out=$(lt ld.Shared01)
  code=$?
  if [ $code = 2 ] && [[ "$out" == *"teq: ld: no entry of the test class path holds sbt's test interface (sbt/testing/Framework.class), which the test runner runs on"* ]]; then
    pass "a test class path without test-interface refused, naming it"
  else
    fail "the class path without test-interface ($code): $out"
  fi
  # The groups: phases of one run (docs/TOOLING.md, "Tests."). lg <arguments>: the run's stdout in out.txt, its
  # stderr's lines of ld/test in groups.txt (each group's header and summary, the total, the failure), times dropped.
  lg() {
    : > "$ld/record.txt"
    (cd "$ld" && timeout 150 "$TEQ" test ld "$@" > "$ld/out.txt" 2> "$ld/err.txt")
    local code=$?
    grep -E '^(teq: )?ld( \[| \(ungrouped\)|: )' "$ld/err.txt" | sed -E 's/ in ([0-9]+ ms|[0-9]+\.[0-9] s)( \(built in ([0-9]+ ms|[0-9]+\.[0-9] s)\))?$//; s/ \(built in ([0-9]+ ms|[0-9]+\.[0-9] s)\)$//' > "$ld/groups.txt"
    return $code
  }
  # The records of the suites lg ran, their order kept: the start and end lines of each task left out.
  ld_records() { grep -vE '^(start|end) ' "$ld/record.txt"; }
  LD_GROUPS='[{"name": "first", "patterns": ["ld.GroupOne"]}, {"name": "none", "patterns": ["ld.Nothing*"]}, {"name": "second", "patterns": ["ld.GroupTwo", "ld.LaterNamed"]}]' ld_export 1
  out=$(lt --list ld.GroupOne ld.GroupTwo ld.Shared01)
  listed='Group first
Test ld.GroupOne : subclass(false, probe.Suite)
Group none
Group second
Test ld.GroupTwo : subclass(false, probe.Suite)
Ungrouped
Test ld.Shared01 : subclass(false, probe.Suite)'
  : > "$ld/groups.events"
  : > "$ld/groups.diag"
  lg ld.GroupOne ld.GroupTwo ld.Shared01 --events "$ld/groups.events" --diagnostics "$ld/groups.diag"
  code=$?
  expected='ld [first]: 1 suite
ld [first]: 1 suite, 2 passed, 0 failed
ld [none]: no suite to run
ld [second]: 1 suite
ld [second]: 1 suite, 1 passed, 0 failed
ld (ungrouped): 1 suite
ld (ungrouped): 1 suite, 1 passed, 0 failed
ld: 3 suites, 4 passed, 0 failed'
  shared=$(grep '^shared ' "$ld/record.txt")
  records="$(ld_records | sed 's/^shared 1 .*/shared 1/' | tr '\n' ',')"
  later=$(awk -F'\t' '$2 == "ld.LaterNamed" {print NF " " $NF}' "$ld/groups.events" | sort -u | tr '\n' ',')
  if [ $code = 0 ] && [ "$(untold <<< "$out")" = "$listed" ] && [ "$(cat "$ld/groups.txt")" = "$expected" ] && [ "$records" = "one 1,later 1,two 1,shared 1,done 1 1,done 0 0," ] \
    && [ "$later" = "4 first,6 first," ] && grep -q '^ld	ld.Shared01	ran	$' "$ld/groups.events" && grep -q '^ld	ld.GroupTwo	ran	second$' "$ld/groups.events" \
    && grep -q '"group":"first"' "$ld/groups.diag" && grep -q '"group":null' "$ld/groups.diag" && ! grep -q '^ld \[' "$ld/out.txt"; then
    pass "groups: the listing's sections, then the groups run in their order in one run, one object across them, a descendant in its originator's group though a later group names it, the headers, summaries and total on stderr, each event's group, done() once"
  else
    fail "the groups ($code; records $records; LaterNamed $later): $out // $(cat "$ld/groups.txt") // $(cat "$ld/groups.events")"
  fi
  lg ld.GroupOne ld.GroupTwo ld.Shared01
  if [ $? = 0 ] && [ "$(cat "$ld/groups.txt")" = "$expected" ] && [ "$(ld_records | sed 's/^shared 1 .*/shared 1/' | tr '\n' ',')" = "one 1,later 1,two 1,shared 1,done 1 1,done 0 0," ]; then
    pass "groups: the same invocation again, in a JVM of its own, the same run"
  else
    fail "the groups again: $(cat "$ld/groups.txt") // $(ld_records)"
  fi
  LD_GROUPS='[{"name": "first", "patterns": ["ld.Fails"]}, {"name": "second", "patterns": ["ld.GroupTwo"]}]' ld_export 1
  lg ld.Fails ld.GroupTwo
  code=$?
  expected='ld [first]: 1 suite
ld [first]: 1 suite, 0 passed, 1 failed
ld [second]: 1 suite
ld [second]: 1 suite, 1 passed, 0 failed
ld: 2 suites, 1 passed, 1 failed'
  if [ $code = 1 ] && [ "$(cat "$ld/groups.txt")" = "$expected" ] && [ "$(ld_records | tr '\n' ',')" = "fails,two 1,done 1 1,done 0 0," ]; then
    pass "groups: a first group that fails, the second run after it, the exit the whole run's"
  else
    fail "the failed first group ($code): $(cat "$ld/groups.txt") // $(ld_records)"
  fi
  LD_GROUPS='[{"name": "first", "patterns": ["ld.Boom"]}, {"name": "second", "patterns": ["ld.GroupTwo"]}]' ld_export 1
  lg ld.Boom ld.GroupTwo
  code=$?
  # The spent runner finishes its phase and its frameworks' done() out of the client's sight: its end waited for.
  for _ in $(seq 100); do [ "$(pgrep -f "$ld/target/teq/ld/test/runner.args" | wc -l | tr -d ' ')" = 1 ] && break; sleep 0.1; done
  expected='ld [first]: 1 suite
ld: the run failed: java.lang.RuntimeException: boom
ld: not completed: [first], [second]'
  if [ $code = 1 ] && [ "$(cat "$ld/groups.txt")" = "$expected" ] && [ "$(ld_records | tr '\n' ',')" = "boom,done 1 1," ]; then
    pass "groups: a task that throws ends the run in its group, the later group never started, the unfinished groups named, no total"
  else
    fail "the fatal first group ($code): $(cat "$ld/groups.txt") // $(ld_records)"
  fi
  LD_FAILING=done LD_GROUPS='[{"name": "first", "patterns": ["ld.GroupOne"]}, {"name": "second", "patterns": ["ld.GroupTwo", "ld.FailingOne"]}]' ld_export 1
  : > "$ld/done.diag"
  lg ld.GroupOne ld.GroupTwo ld.FailingOne --diagnostics "$ld/done.diag"
  code=$?
  expected='ld [first]: 1 suite
ld [first]: 1 suite, 2 passed, 0 failed
ld [second]: 2 suites
ld [second]: 2 suites, 2 passed, 0 failed
ld: the run failed: java.lang.IllegalStateException: done-error'
  if [ $code = 1 ] && [ "$(cat "$ld/groups.txt")" = "$expected" ] \
    && grep '"severity":"failure"' "$ld/done.diag" | grep '"group":null' | grep -q 'the run failed: java.lang.IllegalStateException: done-error'; then
    pass "groups: a framework's done() that throws once every group has passed fails the invocation after the groups' summaries, recorded as no group's failure"
  else
    fail "the failing done() ($code): $(cat "$ld/groups.txt") // $(cat "$ld/done.diag")"
  fi
  # Frameworks that fail to load, before any suite is discovered: every group and the ungrouped suites not completed,
  # the run's failure recorded as no group's.
  for broken in LD_UNMADE LD_UNPRINTED; do
    : > "$ld/load.diag"
    export "$broken=1"
    LD_GROUPS='[{"name": "first", "patterns": ["ld.GroupOne"]}, {"name": "later", "patterns": ["ld.GroupTwo"]}]' ld_export 1
    unset "$broken"
    lg ld.GroupOne ld.GroupTwo --diagnostics "$ld/load.diag"
    code=$?
    [ $code = 1 ] && grep -q '^ld: the run failed: java.lang.' "$ld/groups.txt" && grep -qx 'ld: not completed: \[first\], \[later\], (ungrouped), no suite discovered' "$ld/groups.txt" \
      && grep '"severity":"failure"' "$ld/load.diag" | grep -q '"group":null' && grep '"severity":"failure"' "$ld/load.diag" | grep -q '"group":"first"' && [ ! -s "$ld/record.txt" ] || break
    broken=
  done
  if [ -z "$broken" ]; then
    pass "groups: a framework that cannot be made, or whose fingerprints cannot be had, leaves every group not completed, named, the failure recorded"
  else
    fail "the frameworks failing to load with groups ($broken, $code): $(cat "$ld/groups.txt") // $(cat "$ld/load.diag")"
  fi
  # sbt's host makes a runner of a framework, and gives it to its worker, only where a suite one of its fingerprints
  # matches is selected, in any group of the invocation (Defaults.allTestGroupsTask's filteredFrameworks): probe.Idle
  # says when its runner is made and when it is done, its host's and its worker's.
  LD_IDLE=1 ld_export 1
  out=$(lt ld.Shared01)
  code=$?
  idle=$(lt ld.Shared01 ld.IdleOne | grep '^idle: ' | tr '\n' ',')
  LD_IDLE=1 LD_GROUPS='[{"name": "first", "patterns": ["ld.Shared01"]}, {"name": "second", "patterns": ["ld.IdleOne"]}]' ld_export 1
  lg ld.Shared01 ld.IdleOne
  grouped=$(grep -E '^(idle: |probe: done)' "$ld/out.txt" | tr '\n' ',')
  if [ $code = 0 ] && [[ "$out" == *"ld: 1 suite, 1 passed, 0 failed"* ]] && [[ "$out" != *"idle: "* ]] && [ "$idle" = "idle: runner,idle: runner,idle: ran ld.IdleOne,idle: done,idle: done," ] \
    && [ "$grouped" = "idle: runner,idle: runner,idle: ran ld.IdleOne,idle: done,probe: done,idle: done,probe: done," ]; then
    pass "a framework no selected suite is of makes no runner, is asked no tasks and no done(), as sbt's host leaves it out; one of a suite of a later group is the run's from its start, its host's runner and its worker's"
  else
    fail "the framework of no selected suite ($code): $idle // $grouped // $out"
  fi
  # The worker's internal error ends the run's phases, and the worker answers as at its end: sbt's host's outcome is
  # that of the suites reported, its exit too, its runners' summaries shown; the groups not run named.
  LD_BROKEN=1 LD_GROUPS='[{"name": "first", "patterns": ["ld.GroupOne"]}, {"name": "second", "patterns": ["ld.BrokenOne"]}, {"name": "third", "patterns": ["ld.GroupTwo"]}]' ld_export 1
  lg ld.GroupOne ld.BrokenOne ld.GroupTwo
  code=$?
  expected='ld [first]: 1 suite
ld [first]: 1 suite, 2 passed, 0 failed
ld [second]: 1 suite
ld: not completed: [second], [third]
ld: 3 suites, 2 passed, 0 failed'
  if [ $code = 0 ] && [ "$(cat "$ld/groups.txt")" = "$expected" ] && grep -qx 'Internal error when running tests: java.lang.IllegalArgumentException: report-error' "$ld/out.txt" \
    && grep -qx 'probe: the summary done() returns' "$ld/out.txt" && grep -q '^one 1' "$ld/record.txt" && ! grep -q '^two ' "$ld/record.txt"; then
    pass "groups: the worker's internal error ends the run's phases, no later group run, the outcome and exit the suites reported, sbt's host's summaries shown"
  else
    fail "the internal error ($code): $(cat "$ld/groups.txt") // $(cat "$ld/out.txt")"
  fi
  # An event of no status, counted as none (the worker's ForkEvent, sbt's host's SuiteResult.apply).
  ld_export 1
  : > "$ld/null.events"
  out=$(lt ld.NullStatus --events "$ld/null.events")
  code=$?
  if [ $code = 0 ] && [[ "$out" == *"ld: 1 suite, 1 passed, 0 failed"* ]] && grep -q '^ld	ld.NullStatus	test none	null	$' "$ld/null.events"; then
    pass "an event of no status is counted as none, as sbt's host counts it"
  else
    fail "the event of no status ($code): $(cat "$ld/null.events") // $out"
  fi
  # The suites in testOnly's order (Tests.processOptions' ordered filters): each pattern's, in the patterns' order, a
  # suite once, at its first; listed and run so.
  listed=$(lt --list ld.GroupTwo 'ld.Group*' ld.Explicit)
  expanded=$(lt --list 'ld.Gr...Two' '-ld...One')
  lt ld.GroupTwo 'ld.Group*' ld.Explicit > /dev/null
  order=$(ld_records | sed 's/ .*//' | tr '\n' ',')
  if [ "$(untold <<< "$listed")" = "Test ld.GroupTwo : subclass(false, probe.Suite)
Test ld.GroupOne : subclass(false, probe.Suite)
Test ld.Explicit : subclass(false, probe.Suite)" ] && [ "$order" = "two,one,explicit,later,done,done," ] \
    && [ "$(untold <<< "$expanded")" = "Test ld.GroupTwo : subclass(false, probe.Suite)" ]; then
    pass "the suites listed and run in testOnly's order: the patterns' order, each suite at its first, \`...\` a glob's \`**\`"
  else
    fail "testOnly's order: $listed // $order // $expanded"
  fi
  # sbt's host's and worker's calls of the frameworks' code, in sbt's order (probe.Counted, A, and probe.CountedTwin, B,
  # of equal fingerprints, each call printed): the frameworks made and their fingerprints asked, then discovery's reads
  # and debug text (TestFramework.createFramework, getFingerprints, Tests.discover); Tests.processOptions' first
  # distinct over every definition (a definition's hash reading its fingerprint's module and name, equals only against
  # one of an equal hash: the second framework's definition of a name), its second over one definition, which reads
  # nothing; filteredFrameworks, each framework's fingerprints asked again and matched; createTestRunners; the suite's
  # copy (ForkTests.forkFingerprint); the worker's own instances, fingerprints, matching, runners and tasks; the
  # worker's done(); the host's names and done() (Defaults.allTestGroupsTask). An empty selection makes the host's
  # calls through filteredFrameworks, and no runner.
  LD_COUNTED=1 ld_export 1
  lt ld.CountedOne > "$ld/counted.out"
  code=$?
  calls=$(grep -E '^[AB] ' "$ld/counted.out" | tr '\n' ',')
  lt ld.NoSuchCounted > "$ld/counted-none.out"
  none=$(grep -E '^[AB] ' "$ld/counted-none.out" | tr '\n' ',')
  load='A made,B made,A fingerprints,B fingerprints,A superclassName,A isModule,B superclassName,B isModule,A toString,B toString,'
  distinct='A isModule,A superclassName,B isModule,B superclassName,B isModule,A isModule,B superclassName,A superclassName,'
  host='A fingerprints,A isModule,A isModule,A superclassName,A superclassName,B fingerprints,B isModule,A isModule,B superclassName,A superclassName,A isModule,A superclassName,A runner,B runner,A isModule,A superclassName,A requireNoArgConstructor,'
  worker='A made,A fingerprints,A isModule,A superclassName,A runner,A ran ld.CountedOne,B made,B fingerprints,B isModule,B superclassName,B runner,B ran ld.CountedOne,A done,B done,'
  if [ $code = 0 ] && grep -q 'ld: 1 suite, 2 passed, 0 failed' "$ld/counted.out" && [ "$calls" = "$load$distinct$distinct$host${worker}A name,A done,B name,B done," ] \
    && grep -q 'ld: no suite to run' "$ld/counted-none.out" && [ "$none" = "$load$distinct${distinct}A fingerprints,B fingerprints," ]; then
    pass "sbt's host's and worker's calls of the frameworks' code, in sbt's order, for a selected suite and for a selection of none"
  else
    fail "the host's calls ($code): $calls // $none // $(cat "$ld/counted.out")"
  fi
  # Over the configuration of one suite: a framework that replaces its array's entry when its runner is made keeps the
  # fingerprint discovered (TestFramework.getFingerprints' toList), so its suite runs; a suite named twice has its
  # fingerprint read as sbt's host reads it, processOptions' second distinct finding the repeated definition equal
  # without a read (HashSet.addElem's BoxesRunTime.equals, the same reference), so that a fingerprint throwing on a
  # seventh read lets the run complete, the worker's own instance reading its own once.
  LD_SOURCES=ld/one LD_FRAMEWORKS=probe.Mutating ld_export 1
  mutating=$(lt ld.One)
  mutating_code=$?
  LD_SOURCES=ld/one LD_FRAMEWORKS=probe.Gate ld_export 1
  gate=$(lt ld.One ld.One)
  gate_code=$?
  reads=$(printf '%s\n' "$gate" | sed -n 's/^module read //p' | tr '\n' ',')
  if [ $mutating_code = 0 ] && [[ "$mutating" == *"ld: 1 suite, 1 passed, 0 failed"* ]] && [ $gate_code = 0 ] && [[ "$gate" == *"ld: 1 suite, 1 passed, 0 failed"* ]] \
    && [ "$reads" = "1,2,3,4,5,6,1," ]; then
    pass "a framework replacing its fingerprint array's entry keeps the one discovered; a suite named twice reads its fingerprint as sbt's host does, the repeated definition the same"
  else
    fail "the snapshot and the identity ($mutating_code, $gate_code; reads $reads): $mutating // $gate"
  fi
  # An export of Mill's has no host: the worker's internal error, or one loading the frameworks, fails the run.
  echo '// a Mill build' > "$ld/build.mill"
  LD_MILL=1 LD_BROKEN=1 ld_export 1
  out=$(lt ld.BrokenOne ld.GroupTwo)
  code=$?
  LD_MILL=1 LD_BROKENREPORT=1 ld_export 1
  loaded=$(lt ld.GroupTwo)
  loaded_code=$?
  LD_MILL=1 ld_export 1
  unset_status=$(lt ld.NullStatus)
  unset_code=$?
  rm -f "$ld/build.mill"
  if [ $code = 1 ] && [[ "$out" == *"ld: the run failed: Internal error when running tests: java.lang.IllegalArgumentException: report-error"* ]] && ! grep -q '^two ' "$ld/record.txt" \
    && [ $loaded_code = 1 ] && [[ "$loaded" == *"ld: the run failed: Internal error when running tests: java.lang.IllegalArgumentException: report-error"* ]] \
    && [ $unset_code = 1 ] && [[ "$unset_status" == *"ld: the run failed: java.lang.NullPointerException"* ]]; then
    pass "of Mill's export, the worker's internal error fails the run, as one loading the frameworks does, and an event of no status throws, as before"
  else
    fail "Mill's internal error ($code, $loaded_code, $unset_code): $out // $loaded // $unset_status"
  fi
  # A suite of a later group that ends the JVM: the run ends there, failed, and what ran before keeps its records.
  LD_GROUPS='[{"name": "first", "patterns": ["ld.GroupOne"]}, {"name": "second", "patterns": ["ld.Exits"]}]' ld_export 1
  : > "$ld/exit.events"
  lg ld.GroupOne ld.Exits --events "$ld/exit.events"
  code=$?
  if [ $code = 1 ] && grep -q '^ld	ld.GroupOne	ran	first$' "$ld/exit.events" && grep -q '^ld	ld.GroupOne	test one	Success		first$' "$ld/exit.events" \
    && grep -q '^ld	ld.LaterNamed	ran	first$' "$ld/exit.events" && grep -qx 'ld \[first\]: 1 suite, 2 passed, 0 failed' "$ld/groups.txt" \
    && grep -qx 'ld: not completed: \[second\]' "$ld/groups.txt"; then
    pass "groups: a later group's suite ending the JVM fails the run, the earlier group's events and suites written with their group"
  else
    fail "the JVM ended in a later group ($code): $(cat "$ld/groups.txt") // $(cat "$ld/exit.events")"
  fi
  (cd "$ld" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
else
  fail "the probe framework or the slf4j jars were not prepared: the run's class loader is not checked (incomplete validation)"
fi

# `run`: app's main classes on a JVM of their own, through the daemon's compile.
run_app() { (cd "$b" && timeout 150 "$TEQ" run app "$@" 2> "$work/run.err"); }
out=$(run_app main)
code=$?
first=$(untold < "$work/run.err")
out2=$(run_app main)
if [ $code = 0 ] && [[ "$out" =~ ^[0-9]+$ ]] && { [ -z "$first" ] || [[ "$first" =~ ^app:\ compiled\ main\ and\ test,\ [0-9]+\ class(es)?\ written,\ in\ [0-9.]+\ m?s$ ]]; } && [ "$out2" = "$out" ] && [ -z "$(untold < "$work/run.err")" ]; then
  pass "run: an alias's main class, its output alone on stdout; a build that wrote classes is told on stderr, a run with nothing to compile says nothing there"
else
  fail "run main: $out // $first // $out2 // $(cat "$work/run.err")"
fi
main_out=$out
out=$(run_app exit -- 3)
code=$?
if [ $code = 3 ] && [ "$out" = "opt var app packaged 3" ]; then pass "run: the run block's options, variables and directory, a product's resource on the classpath, the arguments after --, the program's exit code"; else fail "run exit ($code): $out // $(cat "$work/run.err")"; fi
out=$(run_app app.Exit)
if [ $? = 0 ] && [ "$out" = "opt var app packaged " ]; then pass "run: a main class by its name"; else fail "run app.Exit: $out // $(cat "$work/run.err")"; fi
out=$(run_app nope)
code=$?
err=$(cat "$work/run.err")
out2=$(run_app app.Nope)
code2=$?
err2=$(cat "$work/run.err")
if [ $code = 2 ] && [[ "$err" == *"nope is neither an alias of app nor a main class (aliases: exit (app.Exit), main (app.Main), sleep (app.Sleep), stubborn (app.Stubborn); main classes: app.Exit, app.Main, app.Sleep, app.Stubborn); arguments for the program follow --"* ]] && ! grep -q '^app: ' <<< "$err" &&
  [ $code2 = 2 ] && [[ "$err2" == *"app.Nope is no class of app's build"* ]]; then
  pass "run refuses a word that is neither an alias nor a main class, with the -- hint, and a class the build lacks, naming what there is"
else
  fail "run's refusals ($code, $code2): $err // $err2"
fi
# Without a word (or with `--` right after the project) the main class is implied as sbt's `run`
# implies it: the declared one (app's, among its four product mains), else the single one among
# the project's own products (core's CoreMain, inherited through its trait; solo's, through core's
# trait from another module; nest's, an object's `@main` method), else a refusal naming them after
# the build (pair's own `main` and `@main` method) or none (util's).
run_in() { local p=$1; shift; (cd "$b" && timeout 150 "$TEQ" run "$p" "$@" 2> "$work/run.err"); }
out=$(run_app -- 3)
code=$?
out2=$(run_app)
code2=$?
if [ $code = 0 ] && [[ "$out" =~ ^[0-9]+\ 3$ ]] && [ $code2 = 0 ] && [[ "$out2" =~ ^[0-9]+$ ]]; then pass "run: without a word, the declared main class, the arguments after -- reaching it, and without arguments"; else fail "run app -- 3 / run app ($code, $code2): $out / $out2 // $(cat "$work/run.err")"; fi
out=$(run_in core -- 1 2)
if [ $? = 0 ] && [ "$out" = "core 1 2" ]; then pass "run: a project declaring no main class runs the single one among its own products, inherited through its trait"; else fail "run core: $out // $(cat "$work/run.err")"; fi
# What follows -- is the program's: an @ there is no argument file (docs/TARGETS.md, "Argument
# files"), a file of that name existing (labels.txt) or not.
out=$(run_in core -- @absent @labels.txt)
if [ $? = 0 ] && [ "$out" = "core @absent @labels.txt" ]; then pass "run: an @ after -- reaches the program as it is, a file of that name or none"; else fail "run core -- @absent @labels.txt: $out // $(cat "$work/run.err")"; fi
out=$(run_in pkg -- p q)
if [ $? = 0 ] && [ "$out" = "hi p q" ]; then pass "run: a @main method of a package object is the single product main, its block answered under the file"; else fail "run pkg: $out // $(cat "$work/run.err")"; fi
out=$(run_in nest)
if [ $? = 0 ] && [ "$out" = "inner" ]; then pass "run: a @main method of an object is the single product main, its class written as scalac writes it"; else fail "run nest: $out // $(cat "$work/run.err")"; fi
out=$(run_in solo -- x y)
code=$?
out2=$(run_in solo)
code2=$?
if [ $code = 0 ] && [ "$out" = "solo x y" ] && [ $code2 = 0 ] && [ "$out2" = "solo" ] && [ -z "$(untold < "$work/run.err")" ]; then pass "run: the single product main inherited through another module's trait, with and without arguments"; else fail "run solo ($code, $code2): $out / $out2 // $(cat "$work/run.err")"; fi
out=$(run_in pair --)
code=$?
err=$(cat "$work/run.err")
out2=$(run_in util)
code2=$?
err2=$(cat "$work/run.err")
if [ $code = 2 ] && [ -z "$out" ] && [[ "$err" == *"pair declares no main class and its products hold 2, which sbt's run would ask to choose among: pair.A, pair.b; name one"* ]] && [[ "$err" == *"pair: compiled main, "* ]] &&
  [ $code2 = 2 ] && [[ "$err2" == *"no main class in util's products"* ]]; then
  pass "run refuses a project with two main classes among its products and none declared, naming both after the build, and one whose products hold none"
else
  fail "run's implied refusals ($code, $code2): $err // $err2"
fi
# A build that has not answered a second after the command began is told of on stderr (docs/TOOLING.md, "What
# compile and run print"). app's generator is made to sleep two seconds and its input changed before each command,
# so that no row hangs on a machine's speed; the times are taken out of the lines. Off a terminal: one line for the
# build, once; the result line where it was; one build has no total after it.
cp "$b/gen.sh" "$work/gen.sh.kept"
{ echo 'sleep 2'; cat "$work/gen.sh.kept"; } > "$b/gen.sh"
timeless() { sed -E 's/ in [0-9]+ ms/ in <t>/; s/ in [0-9]+\.[0-9] s/ in <t>/'; }
slow() { local words=$1; shift; echo "$words" > "$b/labels.txt"; (cd "$b" && timeout 150 "$TEQ" "$@" 2> "$work/slow.err"); }
out=$(slow 'one two three four five' compile app | timeless)
err=$(timeless < "$work/slow.err")
if [[ "$out" =~ ^app:\ compiled\ main\ and\ test,\ [1-9][0-9]*\ class(es)?\ written,\ in\ \<t\>$ ]] && [ "$err" = "compiling app, core (1 of 1)" ]; then
  pass "compile: a build over a second is named on stderr once by the projects it types, its result line stays on stdout, and one build has no total"
else
  fail "a slow compile: $out // $err"
fi
# Two projects asked for that one build holds: the same header, one line named by both, no total.
out=$(slow 'one two three four five six seven eight' compile app core | timeless)
err=$(timeless < "$work/slow.err")
if [[ "$out" =~ ^app,\ core:\ compiled\ main\ and\ test,\ [1-9][0-9]*\ class(es)?\ written,\ in\ \<t\>$ ]] && [ "$err" = "compiling app, core (1 of 1)" ]; then
  pass "compile: two projects of one build over a second: one header and one line naming both, no total"
else
  fail "a slow compile of two projects: $out // $err"
fi
out=$(slow 'one two three four five six' run app main)
code=$?
err=$(timeless < "$work/slow.err")
if [ $code = 0 ] && [ "$out" = 48 ] && [ "$(sed -E 's/^app: compiled main and test, [1-9][0-9]* class(es)? written/app: compiled main and test, <m> written/' <<< "$err")" = "compiling app, core (1 of 1)
app: compiled main and test, <m> written, in <t>" ]; then
  pass "run: a build over a second is named and its line is on stderr before the program, whose output is alone on stdout"
else
  fail "a slow run ($code): $out // $err"
fi
# The same where the build fails: the diagnostic, then the count of errors under the project's name.
{ echo 'sleep 2'; echo 'mkdir -p "$2/app"'; echo "printf 'package app\\n\\nobject Labels:\\n  val count: Int = \"no\"\\n' > \"\$2/app/Labels.scala\""; } > "$b/gen.sh"
out=$(slow 'one two' compile app)
code=$?
err=$(timeless < "$work/slow.err")
if [ $code = 1 ] && [ "$out" = "app: 1 error" ] && [ "$(head -1 <<< "$err")" = "compiling app, core (1 of 1)" ] && [[ "$err" == *"error: Found:    \"no\""$'\n'"Required: Int"* ]] && [[ "$err" != *"teq compile: "* ]]; then
  pass "compile: a failing build over a second: the diagnostic on stderr, the count on stdout, no total for one build"
else
  fail "a slow failing compile ($code): $out // $err"
fi
out=$(slow 'one two three' run app main)
code=$?
err=$(timeless < "$work/slow.err")
if [ $code = 1 ] && [ -z "$out" ] && [ "$(head -1 <<< "$err")" = "compiling app, core (1 of 1)" ] && [ "$(tail -1 <<< "$err")" = "app: 1 error" ]; then
  pass "run: a failing build over a second: no program, the count of errors last on stderr"
else
  fail "a slow failing run ($code): $out // $err"
fi
# A daemon that this command starts: the same lines, the resident said to be started now.
{ echo 'sleep 2'; cat "$work/gen.sh.kept"; } > "$b/gen.sh"
(cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
out=$(slow 'one two three four' compile app | timeless)
err=$(timeless < "$work/slow.err")
if [[ "$out" =~ ^app:\ compiled\ main\ and\ test,\ ([0-9]+\ class(es)?\ written|no\ class\ changed),\ in\ \<t\>$ ]] && [ "$err" = "compiling app, core (1 of 1), started now" ]; then
  pass "compile: a command that starts the daemon prints the same lines, its resident said to be started now"
else
  fail "a slow compile that starts the daemon: $out // $err"
fi
# On a terminal: the line written over itself from the second on, erased before the result line; no line of the
# resident's stays.
if command -v python3 > /dev/null 2>&1; then
  echo 'one two three four five six seven' > "$b/labels.txt"
  out=$( (cd "$b" && TERM=xterm timeout 150 python3 "$OLDPWD/tests/support/pty_run.py" --columns 80 "$TEQ" compile app) | tr -d '\r' | timeless)
  if [[ "$out" =~ $'\x1b'\[Kcompiling\ app\ \(2\ projects\),\ [0-9]+\ s ]] && [[ "$out" != *"compiling app, core (1 of 1)"* ]] && [[ "$out" == *$'\x1b[Kapp: compiled main and test, '*' written, in <t>'* ]] && [[ "$out" != *"teq compile: "[0-9]* ]]; then
    pass "compile on a terminal: a status written over itself from the second on, the result line stays, no total for one build"
  else
    fail "a slow compile on a terminal: $(sed 's/\x1b/\\e/g' <<< "$out")"
  fi
  # While the daemon before is finishing a build and the next one, started by this command, waits for it, no plan
  # has come: the status says what is waited for; the result line, or a refusal's, ends the command.
  starting() {
    echo "$1" > "$b/labels.txt"
    (cd "$b" && timeout 150 "$TEQ" compile app > /dev/null 2>&1) &
    sleep 0.4
    (cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
    shift
    (cd "$b" && TERM=xterm timeout 150 python3 "$OLDPWD/tests/support/pty_run.py" --columns 80 "$TEQ" "$@") | tr -d '\r' | timeless
    wait
  }
  out=$(starting 'one two three four five six seven eight nine' compile app)
  if [[ "$out" =~ $'\x1b'\[Kteq\ compile:\ waiting\ for\ the\ previous\ teq\ daemon\ to\ stop,\ [0-9]+\ s ]] && [[ "$out" == *$'\x1b[Kapp: '* ]] && [[ "$out" != *"teq compile: "[0-9]* ]]; then
    pass "compile on a terminal while the daemon before ends: the status says that it waits for the previous daemon, and the result line ends the command"
  else
    fail "a compile on a terminal while the daemon before ends: $(sed 's/\x1b/\\e/g' <<< "$out")"
  fi
  out=$(starting 'one two three four five six seven eight nine ten' compile nosuch)
  if [[ "$out" =~ $'\x1b'\[Kteq\ compile:\ waiting\ for\ the\ previous\ teq\ daemon\ to\ stop,\ [0-9]+\ s ]] && [[ "$out" == *$'\x1b[Kteq: no project nosuch in '* ]] && [[ "$out" != *"teq compile: "[0-9]* ]]; then
    pass "compile on a terminal while the daemon before ends: a refused command ends with its refusal, the status erased before it"
  else
    fail "a refused compile on a terminal while the daemon before ends: $(sed 's/\x1b/\\e/g' <<< "$out")"
  fi
  # However a command ends after its status, the status is erased and its own line ends it: the daemon's start is held past the second
  # (the start's lock taken for 2.5 s, no process suspended) and the command run on a terminal, or with `pipe`
  # off one, where nothing is shown of a daemon that starts and the bytes are those of a command within the second;
  # with `pty-broken` the export is made unreadable while the start is held, so that the daemon ends before it listens.
  held() {
    local how=$1
    shift
    (cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
    (cd "$b" && TERM=xterm timeout 150 python3 - "$how" "$OLDPWD/tests/support/pty_run.py" "$TEQ" "$@" <<'PY'
import fcntl, os, subprocess, sys, time
how, runner, command = sys.argv[1], sys.argv[2], sys.argv[3:]
os.makedirs("target/teq", exist_ok=True)
with open("target/teq/task.start.lock", "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    child = subprocess.Popen([sys.executable, runner] + (["--pipe"] if how == "pipe" else ["--columns", "80"]) + command)
    time.sleep(2.2)
    if how == "pty-broken":
        open("teq.lock", "w").write("not an export\n")
    time.sleep(0.3)
    fcntl.flock(lock, fcntl.LOCK_UN)
    sys.exit(child.wait())
PY
    ) | tr -d '\r' | timeless
  }
  shown() { sed 's/\x1b/\\e/g' <<< "$1"; }
  out=$(held pty compile --diagnostics)
  if [[ "$out" =~ $'\x1b'\[Kteq\ compile:\ starting,\ [0-9]+\ s ]] && [[ "$out" == *$'\x1b[Kteq: --diagnostics needs a file'* ]] && [[ "$out" != *"teq compile: "[0-9]* ]]; then
    pass "compile on a terminal, its start held past the second: a request refused for its arguments ends with the refusal"
  else
    fail "a compile without its diagnostics file on a terminal, the start held: $(shown "$out")"
  fi
  out=$(held pipe compile --diagnostics)
  if [ "$out" = "teq: --diagnostics needs a file" ]; then
    pass "compile off a terminal, its start held past the second: the same refusal is its line alone"
  else
    fail "a compile without its diagnostics file off a terminal, the start held: $(shown "$out")"
  fi
  out=$(held pty compile --diagnostics nosuchdir/d.jsonl)
  if [[ "$out" =~ $'\x1b'\[Kteq\ compile:\ starting,\ [0-9]+\ s ]] && [[ "$out" == *"teq: cannot write "*"nosuchdir/d.jsonl"* ]] && [[ "$out" != *"teq compile: "[0-9]* ]]; then
    pass "compile on a terminal, its start held past the second: a diagnostics file that cannot be written ends with that line"
  else
    fail "a compile whose diagnostics file cannot be written, on a terminal, the start held: $(shown "$out")"
  fi
  out=$(held pty run app main --diagnostics nosuchdir/d.jsonl)
  if [[ "$out" =~ $'\x1b'\[Kteq\ run:\ starting,\ [0-9]+\ s ]] && [[ "$out" == *"teq: cannot write "*"nosuchdir/d.jsonl"* ]] && [[ "$out" != *"teq run: "[0-9]* ]]; then
    pass "run on a terminal, its start held past the second: a diagnostics file that cannot be written ends with that line"
  else
    fail "a run whose diagnostics file cannot be written, on a terminal, the start held: $(shown "$out")"
  fi
  # A start that fails after the status (the daemon's log cannot be opened): the client's own line ends it.
  (cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
  mv "$b/target/teq/task.log" "$work/task.log.kept" && mkdir "$b/target/teq/task.log"
  out=$(held pty compile app)
  rmdir "$b/target/teq/task.log" && mv "$work/task.log.kept" "$b/target/teq/task.log"
  if [[ "$out" =~ $'\x1b'\[Kteq\ compile:\ starting,\ [0-9]+\ s ]] && [[ "$out" == *"teq: cannot "*"task.log"* ]] && [[ "$out" != *"teq compile: "[0-9]* ]]; then
    pass "compile on a terminal, its start held past the second: a start that fails ends with the client's line"
  else
    fail "a compile whose daemon cannot start, on a terminal, the start held: $(shown "$out")"
  fi
  cp "$b/teq.lock" "$work/teq.lock.kept"
  echo '{"severity":"error","shown":"an earlier run\n"}' > "$work/unserved.records"
  out=$(held pty-broken compile app --diagnostics "$work/unserved.records")
  cp "$work/teq.lock.kept" "$b/teq.lock"
  if [[ "$out" =~ $'\x1b'\[Kteq\ compile:\ starting,\ [0-9]+\ s ]] && [[ "$out" == *"teq: the daemon ended ("*") before it listened"* ]] && [[ "$out" != *"teq compile: "[0-9]* ]] &&
    [ "$(wc -l < "$work/unserved.records" | tr -d ' ')" = 1 ] && grep -q '^{"severity":"failure","kind":"other","message":"the daemon ended (.*) before it listened' "$work/unserved.records"; then
    pass "compile on a terminal, its start held past the second: a daemon that ends before it listens ends with the client's line, the records made afresh with that failure alone"
  else
    fail "a compile whose daemon ends before it listens, on a terminal, the start held: $(shown "$out")"
  fi
fi
# A daemon that ends without an answer after its build was named (it is killed while the generator sleeps, which
# for this row is eight seconds, so that the build cannot answer first): the client's line ends the command, exit 2;
# the request is not sent to another daemon, since lines of its answer were read.
{ echo 'sleep 8'; cat "$work/gen.sh.kept"; } > "$b/gen.sh"
echo 'one two three four five six seven eight nine ten eleven' > "$b/labels.txt"
echo '{"severity":"error","shown":"an earlier run\n"}' > "$work/killed.records"
(cd "$b" && timeout 150 "$TEQ" compile app --diagnostics "$work/killed.records" > "$work/killed.out" 2> "$work/killed.err"; echo $? > "$work/killed.code") &
for _ in $(seq 1 100); do grep -q "^compiling app, core" "$work/killed.err" 2> /dev/null && break; sleep 0.1; done
# The daemon leads its own process group: its generator's sleep goes with it, and writes nothing after.
daemon=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["pid"])' "$b/target/teq/daemon.json" 2> /dev/null)
[ -n "$daemon" ] && kill -9 -- "-$daemon" 2> /dev/null
wait
err=$(timeless < "$work/killed.err" | sed "s|$b/||")
if [ ! -s "$work/killed.out" ] && [ "$(cat "$work/killed.code")" = 2 ] && [[ "$err" =~ ^compiling\ app,\ core\ \(1\ of\ 1\)(,\ started\ now)?$'\n'teq:\ the\ daemon\ ended\ without\ an\ answer\ \(see\ target/teq/task.log\)$ ]] &&
  [ "$(wc -l < "$work/killed.records" | tr -d ' ')" = 1 ] && grep -q '^{"severity":"failure","kind":"crash","message":"the daemon ended without an answer (see .*task.log)","shown":"teq: the daemon ended without an answer (see .*task.log)\\n"}$' "$work/killed.records"; then
  pass "compile: a daemon that ends without an answer after its build was named: the client's line, exit 2, no second try; the records hold that failure, the client's, and nothing of an earlier run"
else
  fail "a compile whose daemon is killed after its header: $(cat "$work/killed.out") // $err"
fi
cp "$work/gen.sh.kept" "$b/gen.sh"
echo 'one two three four' > "$b/labels.txt"
(cd "$b" && timeout 150 "$TEQ" compile app > /dev/null 2>&1)
# The records a reader pairs a request's builds by (`--diagnostics`; docs/TOOLING.md), as the daemon writes them: after
# a build's diagnostics its outcome; a failed generator's failure with its kind, its message naming the configuration
# by its key where its line names the project, and the build's outcome of it; a test run's end with its summary's
# counts, or why nothing ran. No line of the command is read for any of them.
rec=$work/records.jsonl
recorded() { (cd "$b" && timeout 150 "$TEQ" "$@" --diagnostics "$rec" 2>&1); }
out=$(recorded compile app core)
if [ "$(grep -c . "$rec")" = 1 ] && grep -Eq '^\{"key":"app/test","severity":"outcome","projects":\["app","core"\],"ok":true,"errors":0,"failed":null,"why":null,"ms":[0-9.]+\}$' "$rec"; then
  pass "records: a build that passed leaves one record, its outcome: the configuration, the projects asked for that it covered, no error, its time"
else
  fail "records, a passing build: $out // $(cat "$rec")"
fi
cp "$b/app/src/app/Main.scala" "$work/Main.scala.records"
echo '  val broken: Int = "no"' >> "$b/app/src/app/Main.scala"
out=$(recorded compile app)
cp "$work/Main.scala.records" "$b/app/src/app/Main.scala"
if [ "$(grep -c . "$rec")" = 2 ] && [ "$(head -1 "$rec" | grep -c '^{"key":"app/test","severity":"error","file":"app/src/app/Main.scala"')" = 1 ] &&
  [ "$(tail -1 "$rec" | grep -Ec '^\{"key":"app/test","severity":"outcome","projects":\["app"\],"ok":false,"errors":1,"failed":null,"why":null,"ms":[0-9.]+\}$')" = 1 ] && [[ "$out" == *$'\n'"app: 1 error" ]]; then
  pass "records: a build with an error: the error's record, then the outcome that counts it"
else
  fail "records, a build with an error: $out // $(cat "$rec")"
fi
printf '%s\n' 'echo started' 'exit 3' > "$b/gen.sh"
echo 'one two three four five six' > "$b/labels.txt"
out=$(recorded compile app)
code=$?
cp "$work/gen.sh.kept" "$b/gen.sh"
echo 'one two three four' > "$b/labels.txt"
if [ $code = 1 ] && [[ "$(untold <<< "$out")" == "teq: app: command generator 0: \`sh gen.sh labels.txt "*"\` failed (exit status: 3): started" ]] && [ "$(grep -c . "$rec")" = 2 ] &&
  [ "$(head -1 "$rec" | grep -c '^{"key":"app/test","severity":"failure","kind":"generator","message":"command generator 0 of app/compile: `sh gen.sh labels.txt .*` failed (exit status: 3): started","shown":"teq: app: command generator 0: ')" = 1 ] &&
  [ "$(tail -1 "$rec" | grep -c '^{"key":"app/test","severity":"outcome","projects":\["app"\],"ok":false,"errors":0,"failed":"generator","why":"command generator 0 of app/compile: .* failed (exit status: 3): started","ms":null}$')" = 1 ]; then
  pass "records: a generator that fails: its line names the project, its failure's record the kind and the configuration's key, and the build's outcome says why it failed"
else
  fail "records, a failing generator ($code): $out // $(cat "$rec")"
fi
(cd "$b" && timeout 150 "$TEQ" compile app > /dev/null 2>&1)
out=$(recorded test app)
summary=$(grep -E '^app: [0-9]+ suites?, ' <<< "$out")
counts=$(sed -E 's/^app: ([0-9]+) suites?, ([0-9]+) passed, .*/"suites":\1,"passed":\2,/' <<< "$summary")
if [ -n "$summary" ] && grep -q '"key":"app/test","severity":"outcome","projects":\["app"\],"ok":true' "$rec" && [ "$(tail -1 "$rec" | grep -Ec '^\{"key":"app/test","severity":"tests",'"$counts"'"ms":[0-9]+,"built_ms":[0-9]+\}$')" = 1 ]; then
  pass "records: a test run: its build's outcome, then its tests' end with the summary's counts, the statuses that have events"
else
  fail "records, a test run: $summary // $(cat "$rec")"
fi
out=$(recorded test app 'app.NoSuchSuite*')
if [[ "$out" == *"app: no suite to run"* ]] && [ "$(tail -1 "$rec")" = '{"key":"app/test","severity":"tests","idle":"no suite to run"}' ]; then
  pass "records: a test run with nothing to run: its tests' end says why"
else
  fail "records, an idle test run: $out // $(cat "$rec")"
fi
# One request's records, whole (`--diagnostics`; src/task/client.rs `Records`): a request writes its records to a file
# of its own beside the one the command names, and its client moves it over the named file when the request ends. Two
# compiles at once that name one file (the second starts while the first's generator sleeps): the file holds one
# request's outcome, not both, and nothing is left beside it. A client killed while its request builds: the file it
# named is empty (emptied as the request started: not an earlier run's records) and the daemon removes the request's
# own file at the build's end. Of two requests the last to END is the one the file holds: a refused request that
# ends while a compile builds leaves its own records (none), the compile's replace them at its end.
{ echo 'sleep 3'; cat "$work/gen.sh.kept"; } > "$b/gen.sh"
shared=$work/shared.jsonl
beside() { ls "$work" | grep -c '^shared\.jsonl\.teq-'; }
building() { for _ in $(seq 1 100); do grep -q "^compiling app, core" "$1" 2> /dev/null && break; sleep 0.1; done; }
echo 'one two three four five' > "$b/labels.txt"
echo '{"severity":"error","shown":"an earlier run\n"}' > "$shared"
(cd "$b" && timeout 150 "$TEQ" compile app --diagnostics "$shared" > /dev/null 2> "$work/shared1.err"; echo $? > "$work/shared1.code") &
building "$work/shared1.err"
(cd "$b" && timeout 150 "$TEQ" compile app --diagnostics "$shared" > /dev/null 2> "$work/shared2.err"; echo $? > "$work/shared2.code") &
wait
if [ "$(cat "$work/shared1.code")" = 0 ] && [ "$(cat "$work/shared2.code")" = 0 ] && [ "$(grep -c . "$shared")" = 1 ] &&
  grep -q '^{"key":"app/test","severity":"outcome","projects":\["app"\],"ok":true' "$shared" && [ "$(beside)" = 0 ]; then
  pass "records: two compiles at once that name one file: the file holds one request's records, whole, and nothing is left beside it"
else
  fail "records, two requests naming one file ($(cat "$work/shared1.code"), $(cat "$work/shared2.code"), beside $(beside)): $(cat "$shared")"
fi
echo 'one two three four five six' > "$b/labels.txt"
echo '{"severity":"error","shown":"an earlier run\n"}' > "$shared"
(cd "$b" && exec "$TEQ" compile app --diagnostics "$shared" > /dev/null 2> "$work/shared1.err") &
client=$!
building "$work/shared1.err"
during=$(beside)
kill -9 "$client" 2> /dev/null
wait "$client" 2> /dev/null
for _ in $(seq 1 150); do [ "$(beside)" = 0 ] && break; sleep 0.1; done
if [ "$during" = 1 ] && [ ! -s "$shared" ] && [ "$(beside)" = 0 ]; then
  pass "records: a client killed while its request builds: the file it named is empty, and the daemon removes the request's own file when the build ends"
else
  fail "records, a client killed mid-build (beside $during while it built, $(beside) after): $(cat "$shared")"
fi
echo 'one two three four five six seven' > "$b/labels.txt"
(cd "$b" && timeout 150 "$TEQ" compile app --diagnostics "$shared" > /dev/null 2> "$work/shared1.err"; echo $? > "$work/shared1.code") &
building "$work/shared1.err"
out=$( (cd "$b" && timeout 150 "$TEQ" compile nosuch --diagnostics "$shared") 2>&1)
code=$?
between=$(grep -c . "$shared")
wait
if [ $code != 0 ] && [ "$between" = 0 ] && [ "$(cat "$work/shared1.code")" = 0 ] && [ "$(grep -c . "$shared")" = 1 ] &&
  grep -q '^{"key":"app/test","severity":"outcome","projects":\["app"\],"ok":true' "$shared" && [ "$(beside)" = 0 ]; then
  pass "records: of two requests that name one file the last to end is the one it holds: a refused request ends while a compile builds and leaves its own records (none), the compile's replace them at its end"
else
  fail "records, the second request ending first ($code, $between between, $(cat "$work/shared1.code")): $out // $(cat "$shared")"
fi
cp "$work/gen.sh.kept" "$b/gen.sh"
echo 'one two three four' > "$b/labels.txt"
(cd "$b" && timeout 150 "$TEQ" compile app > /dev/null 2>&1)
# A request the daemon cannot read (src/task/daemon.rs `serve`), sent to the real daemon's port: one byte that is no
# UTF-8 before the request's newline, and a connection closed with no request. The daemon answers each with a
# refusal's line and exit code 2 on that connection, never with silence, and is the same daemon after it, serving the
# next command.
if command -v python3 > /dev/null 2>&1; then
  (cd "$b" && timeout 150 "$TEQ" compile app > /dev/null 2>&1)
  answers=$(timeout 60 python3 - "$b/target/teq/daemon.json" << 'PY'
import json, socket, sys
info = json.load(open(sys.argv[1]))
def answered(request):
    with socket.create_connection(("127.0.0.1", info["port"]), 10) as s:
        s.settimeout(10)
        s.sendall(request)
        s.shutdown(socket.SHUT_WR)
        data = b""
        while True:
            part = s.recv(65536)
            if not part:
                break
            data += part
    return data.decode().replace("\n", " ").strip()
print(info["pid"])
print(answered(b'{"token":"' + info["token"].encode() + b'","verb":"compile"\xff}\n'))
print(answered(b""))
PY
)
  out=$(task compile app)
  after=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["pid"])' "$b/target/teq/daemon.json" 2> /dev/null)
  if [ "$answers" = "$after"$'\n''{"err":"teq: a request that is not UTF-8\n"} {"exit":2}'$'\n''{"err":"teq: an empty request\n"} {"exit":2}' ] && [ "$(untold <<< "$out")" = "app: up to date" ]; then
    pass "a request the daemon cannot read, one that is not UTF-8 and an empty one, is refused with a line and exit code 2, and the daemon serves the next command"
  else
    fail "a request the daemon cannot read: $answers // daemon $after // $out"
  fi
fi
# The client and a daemon that will not serve it (src/task/client.rs `exchange_tries`), against a stand-in daemon
# (tests/support/fake_daemon.py: it holds the lock, advertises itself and answers each connection one way). One that
# answers `restart` and is slow to end is asked ONCE: the next daemon is started beside it and waited for, the wait
# said, the command served. One that closes before any line of an answer and is STILL THERE (its advertisement
# standing, its lock held) is no ending daemon: the command fails with the client's line alone, a compile and a
# test alike, and no daemon is started to wait for its lock (one started would wait, say so, and serve the command). One that is GONE with the connection (its advertisement
# withdrawn, its lock free), or ENDING (its advertisement withdrawn, its lock held a while): a compile goes to the
# next daemon; a test does not (its suites may have begun): the client's line, exit 2, and the records hold that
# failure alone.
if command -v python3 > /dev/null 2>&1; then
  standin() {
    (cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
    : > "$work/standin.log"
    python3 tests/support/fake_daemon.py "$b" "$1" "$2" "$work/standin.log" &
    standin_pid=$!
    for _ in $(seq 50); do grep -q listening "$work/standin.log" && break; sleep 0.1; done
  }
  asked() { grep -c ' request ' "$work/standin.log"; }
  ended_line='teq: the daemon ended without an answer (see '
  standin restart 3
  out=$( (cd "$b" && timeout 150 "$TEQ" compile app) 2> "$work/standin.err")
  code=$?
  wait $standin_pid 2> /dev/null
  if [ $code = 0 ] && [ "$(asked)" = 1 ] && [ "$(head -1 "$work/standin.err")" = "teq: waiting for the previous teq daemon to stop" ] && [[ "$out" == "app: "* ]]; then
    pass "restart: a daemon that answers restart and is slow to end is asked once; the next one is waited for, the wait said, and serves the command"
  else
    fail "restart, a slow ending daemon ($code, asked $(asked)): $out // $(cat "$work/standin.err") // $(cat "$work/standin.log")"
  fi
  # Still there after the silence: the stand-in keeps its advertisement and its lock for four seconds.
  standin nothing 4
  out=$( (cd "$b" && timeout 150 "$TEQ" compile app) 2> "$work/standin.err")
  code=$?
  if [ $code = 2 ] && [ "$(asked)" = 1 ] && [ -z "$out" ] && [[ "$(cat "$work/standin.err")" == "$ended_line"*")" ]]; then
    pass "restart: a compile whose daemon closes before any line of an answer and is still there fails with the client's line alone: no daemon is started to wait for the lock it keeps"
  else
    fail "restart, a compile under a daemon that says nothing and stays ($code, asked $(asked)): $out // $(cat "$work/standin.err") // $(cat "$work/standin.log")"
  fi
  wait $standin_pid 2> /dev/null
  standin nothing 4
  echo '{"severity":"error","shown":"an earlier run\n"}' > "$work/standin.records"
  out=$( (cd "$b" && timeout 150 "$TEQ" test app --diagnostics "$work/standin.records") 2>&1)
  code=$?
  wait $standin_pid 2> /dev/null
  if [ $code = 2 ] && [ "$(asked)" = 1 ] && [[ "$out" == "$ended_line"*")" ]] &&
    [ "$(wc -l < "$work/standin.records" | tr -d ' ')" = 1 ] && grep -q '^{"severity":"failure","kind":"crash","message":"the daemon ended without an answer' "$work/standin.records"; then
    pass "restart: a test whose daemon closes before any line of an answer and is still there fails at once: the client's line, exit 2, its record alone"
  else
    fail "restart, a test under a daemon that says nothing and stays ($code, asked $(asked)): $out // $(cat "$work/standin.records")"
  fi
  # Gone with the connection.
  standin gone 0
  out=$( (cd "$b" && timeout 150 "$TEQ" compile app) 2> "$work/standin.err")
  code=$?
  wait $standin_pid 2> /dev/null
  if [ $code = 0 ] && [ "$(asked)" = 1 ] && [[ "$out" == "app: "* ]] && ! grep -q 'ended without an answer' "$work/standin.err"; then
    pass "restart: a compile whose daemon ended before any line of an answer is sent to the next daemon"
  else
    fail "restart, a compile under a daemon that is gone ($code, asked $(asked)): $out // $(cat "$work/standin.err") // $(cat "$work/standin.log")"
  fi
  standin gone 0
  echo '{"severity":"error","shown":"an earlier run\n"}' > "$work/standin.records"
  out=$( (cd "$b" && timeout 150 "$TEQ" test app --diagnostics "$work/standin.records") 2>&1)
  code=$?
  wait $standin_pid 2> /dev/null
  if [ $code = 2 ] && [ "$(asked)" = 1 ] && [[ "$out" == "$ended_line"*")" ]] &&
    [ "$(wc -l < "$work/standin.records" | tr -d ' ')" = 1 ] && grep -q '^{"severity":"failure","kind":"crash","message":"the daemon ended without an answer' "$work/standin.records"; then
    pass "restart: a test whose daemon ended before any line of an answer is not sent again: the client's line, exit 2, its record alone"
  else
    fail "restart, a test under a daemon that is gone ($code, asked $(asked)): $out // $(cat "$work/standin.records")"
  fi
  # Ending: the advertisement withdrawn as the connection closes, the lock held three seconds more.
  standin withdrawn 3
  out=$( (cd "$b" && timeout 150 "$TEQ" compile app) 2> "$work/standin.err")
  code=$?
  wait $standin_pid 2> /dev/null
  if [ $code = 0 ] && [ "$(asked)" = 1 ] && [ "$(head -1 "$work/standin.err")" = "teq: waiting for the previous teq daemon to stop" ] && [[ "$out" == "app: "* ]]; then
    pass "restart: a compile whose daemon withdrew its advertisement and closed before any line is sent to the next daemon, which waits for the ending one's lock, the wait said"
  else
    fail "restart, a compile under a daemon that is ending ($code, asked $(asked)): $out // $(cat "$work/standin.err") // $(cat "$work/standin.log")"
  fi
  (cd "$b" && timeout 150 "$TEQ" compile app > /dev/null 2>&1)
fi
# The old shape, an export of a plugin before the block's mainClass and the block for every JVM
# project: app, four product mains and app.Main declared, is refused naming its own four alone (not
# core's CoreMain, not the test sources' app.tool); core, without a block, as predating it.
OLD_SHAPE=1 write_export 0.1.7-check.1 80
out=$(run_app)
code=$?
err=$(cat "$work/run.err")
out3=$( (cd "$b" && timeout 30 "$TEQ" run core x 2>&1) )
code3=$?
# The stage reads the stage block's own `mainClass`, which such a plugin always wrote: app.Main
# is staged where `run` refuses.
out4=$(task stage app)
code4=$?
write_export 0.1.7-check.1 80
if [ $code = 2 ] && [[ "$err" == *"app declares no main class and its products hold 4, which sbt's run would ask to choose among: app.Exit, app.Main, app.Sleep, app.Stubborn; name one"* ]] && [ $code3 = 2 ] && [[ "$out3" == *"core has no run block: its export predates the block"*"(app, nest, pair, pkg, solo, util have one)"* ]] &&
  [ $code4 = 0 ] && grep -q "'app.Main'" "$b/app/target/docker/stage/4/opt/docker/bin/app"; then
  pass "run: an export of an older plugin declares none, so app's own products decide, core's and the test sources' mains left out; a project without a block is refused as predating it; the stage block's own class is staged"
else
  fail "run over the old shape ($code, $code3, stage $code4): $err // $out3 // $out4"
fi
(cd "$b" && exec timeout 150 "$TEQ" run app sleep > "$work/sleep.out" 2>&1) &
client=$!
for _ in $(seq 100); do grep -q '^sleeping' "$work/sleep.out" 2> /dev/null && break; sleep 0.1; done
java_pid=$(pgrep -f "$b/target/teq/app/runtime/run.args" | head -1)
kill -INT "$client"
wait "$client"
code=$?
sleep 0.5
if [ $code = 130 ] && [ -n "$java_pid" ] && ! alive "$java_pid"; then pass "run passes SIGINT on to the program's group and exits as it does"; else fail "run's SIGINT ($code, java $java_pid): $(cat "$work/sleep.out")"; fi
(cd "$b" && exec timeout 150 "$TEQ" run app stubborn > "$work/stubborn.out" 2>&1) &
client=$!
for _ in $(seq 100); do grep -q '^stubborn' "$work/stubborn.out" 2> /dev/null && break; sleep 0.1; done
java_pid=$(pgrep -f "$b/target/teq/app/runtime/run.args" | head -1)
started=$(date +%s)
kill -TERM "$client"
wait "$client"
code=$?
took=$(( $(date +%s) - started ))
sleep 0.5
if [ $code = 143 ] && [ "$took" -le 8 ] && [ -n "$java_pid" ] && ! alive "$java_pid"; then pass "run gives a program whose shutdown hangs 5 s after a signal passed on, then kills it"; else fail "run's bound ($code in $took s, java $java_pid): $(cat "$work/stubborn.out")"; fi
OUTPUT_VERSION=99 write_export 0.1.7-check.1 80
out=$( (cd "$b" && timeout 30 "$TEQ" run app main 2>&1) )
code=$?
write_export 0.1.7-check.1 80
if [ $code = 2 ] && [[ "$out" == *"older than the 99 the export's classes are for"* ]]; then pass "run refuses a JVM older than the export's classes"; else fail "run's old JVM ($code): $out"; fi

# `stage`: app's Docker stage from the export's mappings.
stage_dir=$b/app/target/docker/stage
entries() { python3 -c 'import sys, zipfile; print("\n".join(i.filename for i in zipfile.ZipFile(sys.argv[1]).infolist()))' "$1"; }
manifest() { python3 -c 'import sys, zipfile; print(zipfile.ZipFile(sys.argv[1]).read("META-INF/MANIFEST.MF").decode())' "$1"; }
out=$(task stage app)
app_jar=$stage_dir/4/opt/docker/lib/app.app-1.0.jar
core_jar=$stage_dir/4/opt/docker/lib/core.core-1.0.jar
if [ $? = 0 ] && [[ "$out" == *"app: staged 6 files in layers 2, 4 under app/target/docker/stage"* ]] &&
  cmp -s "$lib" "$stage_dir/2/opt/docker/lib/org.scala-lang.scala-library-3.8.4.jar" && cmp -s "$lib3" "$stage_dir/2/opt/docker/lib/org.scala-lang.scala3-library_3-3.8.4.jar" &&
  cmp -s "$b/lib/extra.jar" "$stage_dir/2/opt/docker/lib/extra.jar" && [ ! -L "$stage_dir/2/opt/docker/lib/extra.jar" ] && [ -x "$stage_dir/4/opt/docker/bin/app" ] &&
  grep -q "'app.Main'" "$stage_dir/4/opt/docker/bin/app"; then
  pass "stage: the artifacts and the repository's jar copied into their layers, the script executable and running the block's declared class over app's four product mains"
else
  fail "stage: $out"
fi
app_entries=$(entries "$app_jar")
core_entries=$(entries "$core_jar")
if [ "$(echo "$app_entries" | head -1)" = META-INF/MANIFEST.MF ] && echo "$app_entries" | grep -qx 'app/Main.class' && echo "$app_entries" | grep -qx 'app/Labels.class' && echo "$app_entries" | grep -qx 'app.txt' && echo "$app_entries" | grep -qx 'assets/message.txt' &&
  ! echo "$app_entries" | grep -q '^core/\|MainTest\|core.txt' && echo "$core_entries" | grep -qx 'core/Core.class' && echo "$core_entries" | grep -qx 'core.txt' && ! echo "$core_entries" | grep -q '^app/' &&
  manifest "$app_jar" | grep -q '^Main-Class: app.Main' && ! manifest "$core_jar" | grep -q 'Main-Class'; then
  pass "stage: each product's jar holds the class files of its own sources (a generated one's too) and its resources (through a linked directory too), no test class, the manifest's attributes"
else
  fail "stage's jars: $app_entries // $core_entries"
fi
rm -rf "$work/image" && mkdir -p "$work/image" && cp -R "$stage_dir/2/opt/docker/." "$stage_dir/4/opt/docker/." "$work/image/"
out=$(cd "$work" && timeout 60 sh image/bin/app 2>&1)
if [ "$out" = "$main_out" ]; then pass "stage: the start script runs the main class over the staged jars, from any directory"; else fail "the staged script: $out (run gave $main_out)"; fi
# A jar written again is renamed into place: another inode.
inode() { python3 -c 'import os, sys; print(os.stat(sys.argv[1]).st_ino)' "$1"; }
stamp=$(inode "$app_jar")
touch "$stage_dir/2/opt/docker/lib/stale.jar"
mkdir -p "$stage_dir/9/opt"
out=$(task stage app)
if [ $? = 0 ] && [ ! -e "$stage_dir/2/opt/docker/lib/stale.jar" ] && [ ! -e "$stage_dir/9" ] && [ "$(inode "$app_jar")" = "$stamp" ]; then
  pass "stage again: what the mappings no longer name removed, a jar whose bytes are the same left alone"
else
  fail "the second stage: $out"
fi
echo edited > "$b/core/resources/core.txt"
task stage app > /dev/null
read_entry() { python3 -c 'import sys, zipfile; print(zipfile.ZipFile(sys.argv[1]).read(sys.argv[2]).decode().strip())' "$1" "$2"; }
edited=$(read_entry "$core_jar" core.txt)
echo core > "$b/core/resources/core.txt"
if [ "$edited" = edited ] && [ "$(inode "$app_jar")" = "$stamp" ]; then pass "stage after a resource's edit: its product's jar written anew, the other left alone"; else fail "the edited resource: $edited"; fi
out=$(task stage core)
code=$?
STAGE_DIRECTORY=app write_export 0.1.7-check.1 80
out2=$(task stage app)
code2=$?
write_export 0.1.7-check.1 80
if [ $code = 2 ] && [[ "$out" == *"core has no stage block"*"(app, pair, solo, util have one)"* ]] && [ $code2 = 1 ] && [[ "$out2" == *"the stage's directory app is no directory under a target directory of the build"* ]] && [ -f "$b/app/src/app/Main.scala" ]; then
  pass "stage refuses a project without a stage block and a directory it would empty outside a target directory"
else
  fail "stage's refusals ($code, $code2): $out // $out2"
fi
# Without `mainClass` in the block, the plugin's shape for a build leaving the key alone, the class
# is implied as `run` implies it: solo's single product main (`solo.Solo`, its `main` inherited
# through core's trait) is the script's and its jar's `Main-Class`, core's jar still without one,
# and the staged script runs it; with `mainClassNone`, the shape for a build setting the key to
# None, the script runs it and the manifest keeps no `Main-Class`, as sbt leaves it; pair's two are
# refused naming both, util's none as "no main class", in the stage's own words (native-packager
# would write a script per class, or none), and nothing staged.
solo_stage=$b/solo/target/docker/stage
solo_jar=$solo_stage/4/opt/docker/lib/solo.solo-1.0.jar
out=$(task stage solo)
code=$?
if [ $code = 0 ] && [[ "$out" == *"solo: staged 5 files in layers 2, 4 under solo/target/docker/stage"* ]] && grep -q "'solo.Solo'" "$solo_stage/4/opt/docker/bin/solo" &&
  manifest "$solo_jar" | grep -q '^Main-Class: solo.Solo' && ! manifest "$solo_stage/4/opt/docker/lib/core.core-1.0.jar" | grep -q 'Main-Class'; then
  pass "stage: without mainClass in the block, the single product main is the script's and the project's own manifest's"
else
  fail "stage solo ($code): $out // $(manifest "$solo_jar" 2>&1)"
fi
rm -rf "$work/image" && mkdir -p "$work/image" && cp -R "$solo_stage/2/opt/docker/." "$solo_stage/4/opt/docker/." "$work/image/"
out=$(cd "$work" && timeout 60 sh image/bin/solo x y 2>&1)
if [ "$out" = "solo x y" ]; then pass "stage: the staged script runs the implied class"; else fail "the staged solo script: $out"; fi
STAGE_NONE=1 write_export 0.1.7-check.1 80
out=$(task stage solo)
code=$?
write_export 0.1.7-check.1 80
if [ $code = 0 ] && grep -q "'solo.Solo'" "$solo_stage/4/opt/docker/bin/solo" && ! manifest "$solo_jar" | grep -q 'Main-Class'; then
  pass "stage: with mainClassNone in the block, the script runs the implied class and the manifest keeps no Main-Class"
else
  fail "stage solo with mainClassNone ($code): $out // $(manifest "$solo_jar" 2>&1)"
fi
out=$(task stage pair)
code=$?
out2=$(task stage util)
code2=$?
if [ $code = 2 ] && [[ "$out" == *"teq: pair declares no main class and its products hold 2, for which native-packager would write a start script each: pair.A, pair.b; set Compile / mainClass := Some(one of them) and export again"* ]] && [ ! -e "$b/pair/target/docker" ] &&
  [ $code2 = 2 ] && [[ "$out2" == *"teq: no main class in util's products, which native-packager would stage without a start script"* ]] && [ ! -e "$b/util/target/docker" ]; then
  pass "stage refuses a project with two product mains and none declared, naming both with the declaration as the remedy, and one whose products hold none, staging nothing"
else
  fail "stage's implied refusals ($code, $code2): $out // $out2"
fi
task stop > /dev/null

# The fetch section's compiles see no coursier cache, so scala-library, which every case's classpath keeps beside the jars
# under test, is the shared cache's: seeded here as a suite that resolved it earlier leaves it, so no case fetches it.
# scala3-library is not seeded: x:lib:1.0 carries its bytes, and a seeded copy would be its sibling, not a fetch.
[ -f "$lib" ] || { echo "FAIL: $lib is not in the coursier cache (incomplete validation)"; exit 1; }
mkdir -p "$TEQ_CACHE_DIR/artifacts/$(shasum "$lib" | cut -d' ' -f1)" && cp "$lib" "$TEQ_CACHE_DIR/artifacts/$(shasum "$lib" | cut -d' ' -f1)/"
# others <output> <key>...: the keys of the output's `teq: fetching` lines but those named, each a case's failure.
others() { local out=$1; shift; printf '%s\n' "$out" | sed -nE 's/^teq: fetching ([^ ]+) \(.*/\1/p' | grep -vxF -f <(printf '%s\n' "$@") | tr '\n' ' '; }
# The fetch: the jar served over loopback http, absent from an empty coursier cache.
mkdir -p "$work/repo/x/lib/1.0" "$work/empty"
cp "$lib3" "$work/repo/x/lib/1.0/lib-1.0.jar"
port=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
(cd "$work/repo" && exec timeout 300 python3 -m http.server "$port" --bind 127.0.0.1 > /dev/null 2>&1) &
server=$!
disown "$server"
for _ in $(seq 50); do curl -fs "http://127.0.0.1:$port/" > /dev/null && break; sleep 0.1; done
sha1=$(shasum "$lib3" | cut -d' ' -f1)
size=$(wc -c < "$lib3" | tr -d ' ')
fetch_export() {
  python3 - "$b/teq.lock" "$port" "$1" "$size" <<'PY'
import sys
import importlib.util, os
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
file, port, sha1, size = sys.argv[1:]
e = lock.parse(open(file, encoding="utf-8").read())
e["repositories"].append({"id": "local", "url": f"http://127.0.0.1:{port}/"})
e["projects"]["core"]["configurations"]["compile"]["classpath"][0] = "x:lib:1.0"
e["jars"]["x:lib:1.0"] = f"local {sha1} {size}"
open(file, "w", encoding="utf-8").write(lock.canonical(e))
PY
}
fetch_export 0000000000000000000000000000000000000000
out=$( (cd "$b" && COURSIER_CACHE=$work/empty timeout 150 "$TEQ" compile core 2>&1) )
if [ $? = 1 ] && [[ "$out" == *"where the export pins"*"refused"* ]] && [ -z "$(find "$TEQ_CACHE_DIR/artifacts" -name '*lib-1.0.jar*' 2> /dev/null)" ] && [ -z "$(others "$out" x:lib:1.0)" ]; then
  pass "a fetched artifact whose sha1 is not the pinned one is refused, nothing left in the cache"
else
  fail "the refused fetch (fetched besides: $(others "$out" x:lib:1.0)): $out"
fi
(cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
write_export 0.1.7-check.9 81
fetch_export "$sha1"
out=$( (cd "$b" && COURSIER_CACHE=$work/empty timeout 150 "$TEQ" compile core 2>&1) )
if [ $? = 0 ] && [ -f "$TEQ_CACHE_DIR/artifacts/$sha1/lib-1.0.jar" ] && [ -z "$(others "$out" x:lib:1.0)" ]; then pass "an artifact missing from coursier's cache is fetched into the shared cache, verified"; else fail "the fetch (fetched besides: $(others "$out" x:lib:1.0)): $out"; fi
# Offline: a version holding an `@`, from a repository with a port that is gone, its jar in
# coursier's cache under coursier's escapes: the build takes that copy and fetches nothing.
(cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
write_export 0.1.7-check.9 81
mkdir -p "$work/coursier/http/127.0.0.1%3A9/x/lib/1.0%40b"
cp "$lib3" "$work/coursier/http/127.0.0.1%3A9/x/lib/1.0%40b/lib-1.0%40b.jar"
python3 - "$b/teq.lock" "$sha1" "$size" <<'PY'
import sys
import importlib.util, os
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
file, sha1, size = sys.argv[1:]
e = lock.parse(open(file, encoding="utf-8").read())
e["repositories"].append({"credentials": "127.0.0.1", "id": "gone", "url": "http://127.0.0.1:9/"})
e["projects"]["core"]["configurations"]["compile"]["classpath"][0] = "x:lib:1.0@b"
e["jars"]["x:lib:1.0@b"] = f"gone {sha1} {size}"
open(file, "w", encoding="utf-8").write(lock.canonical(e))
PY
out=$( (cd "$b" && COURSIER_CACHE=$work/coursier timeout 150 "$TEQ" compile core 2>&1) )
if [ $? = 0 ] && [ -z "$(find "$TEQ_CACHE_DIR/artifacts" -name 'lib-1.0@b.jar' 2> /dev/null)" ] && [ -z "$(others "$out")" ]; then
  pass "a jar whose version holds an @, its repository gone, is coursier's copy under coursier's escapes, nothing fetched"
else
  fail "the offline jar with an @ (fetched besides: $(others "$out")): $out"
fi
(cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)

# The cold fetch (fetch::resolve_all): two configurations at once, f1 and f2, whose classpaths name
# nine small jars of a loopback repository (j4 to j6 on both; jd, on f2's, j1's bytes under another
# name), each answered after a second: four transfers at most in the daemon, one request per sha1, a
# line per transfer on the client's stderr, the classpath's order kept. Then a jar held until released, whose line the client shows before its
# transfer ends; then a 404 beside a transfer that never ends: the failure reported at once, naming
# its jar, the stalled curl ended and no partial file left.
cold=$work/cold
mkdir -p "$cold/repo/x"
for n in 1 2 3 4 5 6 7 8 h; do
  mkdir -p "$cold/repo/x/j$n/1"
  python3 -c 'import sys, zipfile; z = zipfile.ZipFile(sys.argv[1], "w"); z.writestr(f"j{sys.argv[2]}.txt", sys.argv[2]); z.close()' "$cold/repo/x/j$n/1/j$n-1.jar" "$n"
done
mkdir -p "$cold/repo/x/jd/1"
cp "$cold/repo/x/j1/1/j1-1.jar" "$cold/repo/x/jd/1/jd-1.jar"
cport=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
timeout 900 python3 - "$cold/repo" "$cport" "$cold" <<'PY' > /dev/null 2>&1 &
import http.server, os, sys, threading, time
root, port, state = sys.argv[1], int(sys.argv[2]), sys.argv[3]
lock, running = threading.Lock(), [0, 0]
stalled = threading.Event()
class Repository(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        with open(os.path.join(state, "requests"), "a") as f:
            f.write(self.path + "\n")
        path = os.path.join(root, self.path.lstrip("/"))
        if "/js/" in self.path:
            open(os.path.join(state, "stalled"), "w").close()
            stalled.set()
            time.sleep(600)
        if not os.path.isfile(path):
            if self.path == "/x/jm/1/jm-1.jar":
                stalled.wait(60)
            self.send_response(404)
            self.end_headers()
            return
        with lock:
            running[0] += 1
            running[1] = max(running[1], running[0])
            open(os.path.join(state, "peak"), "w").write(str(running[1]))
        if "/jh/" in self.path:
            open(os.path.join(state, "held"), "w").close()
            while not os.path.exists(os.path.join(state, "release")):
                time.sleep(0.05)
        else:
            time.sleep(1)
        body = open(path, "rb").read()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        with lock:
            running[0] -= 1
    def log_message(self, *args):
        pass
http.server.ThreadingHTTPServer(("127.0.0.1", port), Repository).serve_forever()
PY
cserver=$!
for _ in $(seq 50); do curl -s "http://127.0.0.1:$cport/" > /dev/null && break; sleep 0.1; done
# cold_export <f1's jars> <f2's jars>: f1 and f2 over core's sources, each with the Scala
# libraries and the jars named, all pinned from the loopback repository.
cold_export() {
  write_export 0.1.7-check.9 81
  edit_lock "$b/teq.lock" "
import hashlib
e['repositories'].append({'id': 'cold', 'url': 'http://127.0.0.1:$cport/'})
def jar(n):
    data = {'s': b'never', 'm': b'missing'}.get(n) or open(f'$cold/repo/x/j{n}/1/j{n}-1.jar', 'rb').read()
    e['jars'][f'x:j{n}:1'] = f'cold {hashlib.sha1(data).hexdigest()} {len(data)}'
    return f'x:j{n}:1'
for name, jars, sources in (('f1', '$1'.split(), 'core/src'), ('f2', '$2'.split(), 'f2/src')):
    p = dict(e['projects']['core'])
    p['base'] = name
    p['description'] = dict(p['description'], sources=[sources])
    p['configurations'] = {'compile': dict(e['projects']['core']['configurations']['compile'], sources=[sources])}
    p['configurations']['compile']['classpath'] = list(e['projects']['core']['configurations']['compile']['classpath']) + [jar(n) for n in jars]
    if jars:
        e['projects'][name] = p
"
}
# f2's own sources, so that a resident of its own types it beside f1's.
mkdir -p "$b/f2/src/f2"
printf 'package f2\n\nobject F2:\n  val x: Int = 2\n' > "$b/f2/src/f2/F2.scala"
rm -f "$cold/requests"
cold_export "1 2 3 4 5 6" "4 5 6 7 8 d"
started=$(date +%s)
out=$( (cd "$b" && COURSIER_CACHE=$work/empty timeout 150 "$TEQ" compile f1 f2 2>&1) )
code=$?
elapsed=$(($(date +%s) - started))
order=$(grep "starting f1/compile" "$b/target/teq/task.log" | tail -1 | tr ':' '\n' | grep -o 'j[0-9]-1.jar' | tr '\n' ' ')
lines=$(printf '%s\n' "$out" | grep -c '^teq: fetching x:j[0-9d]:1 (')
requests=$(sort "$cold/requests" | uniq -d | wc -l | tr -d ' ')
j1=$(shasum "$cold/repo/x/j1/1/j1-1.jar" | cut -d' ' -f1)
if [ $code = 0 ] && [ -z "$(others "$out" x:j1:1 x:j2:1 x:j3:1 x:j4:1 x:j5:1 x:j6:1 x:j7:1 x:j8:1)" ] && [ "$(cat "$cold/peak")" = 4 ] && [ "$lines" = 8 ] && [ "$(wc -l < "$cold/requests" | tr -d ' ')" = 8 ] && [ "$requests" = 0 ] &&
  [ -f "$TEQ_CACHE_DIR/artifacts/$j1/j1-1.jar" ] && [ -f "$TEQ_CACHE_DIR/artifacts/$j1/jd-1.jar" ] && [ "$order" = "j1-1.jar j2-1.jar j3-1.jar j4-1.jar j5-1.jar j6-1.jar " ] && [ "$elapsed" -lt 30 ]; then
  pass "a cold fetch of two configurations: nine jars in ${elapsed} s, four transfers at most, eight requests (one per sha1), a line each on the client's stderr, the classpath's order kept"
else
  fail "the cold fetch ($code, peak $(cat "$cold/peak" 2> /dev/null), $lines lines, requests $(tr '\n' ' ' < "$cold/requests"), order $order, ${elapsed} s): $out"
fi
(cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
cold_export "h" ""
(cd "$b" && COURSIER_CACHE=$work/empty timeout 150 "$TEQ" compile f1 > "$cold/held.out" 2>&1) &
held=$!
for _ in $(seq 200); do [ -f "$cold/held" ] && break; sleep 0.05; done
sleep 0.5
seen=$(grep -c '^teq: fetching x:jh:1 (' "$cold/held.out")
touch "$cold/release"
wait "$held"
code=$?
if [ "$seen" = 1 ] && [ $code = 0 ] && [ -z "$(others "$(cat "$cold/held.out")" x:jh:1)" ]; then pass "the client shows a jar's line while its transfer is under way"; else fail "the progress before the transfer's end ($seen lines seen, $code): $(cat "$cold/held.out")"; fi
(cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
cold_export "s m" ""
started=$(date +%s)
out=$( (cd "$b" && COURSIER_CACHE=$work/empty timeout 150 "$TEQ" compile f1 2>&1) )
code=$?
elapsed=$(($(date +%s) - started))
parts=$(find "$TEQ_CACHE_DIR/artifacts" -name '*.part' 2> /dev/null)
daemon=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["pid"])' "$b/target/teq/daemon.json" 2> /dev/null)
if [ $code = 1 ] && [ -z "$(others "$out" x:js:1 x:jm:1)" ] && [[ "$out" == *"x:jm:1: GET http://127.0.0.1:$cport/x/jm/1/jm-1.jar answered 404"* ]] && [ -f "$cold/stalled" ] && [ "$elapsed" -lt 20 ] && [ -z "$parts" ] && [ -n "$daemon" ] && ! pgrep -P "$daemon" -x curl > /dev/null; then
  pass "a failure beside a transfer that never ends: reported in ${elapsed} s naming its jar, the stalled curl ended, no partial file left"
else
  stalled=no; [ -f "$cold/stalled" ] && stalled=yes
  curls=unknown; [ -n "$daemon" ] && curls=$(pgrep -P "$daemon" -x curl | wc -l | tr -d ' ')
  fail "the failure beside a stalled transfer ($code, ${elapsed} s, parts: $parts, stalled: $stalled, curl children: $curls): $out"
fi
(cd "$b" && timeout 30 "$TEQ" stop > /dev/null 2>&1)
kill "$cserver" 2> /dev/null

# A Scala.js project's one build and its dev loop, over an export of its own: `web`, whose
# generator writes its labels, and `side`, a project whose block the loop does not read. The
# package manager and the dev command are scripts: the one records its runs and makes
# node_modules, the other records its start, its arguments and TEQ, and waits.
w=$work/w
mkdir -p "$w/web/src/web" "$w/side/src" "$w/bin" "$w/project"
cat > "$w/web/src/web/Main.scala" <<'EOF'
package web

object Main:
  def main(args: Array[String]): Unit = println("hello " + Labels.text)
EOF
echo 'lazy val web = project' > "$w/build.sbt"
echo 'sbt.version=2.0.8' > "$w/project/build.properties"
echo one > "$w/labels.txt"
cat > "$w/gen.sh" <<'EOF'
mkdir -p "$2/web"
printf 'package web\n\nobject Labels:\n  val text: String = "%s"\n' "$(cat "$1")" > "$2/web/Labels.scala"
EOF
cat > "$w/bin/fakepm" <<'EOF'
#!/bin/sh
echo "$PWD $*" >> "$FAKEPM_LOG"
mkdir -p node_modules
[ -f fake.lock ] || echo 'lock 1' > fake.lock
EOF
chmod +x "$w/bin/fakepm"
cat > "$w/web/dev.sh" <<'EOF'
echo "started in $PWD with $* TEQ=$TEQ" >> "$DEV_LOG"
[ -n "$DEV_EXIT" ] && exit "$DEV_EXIT"
if [ -n "$DEV_STUBBORN" ]; then
  trap '' TERM
elif [ -n "$DEV_SLOW_INT" ]; then
  trap 'sleep 1; echo cleaned >> "$DEV_LOG"; exit 0' INT
else
  trap 'echo ended >> "$DEV_LOG"; exit 0' TERM
fi
sleep 120 &
echo $! > "$DEV_LOG.sleep"
wait
EOF
# The web export; `$1` the compiler's version, `$2` a key of web's description, `$3` one of side's,
# `$4` web's `release` (false when not given), WEB_JAR_SIZE and SIDE_JAR_SIZE the pinned sizes of a
# jar each project's classpath names (1 when not given; no Scala.js library, so never resolved).
# web's production sources are web/prod.
web_export() {
  python3 - "$w" "$1" "$2" "$3" "${4:-false}" "${WEB_JAR_SIZE:-1}" "${SIDE_JAR_SIZE:-1}" <<'PY'
import hashlib, sys
import importlib.util, os
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
w, version, web_key, side_key, release, web_jar, side_jar = sys.argv[1:]
gen = "target/teq/web/compile/src_managed"
flags = {"ignoredScalacOptions": [], "kindProjector": False, "maxInlines": 80, "strictEquality": False, "werror": False}
def description(p, sources, key):
    production = ["web/prod"] if p == "web" else []
    return {"cacheableState": [], "excludes": [], "hot": False, "keys": {"k": key}, "macroState": "ordered", "modulePerFile": [], "out": p + "/target/teq/out", "production": {"excludes": [], "sources": production}, "release": p == "web" and release == "true", "sources": sources}
def compile(sources, generators, jar):
    return {"compile": {"classpath": [jar], "flags": flags, "generators": generators, "mainClasses": [], "resources": [], "sources": sources}}
inputs = {f: hashlib.sha256(open(os.path.join(w, f), "rb").read()).hexdigest() for f in ["build.sbt", "project/build.properties"]}
export = {
    "teq": version,
    "format": 1,
    "binaries": {},
    "inputs": {"files": inputs, "sha256": hashlib.sha256("".join(f"{k}\0{v}\n" for k, v in sorted(inputs.items())).encode()).hexdigest()},
    "java": {"outputVersion": 17},
    "projects": {
        "web": {"base": "web", "platform": "js", "scalaVersion": "3.8.4", "description": description("web", ["web/src", gen], web_key),
                "dev": {"command": ["sh", "dev.sh"], "lockfile": "web/fake.lock", "packageManager": "fakepm"},
                "configurations": compile(["web/src", gen], [{"cwd": ".", "inputs": ["labels.txt"], "kind": "command", "outputs": [gen], "run": ["sh", "gen.sh", "labels.txt", gen]}], "x:web-lib:1")},
        "side": {"base": "side", "platform": "js", "scalaVersion": "3.8.4", "description": description("side", ["side/src"], side_key), "configurations": compile(["side/src"], [], "x:side-lib:1")},
    },
    "jars": {"x:web-lib:1": f"maven-central {'0' * 40} {web_jar}", "x:side-lib:1": f"maven-central {'0' * 40} {side_jar}"},
    "repositories": [{"id": "maven-central", "url": "https://repo1.maven.org/maven2/"}],
}
open(os.path.join(w, "teq.lock"), "w", encoding="utf-8").write(lock.canonical(export))
PY
}
web_export 0.1.7-check.1 a a
out=$( (cd "$w" && timeout 30 "$TEQ" run web 2>&1) )
if [ $? = 2 ] && [[ "$out" == *"web is a Scala.js project, which teq dev runs"*"(none has one)"* ]]; then pass "run refuses a Scala.js project, naming dev"; else fail "run of a Scala.js project: $out"; fi
export FAKEPM_LOG=$work/fakepm.log DEV_LOG=$work/dev.log
out=$( (cd "$w" && timeout 60 "$TEQ" build web -o "$work/web.js" 2>&1) )
if [ $? = 0 ] && [ "$(timeout 20 node "$work/web.js")" = "hello one" ]; then pass "build: one build of a Scala.js project, its generator run first"; else fail "build: $out"; fi
out=$( (cd "$b" && timeout 60 "$TEQ" build app 2>&1) )
if [ $? = 2 ] && [[ "$out" == *"build is a Scala.js project's; app is a JVM project"* ]]; then pass "build refuses a JVM project"; else fail "build of a JVM project: $out"; fi
mkdir -p "$w/web/prod"
printf 'object Bad:\n  val x: Int = "no"\n' > "$w/web/prod/Bad.scala"
web_export 0.1.7-check.1 a a true
out=$( (cd "$w" && timeout 60 "$TEQ" build web -o "$work/web-release.js" 2>&1) )
code=$?
web_export 0.1.7-check.1 a a
(cd "$w" && timeout 60 "$TEQ" build web -o "$work/web-dev.js" > /dev/null 2>&1)
code2=$?
rm -rf "$w/web/prod"
if [ $code != 0 ] && [[ "$out" == *"web/prod/Bad.scala"* ]] && [ $code2 = 0 ]; then pass "build: a description that sets release is the production build, its sources included, whatever output the options name"; else fail "build of a release description ($code, $code2): $out"; fi

lines() { if [ -f "$1" ]; then grep -c "${2:-.}" "$1"; else echo 0; fi; }
until_true() { for _ in $(seq 60); do eval "$1" && return 0; sleep 0.2; done; return 1; }
dev_pid=
start_dev() {
  (cd "$w" && PATH="$w/bin:$PATH" exec "$TEQ" dev web "$@") > "$work/dev.out" 2>&1 < /dev/null &
  dev_pid=$!
}
# A process that has ended or is a zombie, which kill -0 would still find.
over() { local s; s=$(ps -o stat= -p "$1" 2> /dev/null); [ -z "$s" ] || [[ "$s" == Z* ]]; }
ended() { over "$dev_pid"; }
sleep_gone() { [ ! -f "$DEV_LOG.sleep" ] || over "$(cat "$DEV_LOG.sleep")"; }
canonical_teq=$(python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$TEQ")
start_dev -- --flag
if until_true '[ "$(lines "$DEV_LOG" started)" = 1 ]' && grep -q "started in $w/web with --flag TEQ=$canonical_teq" "$DEV_LOG" && [ "$(lines "$FAKEPM_LOG")" = 1 ] && grep -q "^$w/web install$" "$FAKEPM_LOG"; then
  pass "dev: the install in the package's directory, then the dev command there with the args after -- and TEQ naming the binary"
else
  fail "dev's start: $(cat "$work/dev.out" "$DEV_LOG" "$FAKEPM_LOG" 2> /dev/null)"
fi
echo two > "$w/labels.txt"
if until_true 'grep -q "\"two\"" "$w/target/teq/web/compile/src_managed/web/Labels.scala"' && [ "$(lines "$DEV_LOG" started)" = 1 ]; then pass "dev: a generator's input changed runs it again, the dev command left running"; else fail "dev's generator: $(cat "$w/target/teq/web/compile/src_managed/web/Labels.scala")"; fi
web_export 0.1.7-check.1 a b
sleep 2.5
if [ "$(lines "$DEV_LOG" started)" = 1 ]; then pass "dev: a change of another project's block leaves the dev command running"; else fail "dev restarted for side: $(cat "$work/dev.out")"; fi
web_export 0.1.7-check.1 b b
if until_true '[ "$(lines "$DEV_LOG" started)" = 2 ]' && [ "$(lines "$DEV_LOG" ended)" = 1 ] && [ "$(lines "$FAKEPM_LOG")" = 1 ] && grep -q "changed what web reads: restarting sh dev.sh" "$work/dev.out"; then
  pass "dev: a change of the project's block restarts the dev command, no install"
else
  fail "dev's restart: $(cat "$work/dev.out")"
fi
echo 'lock 2' > "$w/web/fake.lock"
if until_true '[ "$(lines "$DEV_LOG" started)" = 3 ]' && [ "$(lines "$FAKEPM_LOG")" = 2 ]; then pass "dev: a changed lockfile is installed and the dev command restarted"; else fail "dev's lockfile: $(cat "$work/dev.out" "$FAKEPM_LOG")"; fi
web_export 0.1.7-check.9 b b
until_true ended
wait "$dev_pid"
code=$?
if [ $code = 75 ] && [ "$(lines "$DEV_LOG" ended)" = 3 ] && sleep_gone && grep -q "pins another compiler now" "$work/dev.out"; then pass "dev: another compiler pinned ends the loop with code 75, the dev command's group with it"; else fail "dev's end on a pin ($code): $(cat "$work/dev.out")"; fi
start_dev
until_true '[ "$(lines "$DEV_LOG" started)" = 4 ]'
kill -INT "$dev_pid"
until_true ended
wait "$dev_pid"
code=$?
if [ $code = 130 ] && [ "$(lines "$FAKEPM_LOG")" = 2 ] && sleep_gone; then pass "dev: SIGINT ends the loop with code 130 and the dev command's group; no install when the lockfile is the one installed"; else fail "dev's SIGINT ($code, $(lines "$FAKEPM_LOG") installs): $(cat "$work/dev.out")"; fi
# Another loop over the same package installs a new lockfile: its record first, then the file.
start_dev
until_true '[ "$(lines "$DEV_LOG" started)" = 5 ]'
printf '%s\n' "$(printf 'lock 3\n' | shasum -a 256 | cut -d' ' -f1)" > "$w/target/teq/dev/web/fake.lock.sha256"
echo 'lock 3' > "$w/web/fake.lock"
if until_true '[ "$(lines "$DEV_LOG" started)" = 6 ]' && [ "$(lines "$FAKEPM_LOG")" = 2 ]; then pass "dev: a lockfile another loop installed restarts the dev command, with no install of its own"; else fail "dev after another loop's install ($(lines "$FAKEPM_LOG") installs): $(cat "$work/dev.out")"; fi
kill -INT "$dev_pid"
until_true ended
wait "$dev_pid"
DEV_STUBBORN=1 start_dev
until_true '[ "$(lines "$DEV_LOG" started)" = 7 ]'
kill -TERM "$dev_pid"
until_true ended
wait "$dev_pid"
code=$?
if [ $code = 143 ] && sleep_gone; then pass "dev: SIGTERM ends the loop with 143 when the dev command ignores it, its group killed after the bound"; else fail "dev's SIGTERM to a command that ignores it ($code): $(cat "$work/dev.out")"; fi
DEV_SLOW_INT=1 start_dev
until_true '[ "$(lines "$DEV_LOG" started)" = 8 ]'
kill -INT "$dev_pid"
until_true ended
wait "$dev_pid"
code=$?
if [ $code = 130 ] && [ "$(lines "$DEV_LOG" cleaned)" = 1 ] && sleep_gone; then pass "dev: SIGINT passed on leaves the dev command its cleanup, with no SIGTERM after it"; else fail "dev's SIGINT to a command that cleans up ($code, $(lines "$DEV_LOG" cleaned) cleanups): $(cat "$work/dev.out")"; fi
# One write of the export that pins another compiler and drops the project; then one that drops it alone.
start_dev
until_true '[ "$(lines "$DEV_LOG" started)" = 9 ]'
edit_lock "$w/teq.lock" 'e["teq"] = "0.1.7-check.7"; del e["projects"]["web"]'
until_true ended
wait "$dev_pid"
code=$?
web_export 0.1.7-check.9 b b
start_dev
until_true '[ "$(lines "$DEV_LOG" started)" = 10 ]'
edit_lock "$w/teq.lock" 'del e["projects"]["web"]["dev"]'
until_true ended
wait "$dev_pid"
code2=$?
web_export 0.1.7-check.9 b b
if [ $code = 75 ] && [ $code2 = 2 ] && sleep_gone && grep -q "web has no dev loop" "$work/dev.out"; then pass "dev: a pin changed with the project dropped ends the loop with 75; the project's dev loop dropped ends it with 2"; else fail "dev's export without the project ($code, $code2): $(cat "$work/dev.out")"; fi
DEV_EXIT=3 start_dev
until_true ended
wait "$dev_pid"
code=$?
if [ $code = 3 ]; then pass "dev: a dev command that ends ends the loop with its code"; else fail "dev's own end ($code): $(cat "$work/dev.out")"; fi
# The jar table: a record only side's classpath names re-pinned leaves the dev command running; one
# web's names restarts it.
n=$(lines "$DEV_LOG" started)
start_dev
until_true '[ "$(lines "$DEV_LOG" started)" = $((n + 1)) ]'
SIDE_JAR_SIZE=2 web_export 0.1.7-check.9 b b
sleep 2.5
if [ "$(lines "$DEV_LOG" started)" = $((n + 1)) ]; then pass "dev: a jar re-pinned that another project's classpath names leaves the dev command running"; else fail "dev restarted for side's jar: $(cat "$work/dev.out")"; fi
SIDE_JAR_SIZE=2 WEB_JAR_SIZE=2 web_export 0.1.7-check.9 b b
if until_true '[ "$(lines "$DEV_LOG" started)" = $((n + 2)) ]' && grep -q "changed what web reads: restarting sh dev.sh" "$work/dev.out"; then
  pass "dev: a jar re-pinned under the key web's classpath names restarts the dev command"
else
  fail "dev's restart on web's jar: $(cat "$work/dev.out")"
fi
kill -INT "$dev_pid"
until_true ended
wait "$dev_pid"
web_export 0.1.7-check.9 b b
out=$( (cd "$w" && timeout 20 "$TEQ" dev side 2>&1) )
if [ $? = 2 ] && [[ "$out" == *"side has no dev loop"* ]]; then pass "dev refuses a project without a dev block"; else fail "dev without a dev block: $out"; fi


# An export under the root's target/teq/ (a build without the native driver), found from below the
# root, the root the build's: a lock recording a generator sbt alone runs (kind sbt) of `gen`, whose
# compile is refused naming it, of `uses`'s too, whose closure holds gen's; `other` compiles; a
# compile of every project compiles other and names gen and uses left out, exiting 2, as it does
# when every project is left out. `tested` has a Test generator sbt runs: its compile runs (the
# resident types its compile configuration), its test is refused; `kit`'s Test generator refuses
# the compile of `withkit`, whose compile classpath holds kit's test products (compile->test).
r=$work/r
mkdir -p "$r/gen/src/gen" "$r/uses/src/uses" "$r/other/src/other" "$r/tested/src/tested" "$r/tested/test/tested" "$r/kit/test/kit" "$r/withkit/src/withkit" "$r/target/teq" "$r/project"
printf 'package gen\n\nobject Gen:\n  val n: Int = 1\n' > "$r/gen/src/gen/Gen.scala"
printf 'package uses\n\nobject Uses:\n  val n: Int = gen.Gen.n\n' > "$r/uses/src/uses/Uses.scala"
printf 'package other\n\nobject Other:\n  val n: Int = 2\n' > "$r/other/src/other/Other.scala"
printf 'package tested\n\nobject Tested:\n  val n: Int = 3\n' > "$r/tested/src/tested/Tested.scala"
# Its test sources name what the Test generator writes, which is not there: typed, they fail.
printf 'package tested\n\nobject TestedTest:\n  val n: Int = Generated.n\n' > "$r/tested/test/tested/TestedTest.scala"
printf 'package kit\n\nobject Kit:\n  val n: Int = 4\n' > "$r/kit/test/kit/Kit.scala"
printf 'package withkit\n\nobject WithKit:\n  val n: Int = kit.Kit.n\n' > "$r/withkit/src/withkit/WithKit.scala"
echo 'lazy val gen = project' > "$r/build.sbt"
echo 'sbt.version=2.0.8' > "$r/project/build.properties"
python3 - "$r" "$lib" "$lib3" <<'PY'
import hashlib, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
r, lib, lib3 = sys.argv[1:]
m2 = lib[: lib.index("/maven2/") + len("/maven2/")]
def artifact(path):
    data = open(path, "rb").read()
    parts = path[len(m2):].split("/")
    return ":".join([".".join(parts[:-3]), parts[-3], parts[-2]]), f"maven-central {hashlib.sha1(data).hexdigest()} {len(data)}"
table = dict([artifact(lib3), artifact(lib)])
flags = {"ignoredScalacOptions": [], "kindProjector": False, "strictEquality": False, "werror": False}
by_sbt = [{"kind": "sbt", "task": "an unnamed task"}]
def project(name, generators=(), depends=(), test_generators=None, test_of=()):
    products = [{"configuration": "compile", "project": d} for d in depends] + [{"configuration": "test", "project": d} for d in test_of]
    configurations = {"compile": {"classpath": products + list(table), "flags": flags, "generators": list(generators), "mainClasses": [], "resources": [], "sources": [name + "/src"] + ([f"target/out/jvm/scala-3.8.4/{name}/src_managed/main"] if generators else [])}}
    if test_generators is not None:
        configurations["test"] = {"classpath": [{"configuration": "compile", "project": name}] + list(table), "flags": flags, "frameworks": [], "generators": test_generators, "resources": [], "sources": [name + "/test"] + ([f"target/out/jvm/scala-3.8.4/{name}/src_managed/test"] if test_generators else [])}
    return {"base": name, "platform": "jvm", "scalaVersion": "3.8.4", "configurations": configurations}
inputs = {f: hashlib.sha256(open(os.path.join(r, f), "rb").read()).hexdigest() for f in ["build.sbt", "project/build.properties"]}
digest = hashlib.sha256("".join(f"{f}\0{d}\n" for f, d in sorted(inputs.items())).encode()).hexdigest()
export = {"teq": "0.1.7-check.1", "format": 1, "binaries": {}, "inputs": {"files": inputs, "sha256": digest}, "java": {"outputVersion": 17},
          "repositories": [{"id": "maven-central", "url": "https://repo1.maven.org/maven2/"}], "jars": table,
          "projects": {"gen": project("gen", by_sbt), "uses": project("uses", depends=["gen"]), "other": project("other"),
                       "tested": project("tested", test_generators=by_sbt), "kit": project("kit", test_generators=by_sbt), "withkit": project("withkit", test_of=["kit"])}}
open(os.path.join(r, "target/teq/teq.lock"), "w", encoding="utf-8").write(lock.canonical(export))
# Every project left out: gen and uses alone.
export["projects"] = {k: v for k, v in export["projects"].items() if k in ("gen", "uses")}
open(os.path.join(r, "target/teq/blocked.lock"), "w", encoding="utf-8").write(lock.canonical(export))
# A project of jars alone, with no compile configuration: what compile and run say where there is nothing to compile.
export["projects"] = {"jars": {"base": "jars", "platform": "jvm", "scalaVersion": "3.8.4",
                               "configurations": {"runtime": {"classpath": list(table), "resources": [], "sources": []}},
                               "run": {"aliases": {}, "baseDirectory": ".", "envVars": {}, "javaOptions": []}}}
open(os.path.join(r, "target/teq/jars.lock"), "w", encoding="utf-8").write(lock.canonical(export))
PY
generated="gen/compile has the source generator an unnamed task, which sbt runs and teq cannot: make it a TeqCommand of Compile / teqGenerators, or build gen with sbt"
out=$(cd "$r/other/src" && timeout 120 "$TEQ" compile gen uses 2>&1)
code=$?
if [ $code = 2 ] && [ "$out" = "teq: cannot compile gen uses, which need what sbt alone runs:
  $generated" ]; then pass "target/teq: a project whose closure holds a generator sbt alone runs is refused, found from below the root, every reason once"; else fail "target/teq, the refused compile ($code): $out"; fi
out=$(cd "$r/other/src" && timeout 120 "$TEQ" compile other 2>&1)
if [ $? = 0 ] && [[ "$(untold <<< "$out")" == "other: compiled main, "*" written, in "* ]] && [ -f "$r/target/teq/other/compile/classes/other/Other.class" ]; then pass "target/teq: the other project compiles, its classes under the build's root"; else fail "target/teq, other's compile: $out"; fi
out=$(cd "$r" && timeout 120 "$TEQ" compile --diagnostics "$work/left.records" 2>&1)
code=$?
if [ $code = 2 ] && [ "$(grep -c '"severity":"left-out"' "$work/left.records")" = 3 ] && grep -q '^{"severity":"left-out","project":"gen","shown":"teq: compile left out gen, ' "$work/left.records" && [[ "$out" == *"tested: compiled main, "* ]] && [[ "$out" != *"gen: "* ]] && [[ "$out" == *"teq compile: "*" projects in "* ]] && [[ "$out" == *"teq: compile left out gen, which needs what sbt alone runs:
  $generated"* ]] && [[ "$out" == *"teq: compile left out uses, which needs"* ]] && [[ "$out" == *"teq: compile left out withkit, which needs"* ]]; then
  pass "target/teq: a compile of every project compiles the others and names the refused ones left out after, each with its record, exiting 2"
else
  fail "target/teq, the compile of every project ($code): $out"
fi
out=$(cd "$r" && timeout 120 "$TEQ" compile tested 2>&1)
code=$?
test_out=$(cd "$r" && timeout 120 "$TEQ" test tested 2>&1)
test_code=$?
if [ $code = 0 ] && [[ "$(untold <<< "$out")" == "tested: "* ]] && [ $test_code = 2 ] && [ "$test_out" = "teq: cannot test tested, which needs what sbt alone runs:
  tested/test has the source generator an unnamed task, which sbt runs and teq cannot: build tested with sbt" ]; then
  pass "target/teq: a Test generator sbt runs leaves the compile running, typed without the test configuration, and refuses the test"
else
  fail "target/teq, the Test generator: compile ($code) $out; test ($test_code) $test_out"
fi
out=$(cd "$r" && timeout 120 "$TEQ" compile withkit 2>&1)
if [ $? = 2 ] && [[ "$out" == *"kit/test has the source generator an unnamed task, which sbt runs and teq cannot: build kit with sbt"* ]]; then
  pass "target/teq: a compile whose classpath holds a test configuration with a generator sbt runs is refused (compile->test)"
else
  fail "target/teq, compile->test: $out"
fi
out=$(cd "$r" && timeout 120 "$TEQ" --export target/teq/blocked.lock compile 2>&1)
if [ $? = 2 ] && [[ "$out" == *"teq: nothing to compile"* ]] && [[ "$out" == *"teq: compile left out gen"* ]] && [[ "$out" == *"teq: compile left out uses"* ]]; then
  pass "target/teq: a compile of every project with every one left out compiles nothing and exits 2"
else
  fail "target/teq, every project left out: $out"
fi
# That line is a result of the verb: compile's on stdout, a run's on stderr with the rest of what it says of its build.
# The daemon of the export before is stopped first: a daemon of its own answers under this one.
(cd "$r" && timeout 30 "$TEQ" --export target/teq/blocked.lock stop > /dev/null 2>&1)
out=$(cd "$r" && timeout 120 "$TEQ" --export target/teq/jars.lock compile jars 2> "$work/nothing.err")
out2=$(cd "$r" && timeout 120 "$TEQ" --export target/teq/jars.lock run jars jars.Main 2> "$work/nothing2.err")
code2=$?
(cd "$r" && timeout 30 "$TEQ" --export target/teq/jars.lock stop > /dev/null 2>&1)
if [ "$out" = "teq: nothing to compile" ] && [ ! -s "$work/nothing.err" ] && [ -z "$out2" ] && [ $code2 = 2 ] && [ "$(head -1 "$work/nothing2.err")" = "teq: nothing to compile" ]; then
  pass "target/teq: a project with no compile configuration: nothing to compile is said on stdout by compile and on stderr by run"
else
  fail "target/teq, nothing to compile by stream: $out // $(cat "$work/nothing.err") // run ($code2): $out2 // $(cat "$work/nothing2.err")"
fi
(cd "$r" && timeout 30 "$TEQ" stop > /dev/null 2>&1)

# A Mill build's export at its root (`exporter: mill`, mill-teq's): its inputs are the build's scripts as
# Mill finds them (build.mill, each package.mill and the .mill files beside them, mill-build/, the
# launcher's files) and the inputs it declares, so that an edited package, a package added and a
# declared input removed each read as stale, naming the command that exports a Mill build again, and
# --strict refuses; a generator of the build's own (kind mill) refuses the verbs that type it, naming
# mill and the overlay, while a project without one compiles.
mb=$work/mill
mkdir -p "$mb/core/src/core" "$mb/tags/src/tags" "$mb/out/core" "$mb/notes"
printf 'package core\n\nobject Core:\n  val n: Int = 1\n' > "$mb/core/src/core/Core.scala"
printf 'package tags\n\nobject Tags:\n  val n: Int = Html.n\n' > "$mb/tags/src/tags/Tags.scala"
printf '//| mill-version: 1.0.6\nimport mill.*, scalalib.*\n' > "$mb/build.mill"
printf 'package build.core\nobject `package` extends mill.scalalib.ScalaModule\n' > "$mb/core/package.mill"
printf 'object Versions\n' > "$mb/core/Versions.mill"
printf 'package build.out\n' > "$mb/out/core/package.mill"
printf '1.0.6\n' > "$mb/.mill-version"
printf '0.14.0\n' > "$mb/.tyrian-version"
# core's suite (core/test, Mill's test module folded into core's test configuration) checks what Mill's
# own run of it gives: a working directory of its own, empty at each run (the sandbox); the resource
# directories in MILL_TEST_RESOURCE_DIR and the build's root in MILL_WORKSPACE_ROOT, absolute; and a
# jar of its run classpath alone (runonly.jar, a resource) present at run time. va compiles against vb
# (Mill's compileModuleDeps), vc against va alone; web is a Scala.js project with suites.
mkdir -p "$mb/core/test/src/core" "$mb/core/test/resources" "$mb/lib" "$mb/vb/src/vb" "$mb/va/src/va" "$mb/vc/src/vc" "$mb/web/src/web"
cat > "$mb/core/test/src/core/SandboxSuite.scala" <<'SCALA'
package core

import java.nio.file.{Files, Paths}

class SandboxSuite extends munit.FunSuite:
  test("a sandbox of its own, empty, Mill's variables, the run classpath") {
    val cwd = Paths.get("").toAbsolutePath
    assert(cwd.endsWith(Paths.get("target/teq/core/test/sandbox")), cwd.toString)
    assertEquals(Files.list(cwd).count(), 0L)
    Files.writeString(cwd.resolve("left-by-the-run.txt"), "x")
    assertEquals(sys.env("MILL_TEST_RESOURCE_DIR"), sys.env("MILL_WORKSPACE_ROOT") + "/core/test/resources")
    assert(getClass.getResource("/runonly.txt") != null)
    assertEquals(Core.n, 1)
  }
SCALA
python3 -c 'import sys, zipfile; z = zipfile.ZipFile(sys.argv[1], "w"); z.writestr("runonly.txt", "run time alone\n"); z.close()' "$mb/lib/runonly.jar"
printf 'package vb\n\nobject B:\n  val n: Int = 1\n' > "$mb/vb/src/vb/B.scala"
printf 'package va\n\nobject A:\n  val n: Int = vb.B.n\n' > "$mb/va/src/va/A.scala"
printf 'package vc\n\nobject C:\n  val n: Int = va.A.n\n' > "$mb/vc/src/vc/C.scala"
printf 'package web\n\nobject Web:\n  val n: Int = 1\n' > "$mb/web/src/web/Web.scala"
mkdir -p "$mb/leak/src/leak" "$mb/leak/test/src/leak"
printf 'package leak\n\nobject Leak:\n  val suite: Class[?] = classOf[munit.FunSuite]\n' > "$mb/leak/src/leak/Leak.scala"
printf 'package leak\n\nclass LeakSuite extends munit.FunSuite:\n  test("seen")(assert(Leak.suite != null))\n' > "$mb/leak/test/src/leak/LeakSuite.scala"
python3 - "$mb" "$lib" "$lib3" "$PWD/integrations/sbt/example/teq.lock" <<'PY'
import hashlib, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
mb, lib, lib3, fixture = sys.argv[1:]
m2 = lib[: lib.index("/maven2/") + len("/maven2/")]
def artifact(path):
    data = open(path, "rb").read()
    parts = path[len(m2):].split("/")
    return ":".join([".".join(parts[:-3]), parts[-3], parts[-2]]), f"maven-central {hashlib.sha1(data).hexdigest()} {len(data)}"
table = dict([artifact(lib3), artifact(lib)])
jars = list(table)
example = lock.parse(open(fixture, encoding="utf-8").read())
munit = [e for e in example["projects"]["jvmapp"]["configurations"]["test"]["classpath"] if isinstance(e, str) and e not in table]
table.update({key: example["jars"][key] for key in munit})
flags = {"ignoredScalacOptions": [], "kindProjector": False, "strictEquality": False, "werror": False}
product = lambda p: {"configuration": "compile", "project": p}
def project(name, generators=(), depends=(), platform="jvm"):
    sources = [name + "/src"] + ([f"out/{name}/generatedSources.dest"] if generators else [])
    return {"base": name, "platform": platform, "scalaVersion": "3.8.4", "configurations": {"compile": {"classpath": [product(d) for d in depends] + jars, "flags": flags, "generators": list(generators), "mainClasses": [], "resources": [], "sources": sources, "transitive": False}}}
core = project("core")
# core's own class path names munit, so that its test configuration adds nothing core's sources would see
# typed inside it; leak's does not, its test's adding munit (Mill's test module's mvnDeps).
core["configurations"]["compile"]["classpath"] += munit
leak = project("leak")
leak["configurations"]["test"] = {"classpath": [product("leak")] + jars + munit, "flags": flags, "resources": [], "sources": ["leak/test/src"], "transitive": False,
    "baseDirectory": ".", "envVars": {}, "exclude": [], "fork": True, "javaOptions": [], "frameworks": [{"arguments": [], "class": "munit.Framework"}]}
core["configurations"]["test"] = {"classpath": [product("core")] + jars + munit, "runtimeClasspath": [product("core")] + jars + munit + [{"file": "lib/runonly.jar"}],
    "flags": flags, "resources": ["core/test/resources"], "sources": ["core/test/src"], "transitive": False, "baseDirectory": ".", "envVars": {}, "exclude": [], "fork": True, "javaOptions": [],
    "envPaths": {"MILL_TEST_RESOURCE_DIR": ["core/test/resources"], "MILL_WORKSPACE_ROOT": ["."]}, "sandbox": True, "frameworks": [{"arguments": [], "class": "munit.Framework"}]}
web = project("web", platform="js")
web["configurations"]["test"] = {"classpath": [product("web")] + jars, "flags": flags, "resources": [], "sources": ["web/test/src"], "transitive": False, "baseDirectory": ".", "envVars": {}, "exclude": [],
    "fork": True, "javaOptions": [], "frameworks": [{"arguments": [], "class": "utest.runner.Framework"}], "moduleKind": "CommonJSModule", "jsEnv": {"args": [], "env": {}, "kind": "jsdom"}}
files = [".mill-version", ".tyrian-version", "build.mill", "core/Versions.mill", "core/package.mill"]
inputs = {f: hashlib.sha256(open(os.path.join(mb, f), "rb").read()).hexdigest() for f in files}
digest = hashlib.sha256("".join(f"{f}\0{d}\n" for f, d in sorted(inputs.items())).encode()).hexdigest()
export = {"teq": "0.1.7-check.1", "format": 1, "binaries": {}, "exporter": "mill", "inputs": {"declared": [".tyrian-version"], "files": inputs, "sha256": digest},
          "java": {"outputVersion": 17}, "repositories": [{"id": "maven-central", "url": "https://repo1.maven.org/maven2/"}], "jars": table,
          "projects": {"core": core, "leak": leak, "tags": project("tags", [{"kind": "mill", "task": "tags.generatedSources"}]), "vb": project("vb"), "va": project("va", depends=["vb"]), "vc": project("vc", depends=["va"]), "web": web}}
open(os.path.join(mb, "teq.lock"), "w", encoding="utf-8").write(lock.canonical(export))
PY
mill_command="mill --import mvn:build.teq::mill-teq::$(cat integrations/mill/plugin-version.txt) dev.teq.mill.Teq/teqExportAll"
out=$(cd "$mb" && timeout 120 "$TEQ" --strict compile core 2>&1)
if [ $? = 0 ] && [[ "$(untold <<< "$out")" == "core: compiled main, "* ]] && [[ "$out" != *"written before"* ]]; then pass "mill: an unchanged Mill build's export is current, --strict compiling"; else fail "mill, the current export: $out"; fi
cp "$mb/core/package.mill" "$work/package.mill.saved"
printf '// edited\n' >> "$mb/core/package.mill"
out=$(cd "$mb" && timeout 120 "$TEQ" compile core 2>&1)
code=$?
strict=$(cd "$mb" && timeout 120 "$TEQ" --strict compile core 2>&1)
if [ $code = 0 ] && [[ "$out" == *"warning: teq.lock was written before core/package.mill changed; run $mill_command and commit the file"* ]] && [[ "$strict" == *"refusing a stale export: teq.lock was written before core/package.mill changed"* ]]; then
  pass "mill: an edited package.mill is stale, naming Mill's export, --strict refusing"
else
  fail "mill, the edited package: ($code) $out; strict: $strict"
fi
cp "$work/package.mill.saved" "$mb/core/package.mill"
mkdir -p "$mb/web" && printf 'package build.web\n' > "$mb/web/package.mill"
mkdir -p "$mb/notes/deep" && printf 'package build.notes.deep\n' > "$mb/notes/deep/package.mill"
rm "$mb/.tyrian-version"
out=$(cd "$mb" && timeout 120 "$TEQ" --strict compile core 2>&1)
if [ $? = 2 ] && [[ "$out" == *"teq.lock was written before web/package.mill added, .tyrian-version removed; run $mill_command"* ]]; then
  pass "mill: a package added and a declared input removed are stale, a package.mill below a directory without one (Mill's walk never reaches it) and out/'s not inputs"
else
  fail "mill, the added and removed inputs: $out"
fi
rm -r "$mb/web"
printf '0.14.0\n' > "$mb/.tyrian-version"
out=$(cd "$mb" && timeout 120 "$TEQ" --strict compile tags 2>&1)
if [ $? = 2 ] && [ "$out" = "teq: cannot compile tags, which needs what mill alone runs:
  tags/compile has the source generator tags.generatedSources, which mill runs and teq cannot: declare a command that writes its sources for tags in teq.mill.json, or build tags with mill" ]; then
  pass "mill: a generator of the build's own (kind mill) refuses the compile, naming mill and the overlay"
else
  fail "mill, the generator's refusal: $out"
fi
out=$(cd "$mb" && timeout 120 "$TEQ" compile vc 2>&1)
code=$?
va=$(cd "$mb" && timeout 120 "$TEQ" compile va 2>&1)
if [ $code = 2 ] && [ "$out" = "teq: cannot compile vc, which needs what mill alone runs:
  vc/compile does not see vb/compile, which va/compile builds on: teq types vc/compile as one program with every configuration it builds on, where vb/compile would be seen; compile vc with mill" ] && [[ "$(untold <<< "$va")" == "va: compiled main, "* ]]; then
  pass "mill: a prerequisite out of a configuration's sight (compileModuleDeps, not transitive) refuses its compile, the one that sees it compiling"
else
  fail "mill, the visibility: ($code) $out; va: $va"
fi
out=$(cd "$mb" && timeout 120 "$TEQ" compile leak 2>&1)
code=$?
test_out=$(cd "$mb" && timeout 120 "$TEQ" test leak 2>&1)
test_code=$?
if [ $code = 1 ] && [[ "$out" == *"leak/src/leak/Leak.scala:4:33: error: type FunSuite not found"* ]] && [[ "$out" == *"leak: 2 errors"* ]] && [ $test_code = 0 ] &&
  [[ "$test_out" == *"leak: 1 suite, 1 passed, 0 failed"* ]]; then
  pass "mill: a module's compile is typed alone, never inside its test's resident (whose class path adds munit), and its test, typed there, sees munit as an sbt configuration sees its dependent's union"
else
  fail "mill, a compile typed inside its test: compile ($code) $out; test ($test_code) $test_out"
fi
out=$(cd "$mb" && timeout 300 "$TEQ" test 2>&1)
code=$?
again=$(cd "$mb" && timeout 300 "$TEQ" test core 2>&1)
again_code=$?
if [ $code = 2 ] && [[ "$out" == *"core: 1 suite, 1 passed, 0 failed"* ]] && [[ "$out" == *"leak: 1 suite, 1 passed, 0 failed"* ]] && [[ "$out" == *"teq: test left out web, which needs what mill alone runs:"*"web: its suites run under jsdom, and the build's root holds no lockfile of npm, yarn or pnpm that installs jsdom"* ]] &&
  [ $again_code = 0 ] && [[ "$again" == *"core: 1 suite, 1 passed, 0 failed"* ]] && [ -f "$mb/target/teq/core/test/sandbox/left-by-the-run.txt" ]; then
  pass "mill: the suites run in a sandbox emptied for each run, with Mill's variables and the run classpath; a Scala.js project whose jsdom no lockfile installs named left out, the run exiting 2"
else
  fail "mill, the test run: ($code) $out; again ($again_code): $again"
fi
(cd "$mb" && timeout 30 "$TEQ" stop > /dev/null 2>&1)

# A Scala.js project's suites (tests/scalajs-test, whose run under sbt-scalajs tests/scalajs-oracle.scala records)
# over an export of the fixture's projects, their jars the coursier cache's: `suites` (munit, ScalaTest, utest and
# zio-test under node, no module, an excluded suite, a framework's argument; `suites120` the same under sbt-scalajs
# 1.20.1's tuple, munit 1.2.1 without zio-test), `dom` (ScalaTest under jsdom, installed from the fixture's lockfile), `esm` (an ES module
# importing node's `path`) and `cjs` (CommonJS, node's argument and a variable). Each run's events (`--events`) are
# the oracle's, `--list` its suites; a pattern, `--changed` after an edit, a configuration with frameworks and no
# suite, a node that ends in the middle of a run, a framework the link does not hold, jsdom under an ES module
# (refused) and `test` over every project.
js=$work/js
mkdir -p "$js"
(cd tests/scalajs-test && tar cf - --exclude=node_modules --exclude=target --exclude='oracle-*' .) | (cd "$js" && tar xf -)
mkdir -p "$js/none/src/test/scala/fixture" "$js/early/src/test/scala/fixture" "$js/removal/src/test/scala/fixture"
# `removal`: a suite whose given comes from a file of its own, which a later step deletes, the companion's
# fallback taking its place; a suite whose inline call's summonFrom finds a given of a file of its own,
# which a later step deletes, the case naming no binder (scalac binds it, which its dependencies name);
# and a suite that depends on nothing of them.
cat > "$js/removal/src/test/scala/fixture/Greeting.scala" <<'EOF'
package fixture

trait Greeting:
  def text: String

object Greeting:
  given fallback: Greeting with
    def text = "fallback"
EOF
cat > "$js/removal/src/test/scala/fixture/Preferred.scala" <<'EOF'
package fixture

given preferred: Greeting with
  def text = "preferred"
EOF
cat > "$js/removal/src/test/scala/fixture/GreetingSuite.scala" <<'EOF'
package fixture

class GreetingSuite extends munit.FunSuite:
  test("greets") { assertEquals(summon[Greeting].text, "preferred") }
EOF
cat > "$js/removal/src/test/scala/fixture/Logic.scala" <<'EOF'
package fixture

import scala.compiletime.summonFrom

trait Marker

inline def selected: Int = summonFrom {
  case _: Marker => 1
  case _ => 2
}
EOF
printf 'package fixture\n\ngiven marker: Marker = new Marker {}\n' > "$js/removal/src/test/scala/fixture/Marked.scala"
cat > "$js/removal/src/test/scala/fixture/SelectedSuite.scala" <<'EOF'
package fixture

class SelectedSuite extends munit.FunSuite:
  test("selected") { assertEquals(selected, 1) }
EOF
cat > "$js/removal/src/test/scala/fixture/OtherSuite.scala" <<'EOF'
package fixture

class OtherSuite extends munit.FunSuite:
  test("other") { assertEquals(1 + 1, 2) }
EOF
printf 'package fixture\n\nobject NotASuite:\n  val x = 1\n' > "$js/none/src/test/scala/fixture/NotASuite.scala"
mkdir -p "$js/probed/src/test/scala/fixture"
cat > "$js/probed/src/test/scala/fixture/ProbeFramework.scala" <<'EOF'
package fixture

import sbt.testing.*

// munit's framework, its runner printing each call the run makes of it and failing where its argument says: `tasks`
// (its tasks) or `done`.
class ProbeFramework extends Framework:
  private val delegate = new munit.Framework()
  def name(): String = "probe"
  def fingerprints(): Array[Fingerprint] = delegate.fingerprints()
  def slaveRunner(a: Array[String], r: Array[String], l: ClassLoader, send: String => Unit): Runner =
    delegate.slaveRunner(a, r, l, send)
  def runner(a: Array[String], r: Array[String], l: ClassLoader): Runner =
    val mode = if a.length > 0 then a(0) else ""
    println("PROBE CREATE")
    val underlying = delegate.runner(Array.empty[String], r, l)
    new Runner:
      def args: Array[String] = a
      def remoteArgs(): Array[String] = r
      def tasks(defs: Array[TaskDef]): Array[Task] =
        println("PROBE TASKS " + defs.length)
        if mode == "tasks" then throw new IllegalStateException("tasks-error")
        underlying.tasks(defs)
      def done(): String =
        println("PROBE DONE")
        if mode == "done" then throw new IllegalStateException("done-error")
        underlying.done()
      def receiveMessage(msg: String): Option[String] = underlying.receiveMessage(msg)
      def serializeTask(task: Task, serializer: TaskDef => String): String = underlying.serializeTask(task, serializer)
      def deserializeTask(task: String, deserializer: String => TaskDef): Task = underlying.deserializeTask(task, deserializer)
EOF
cat > "$js/probed/src/test/scala/fixture/ProbedSuites.scala" <<'EOF'
package fixture

class AlphaSuite extends munit.FunSuite:
  test("alpha") { assertEquals(1, 1) }

class BetaSuite extends munit.FunSuite:
  test("beta") { assertEquals(2, 2) }
EOF
mkdir -p "$js/grouped/src/test/scala/fixture"
cat > "$js/grouped/src/test/scala/fixture/Grouped.scala" <<'EOF'
package fixture

// One object for the run's suites, which each suite counts on: the groups run ThirdSuite, then FirstSuite, then
// SecondSuite, the names' order reversed.
object Counter:
  var n: Int = 0

class FirstSuite extends munit.FunSuite:
  test("first") { Counter.n += 1; assertEquals(Counter.n, 2) }

class SecondSuite extends munit.FunSuite:
  test("second") { Counter.n += 1; assertEquals(Counter.n, 3) }

class ThirdSuite extends munit.FunSuite:
  test("third") { Counter.n += 1; assertEquals(Counter.n, 1) }
EOF
cat > "$js/early/src/test/scala/fixture/EarlySuite.scala" <<'EOF'
package fixture

import scala.scalajs.js

class EarlySuite extends munit.FunSuite:
  test("ends node") { js.Dynamic.global.process.exit(0) }
EOF
mkdir -p "$js/exits/src/test/scala/fixture"
cat > "$js/exits/src/test/scala/fixture/Exits.scala" <<'EOF'
package fixture

import scala.scalajs.js

class BeforeSuite extends munit.FunSuite:
  test("before") { assertEquals(1, 1) }

class ExitsSuite extends munit.FunSuite:
  test("ends node") { js.Dynamic.global.process.exit(7) }
EOF
python3 - "$js" "$(dirname "$(dirname "$(dirname "$(jar_of munit)")")")" <<'PY'
import hashlib, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
js, m2 = sys.argv[1], sys.argv[2][: sys.argv[2].index("/maven2/") + len("/maven2/")]
munit = ["org.scalameta:munit_sjs1_3:1.3.4", "org.scalameta:munit-diff_sjs1_3:1.3.4"]
munit120 = ["org.scalameta:munit_sjs1_3:1.2.1", "org.scalameta:munit-diff_sjs1_3:1.2.1"]
scalatest = ["org.scalatest:scalatest_sjs1_3:3.2.20", "org.scalatest:scalatest-core_sjs1_3:3.2.20", "org.scalactic:scalactic_sjs1_3:3.2.20",
             "org.scala-lang.modules:scala-xml_sjs1_3:2.1.0", "org.scala-js:scalajs-dom_sjs1_3:2.8.1"] + [
    f"org.scalatest:scalatest-{a}_sjs1_3:3.2.20" for a in ["diagrams", "featurespec", "flatspec", "freespec", "funspec", "funsuite", "matchers-core",
                                                           "mustmatchers", "propspec", "refspec", "shouldmatchers", "wordspec"]]
utest = ["com.lihaoyi:utest_sjs1_3:0.9.1", "com.lihaoyi:sourcecode_sjs1_3:0.4.3-M5"]
zio = [f"dev.zio:{a}_sjs1_3:2.1.26" for a in ["zio", "zio-test", "zio-test-sbt", "zio-streams", "zio-stacktracer", "zio-internal-macros"]] + [
    "dev.zio:izumi-reflect_sjs1_3:3.0.9", "dev.zio:izumi-reflect-thirdparty-boopickle-shaded_sjs1_3:3.0.9", "org.scala-lang.modules:scala-collection-compat_sjs1_3:2.14.0",
    "io.github.cquiroz:scala-java-time_sjs1_3:2.6.0", "io.github.cquiroz:scala-java-time-tzdb_sjs1_3:2.6.0", "io.github.cquiroz:scala-java-locales_sjs1_3:1.5.4",
    "io.github.cquiroz:cldr-api_sjs1_3:4.5.0", "org.scala-js:scala-js-macrotask-executor_sjs1_3:1.1.1"]
table = {}
for key in munit + munit120 + scalatest + utest + zio:
    org, name, version = key.split(":")
    path = f"{m2}{org.replace('.', '/')}/{name}/{version}/{name}-{version}.jar"
    if not os.path.isfile(path):
        sys.exit("missing from the coursier cache: " + path)
    data = open(path, "rb").read()
    table[key] = f"maven-central {hashlib.sha1(data).hexdigest()} {len(data)}"
flags = {"ignoredScalacOptions": [], "kindProjector": False, "maxInlines": 32, "strictEquality": False, "werror": False}
def description(p, sources):
    return {"cacheableState": [], "excludes": [], "hot": False, "keys": {}, "macroState": "ordered", "modulePerFile": [], "out": p + "/target/teq/out", "production": {"excludes": [], "sources": []}, "release": False, "sources": sources}
node = {"kind": "node", "executable": "node", "args": [], "env": {}, "sourceMap": "enableIfAvailable"}
jsdom = {"kind": "jsdom", "executable": "node", "args": [], "env": {}, "packageRoot": ".", "lockfile": "package-lock.json"}
cjs = dict(node, args=["--max-old-space-size=300"], env={"FIXTURE_GREETING": "hello"})
def project(p, tests, jars, frameworks, kind, env, main=(), exclude=(), args=None, groups=None):
    framework = lambda f: {"arguments": (args or {}).get(f, []), "class": f}
    return {"base": p, "platform": "js", "scalaVersion": "3.8.4", "description": description(p, list(main)),
            "configurations": {
                "compile": {"classpath": [], "flags": flags, "generators": [], "mainClasses": [], "resources": [], "sources": list(main)},
                "test": {"classpath": [{"configuration": "compile", "project": p}] + jars, "flags": flags, "resources": [], "sources": tests, "generators": [],
                         "baseDirectory": ".", "envVars": {}, "exclude": list(exclude), "fork": False, "javaOptions": [],
                         "frameworks": [framework(f) for f in frameworks], "moduleKind": kind, "jsEnv": env, **({"groups": groups} if groups else {})}}}
MUNIT, SCALATEST, UTEST, ZIO = "munit.Framework", "org.scalatest.tools.Framework", "utest.runner.Framework", "zio.test.sbt.ZTestFramework"
PROBE = "fixture.ProbeFramework"
projects = {
    "suites": project("suites", ["suites/src/test/scala", "suites/src/test/zio"], munit + scalatest + utest + zio, [MUNIT, SCALATEST, UTEST, ZIO], "NoModule", node,
                      main=["suites/src/main/scala"], exclude=["fixture.MunitExcluded"], args={MUNIT: ["--exclude-tags=Slow"]}),
    "suites120": project("suites120", ["suites/src/test/scala"], munit120 + scalatest + utest, [MUNIT, SCALATEST, UTEST], "NoModule", node,
                         main=["suites/src/main/scala"], exclude=["fixture.MunitExcluded"], args={MUNIT: ["--exclude-tags=Slow"]}),
    "dom": project("dom", ["dom/src/test/scala"], munit + scalatest, [MUNIT, SCALATEST], "NoModule", jsdom),
    "esm": project("esm", ["esm/src/test/scala"], munit, [MUNIT], "ESModule", node),
    "cjs": project("cjs", ["cjs/src/test/scala"], munit, [MUNIT], "CommonJSModule", cjs),
    "none": project("none", ["none/src/test/scala"], munit, [MUNIT], "NoModule", node),
    "early": project("early", ["early/src/test/scala"], munit, [MUNIT], "NoModule", node),
    "exits": project("exits", ["exits/src/test/scala"], munit, [MUNIT], "NoModule", node,
                     groups=[{"name": "first", "patterns": ["fixture.Before*"]}, {"name": "second", "patterns": ["fixture.Exits*"]}]),
    "removal": project("removal", ["removal/src/test/scala"], munit, [MUNIT], "NoModule", node),
    "missing": project("missing", ["cjs/src/test/scala"], munit, [MUNIT, SCALATEST], "CommonJSModule", cjs),
    "domesm": project("domesm", ["esm/src/test/scala"], munit, [MUNIT], "ESModule", jsdom),
    "grouped": project("grouped", ["grouped/src/test/scala"], munit, [MUNIT], "NoModule", node,
                       groups=[{"name": "z", "patterns": ["fixture.Third*"]}, {"name": "a", "patterns": ["fixture.First*"]}]),
    **{p: project(p, ["probed/src/test/scala"], munit, [PROBE], "NoModule", node, args={PROBE: [mode]} if mode else None,
                  groups=[{"name": "first", "patterns": ["fixture.Alpha*"]}, {"name": "second", "patterns": ["fixture.Beta*"]}])
       for p, mode in [("probed", ""), ("probedtasks", "tasks"), ("probeddone", "done")]},
    "unmade": project("unmade", ["suites/src/test/scala"], munit + scalatest + utest, [MUNIT, SCALATEST], "NoModule", node,
                      main=["suites/src/main/scala"], args={SCALATEST: ["-unknown-argument"]},
                      groups=[{"name": "first", "patterns": ["fixture.MunitSuite"]}, {"name": "second", "patterns": ["fixture.ScalatestSuite"]}]),
}
inputs = {f: hashlib.sha256(open(os.path.join(js, f), "rb").read()).hexdigest() for f in ["build.sbt", "project/build.properties", "project/plugins.sbt"]}
export = {"teq": "0.1.7-check.1", "format": 1, "binaries": {},
          "inputs": {"files": inputs, "sha256": hashlib.sha256("".join(f"{k}\0{v}\n" for k, v in sorted(inputs.items())).encode()).hexdigest()},
          "projects": projects, "jars": table, "repositories": [{"id": "maven-central", "url": "https://repo1.maven.org/maven2/"}]}
open(os.path.join(js, "teq.lock"), "w", encoding="utf-8").write(lock.canonical(export))
PY
[ $? = 0 ] || fail "scalajs tests: the export of tests/scalajs-test does not write"
jstest() { (cd "$js" && timeout 300 "$TEQ" test "$@" 2>&1); }
# The oracle's lines of a project, sorted: its events, or with `defined` its suites; a throwable's colours left out.
oracle_of() { grep "^$1	" "tests/scalajs-test/oracle-${tuple:-1.22.0}.txt" | if [ "${2:-}" = defined ]; then grep '	defined	'; else grep -v '	defined	'; fi | sed 's/\x1b\[[0-9;]*m//g' | sort; }
inventory() { sed 's/\x1b\[[0-9;]*m//g' "$1" | awk -F'\t' 'NF != 3 || $3 != "ran"' | sort; }
out=$(jstest suites --events "$js/suites.events")
code=$?
if [ $code = 1 ] && [ "$(inventory "$js/suites.events")" = "$(oracle_of suites)" ] && [[ "$out" == *"suites: 6 suites, 7 passed, 5 failed, 3 ignored, 1 pending, 1 canceled"* ]] \
   && [[ "$out" == *"[fail] fixture.ScalatestNeedsArgument crashed"* ]] && [[ "$out" == *"[fail] fixture.MunitSuite.fails: munit.ComparisonFailException: suites/src/test/scala/fixture/MunitSuite.scala:11"* ]]; then
  pass "scalajs tests: munit, ScalaTest, utest and zio-test suites under node give sbt-scalajs's events, every status, an error for a suite the framework cannot make, the excluded suite and the framework's argument honoured"
else
  fail "scalajs tests: suites ($code): $(diff <(inventory "$js/suites.events") <(oracle_of suites) | head -10) $out"
fi
# The tuple of sbt-scalajs 1.20.1 (munit 1.2.1, no zio-test) over the same suites, sbt-scalajs 1.20.1's events.
out=$(jstest suites120 --events "$js/suites120.events")
code=$?
if [ $code = 1 ] && [ "$(sed 's/^suites120	/suites	/' "$js/suites120.events" | inventory /dev/stdin)" = "$(tuple=1.20.1 oracle_of suites)" ] \
   && [[ "$out" == *"suites120: 5 suites, 6 passed, 4 failed, 2 ignored, 1 pending, 1 canceled"* ]]; then
  pass "scalajs tests: munit 1.2.1, ScalaTest and utest, sbt-scalajs 1.20.1's tuple, give its events"
else
  fail "scalajs tests: suites120 ($code): $(diff <(sed 's/^suites120	/suites	/' "$js/suites120.events" | inventory /dev/stdin) <(tuple=1.20.1 oracle_of suites) | head -10) $out"
fi
# The resident's one-file test link is a fresh build's, byte for byte: the session's recorded arguments
# (target/teq/<project>/test/resident.args) built once, its files ranked alike; each project's link as its
# first build wrote it.
fresh_link() {
  local p=$1 a b=() i link fresh
  mapfile -t a < "$js/target/teq/$p/test/resident.args"
  link=$(ls "$js/target/teq/$p/test/link/"main.*)
  fresh="$js/fresh-$p-$(basename "$link")"
  for ((i = 0; i < ${#a[@]}; i++)); do
    case "${a[$i]}" in
      watch) b+=(build) ;;
      --analysis-version) i=$((i + 1)) ;;
      -o) b+=(-o "$fresh"); i=$((i + 1)) ;;
      *) b+=("${a[$i]}") ;;
    esac
  done
  (cd "$js" && timeout 300 "$TEQ" "${b[@]}" > /dev/null 2>&1) && cmp -s "$link" "$fresh"
}
differ=""
for p in suites suites120; do fresh_link "$p" || differ="$differ $p"; done
out=$(jstest suites --list)
code=$?
listed=$(printf '%s\n' "$out" | sed -nE 's/^Test (fixture\.[A-Za-z]+) : .*/\1/p' | sort)
if [ $code = 0 ] && [ "$listed" = "$(oracle_of suites defined | cut -f2 | grep -vx fixture.MunitExcluded | sort)" ]; then
  pass "scalajs tests: --list names the suites a run would run of those sbt's discovery defines, the abstract, the nested and the excluded left out"
else
  fail "scalajs tests: --list: $listed // $(oracle_of suites defined | cut -f2) // $out"
fi
out=$(jstest suites fixture.UtestSuite --events "$js/pattern.events")
if [ $? = 1 ] && [ "$(awk -F'\t' 'NF > 3' "$js/pattern.events" | cut -f2 | sort -u)" = "fixture.UtestSuite" ] && [[ "$out" == *"suites: 1 suite, 2 passed, 1 failed"* ]]; then
  pass "scalajs tests: a pattern runs the suites it names"
else
  fail "scalajs tests: a pattern: $(cat "$js/pattern.events") $out"
fi
out=$(jstest suites --list fixture.UtestSuite)
if [ $? = 0 ] && [ "$(printf '%s\n' "$out" | sed -nE 's/^Test ([^ ]+) : .*/\1/p')" = "fixture.UtestSuite" ]; then
  pass "scalajs tests: --list prints what a pattern selects"
else
  fail "scalajs tests: --list with a pattern: $out"
fi
printf '\n// an edit\n' >> "$js/suites/src/test/scala/fixture/UtestSuite.scala"
listed=$(jstest suites --list --changed | sed -nE 's/^Test ([^ ]+) : .*/\1/p')
out=$(jstest suites --changed --events "$js/changed.events")
if [ $? = 1 ] && [ "$(awk -F'\t' 'NF > 3' "$js/changed.events" | cut -f2 | sort -u)" = "fixture.UtestSuite" ] && [ "$listed" = "fixture.UtestSuite" ]; then
  pass "scalajs tests: --changed after an edit lists and runs the suite the edit reaches alone, the listing leaving the history alone"
else
  fail "scalajs tests: --changed: $(cut -f2 "$js/changed.events" | sort -u) $out"
fi
jstest removal > /dev/null
rm "$js/removal/src/test/scala/fixture/Preferred.scala"
out=$(jstest removal --changed --events "$js/removal.events")
code=$?
if [ $code = 1 ] && grep -q "GreetingSuite" "$js/removal.events" && ! grep -q "OtherSuite" "$js/removal.events" && [[ "$out" == *"removal: 1 suite, 0 passed, 1 failed"* ]]; then
  pass "scalajs tests: --changed after a source is deleted runs the suites that depended on it, the others left"
else
  fail "scalajs tests: --changed after a deletion ($code): $(cut -f2,4 "$js/removal.events" 2> /dev/null | tr '\n' ' ') $out"
fi
rm "$js/removal/src/test/scala/fixture/Marked.scala"
out=$(jstest removal --changed --events "$js/removal2.events")
code=$?
if [ $code = 1 ] && [ "$(awk -F'\t' 'NF > 3' "$js/removal2.events" | cut -f2 | sort -u)" = "fixture.SelectedSuite.selected" ] && [[ "$out" == *"removal: 1 suite, 0 passed, 1 failed"* ]]; then
  pass "scalajs tests: --changed after deleting a given a summonFrom found, its case binding none, runs the suite of the inline call"
else
  fail "scalajs tests: --changed after deleting a summonFrom's given ($code): $(cut -f2,4 "$js/removal2.events" 2> /dev/null | tr '\n' ' ') $out"
fi
# The groups under node: the listing's sections, the suites run group after group in one node, which their shared
# object counts, the groups' summaries on stderr and each event's group.
out=$(jstest grouped --list)
listed=$(printf '%s\n' "$out" | sed -E 's/ : .*//' | tr '\n' ',')
: > "$js/grouped.events"
(cd "$js" && timeout 300 "$TEQ" test grouped --events "$js/grouped.events" > "$js/grouped.out" 2> "$js/grouped.err")
code=$?
summaries=$(grep -E '^grouped( \[| \(ungrouped\)|: )' "$js/grouped.err" | sed -E 's/ in ([0-9]+ ms|[0-9]+\.[0-9] s)( \(built in ([0-9]+ ms|[0-9]+\.[0-9] s)\))?$//' | tr '\n' ',')
order=$(awk -F'\t' 'NF == 6 {print $2 "/" $6}' "$js/grouped.events" | tr '\n' ',')
if [ $code = 0 ] && [ "$listed" = "Group z,Test fixture.ThirdSuite,Group a,Test fixture.FirstSuite,Ungrouped,Test fixture.SecondSuite," ] \
  && [ "$summaries" = "grouped [z]: 1 suite,grouped [z]: 1 suite, 1 passed, 0 failed,grouped [a]: 1 suite,grouped [a]: 1 suite, 1 passed, 0 failed,grouped (ungrouped): 1 suite,grouped (ungrouped): 1 suite, 1 passed, 0 failed,grouped: 3 suites, 3 passed, 0 failed," ] \
  && [ "$order" = "fixture.ThirdSuite.third/z,fixture.FirstSuite.first/a,fixture.SecondSuite.second/," ]; then
  pass "scalajs tests: groups listed and run in their order in one node, an object shared across them, each group's summary and each event's group"
else
  fail "scalajs tests: groups ($code): $listed // $summaries // $order // $(cat "$js/grouped.out")"
fi
# A framework's runner made once before the groups, its tasks asked as each group is entered and its done once after
# them; its tasks failing ends the run in the first group, the second not completed; its done failing ends it after
# both groups' summaries; each failure recorded (`--diagnostics`), the group it happened in, null for done.
pj() { : > "$js/$1.diag"; (cd "$js" && timeout 300 "$TEQ" test "$1" --diagnostics "$js/$1.diag" > "$js/$1.out" 2> "$js/$1.err"); }
probes() { grep '^PROBE' "$js/$1.out" | tr '\n' ','; }
pj probed
code=$?
pj probedtasks
code_tasks=$?
pj probeddone
code_done=$?
if [ $code = 0 ] && [ "$(probes probed)" = "PROBE CREATE,PROBE TASKS 1,PROBE TASKS 1,PROBE DONE," ] && grep -q '^probed \[second\]: 1 suite, 1 passed, 0 failed' "$js/probed.err" \
  && [ $code_tasks = 1 ] && [ "$(probes probedtasks)" = "PROBE CREATE,PROBE TASKS 1," ] && grep -q '^probedtasks: the run failed: org.scalajs.testing.common.RPCCore\$RPCException: ' "$js/probedtasks.err" \
  && grep -qx 'probedtasks: not completed: \[first\], \[second\]' "$js/probedtasks.err" && grep '"severity":"failure"' "$js/probedtasks.diag" | grep 'the run failed' | grep -q '"group":"first"' \
  && [ $code_done = 1 ] && [ "$(probes probeddone)" = "PROBE CREATE,PROBE TASKS 1,PROBE TASKS 1,PROBE DONE," ] && grep -q '^probeddone \[second\]: 1 suite, 1 passed, 0 failed' "$js/probeddone.err" \
  && grep -q '^probeddone: the run failed: ' "$js/probeddone.err" && ! grep -q 'not completed' "$js/probeddone.err" \
  && grep '"severity":"failure"' "$js/probeddone.diag" | grep 'the run failed' | grep -q '"group":null'; then
  pass "scalajs tests: a framework's runner made once, its tasks asked per group and its done once; its tasks or its done failing ends the run, the failure recorded with its group"
else
  fail "scalajs tests: the probe framework ($code, $code_tasks, $code_done): $(probes probed) // $(probes probedtasks) // $(probes probeddone) // $(cat "$js/probedtasks.err" "$js/probeddone.err") // $(cat "$js/probedtasks.diag" "$js/probeddone.diag")"
fi
# A framework whose controller runner the bridge cannot make (ScalaTest refusing an argument) ends the run before any
# suite runs, as sbt makes every runner before its groups and lets the failure through: the groups not completed named.
: > "$js/unmade.events"
out=$(jstest unmade fixture.MunitSuite fixture.ScalatestSuite --events "$js/unmade.events")
code=$?
if [ $code = 1 ] && [[ "$out" == *"unmade: the run failed: org.scalajs.testing.common.RPCCore\$RPCException:"* ]] && [[ "$out" == *"unmade: not completed: [first], [second]"* ]] \
  && [ ! -s "$js/unmade.events" ] && [[ "$out" != *"unmade: 2 suites"* ]]; then
  pass "scalajs tests: a framework whose runner the bridge cannot make ends the run before any group, the groups not completed named"
else
  fail "scalajs tests: the runner that cannot be made ($code): $out // $(cat "$js/unmade.events")"
fi
out=$(jstest esm --events "$js/esm.events")
if [ $? = 0 ] && [ "$(inventory "$js/esm.events")" = "$(oracle_of esm)" ] && [ -f "$js/target/teq/esm/test/link/main.mjs" ]; then
  pass "scalajs tests: an ES module's link, imported by node, its import of node's path resolved"
else
  fail "scalajs tests: esm: $out"
fi
out=$(jstest cjs --events "$js/cjs.events")
if [ $? = 0 ] && [ "$(inventory "$js/cjs.events")" = "$(oracle_of cjs)" ] && [ -f "$js/target/teq/cjs/test/link/main.cjs" ]; then
  pass "scalajs tests: a CommonJS module's link, required by node with the environment's argument and variable"
else
  fail "scalajs tests: cjs: $out"
fi
if command -v npm > /dev/null; then
  out=$(jstest dom --events "$js/dom.events")
  if [ $? = 0 ] && [ "$(inventory "$js/dom.events")" = "$(oracle_of dom)" ] && [ -f "$js/node_modules/jsdom/package.json" ]; then
    pass "scalajs tests: ScalaTest under jsdom, installed from the lockfile, in the window's realm at http://localhost/ with storage"
  else
    fail "scalajs tests: dom: $out"
  fi
else
  echo "task: note: no npm here, the jsdom run not checked"
fi
out=$(jstest none)
if [ $? = 1 ] && [[ "$out" == *"no suite of the test frameworks (munit.Framework) among the test sources: a run of nothing is no pass"* ]]; then
  pass "scalajs tests: a configuration with frameworks and no suite fails"
else
  fail "scalajs tests: no suite: $out"
fi
out=$(jstest early)
if [ $? = 1 ] && [[ "$out" == *"node ended before the run completed"* ]]; then
  pass "scalajs tests: a node that ends in the middle of the run fails it"
else
  fail "scalajs tests: an early end: $out"
fi
# A later group's suite that ends node: the run fails there, and what the earlier group ran keeps its records.
: > "$js/exits.events"
out=$(jstest exits --events "$js/exits.events")
code=$?
if [ $code = 1 ] && [[ "$out" == *"node ended before the run completed"* ]] && [[ "$out" == *"exits: not completed: [second]"* ]] \
  && [[ "$out" == *"exits [first]: 1 suite, 1 passed, 0 failed"* ]] \
  && grep -q '^exits	fixture.BeforeSuite	ran	first$' "$js/exits.events" && grep -q '^exits	fixture.BeforeSuite.before	.*	Success		first$' "$js/exits.events"; then
  pass "scalajs tests: a later group's suite ending node fails the run, the earlier group's events and suites written with their group"
else
  fail "scalajs tests: node ended in a later group ($code): $out // $(cat "$js/exits.events")"
fi
out=$(jstest missing)
if [ $? = 0 ] && [[ "$out" == *"note: missing: the test framework org.scalatest.tools.Framework is not in the test link"* ]] && [[ "$out" == *"missing: 1 suite, 2 passed, 0 failed"* ]]; then
  pass "scalajs tests: a framework the link does not hold is left out with a note, as sbt-scalajs leaves it out, the other's suites run"
else
  fail "scalajs tests: a missing framework: $out"
fi
out=$(jstest domesm)
if [ $? = 2 ] && [[ "$out" == *"domesm: its suites run under JSDOMNodeJSEnv, which runs a script alone, and the test link is a ESModule (sbt-scalajs refuses the pair too)"* ]]; then
  pass "scalajs tests: jsdom under an ES module is refused, as sbt-scalajs refuses it"
else
  fail "scalajs tests: jsdom and ESModule: $out"
fi
out=$(jstest)
if [ $? = 2 ] && [[ "$out" == *"cjs: 1 suite, 2 passed, 0 failed"* ]] && [[ "$out" == *"suites: 6 suites"* ]] && [[ "$out" == *"teq: test left out domesm"* ]]; then
  pass "scalajs tests: test over every project runs the Scala.js ones and names the one left out"
else
  fail "scalajs tests: every project: $out"
fi
for p in esm cjs; do fresh_link "$p" || differ="$differ $p"; done
if [ -z "$differ" ]; then
  pass "scalajs tests: the resident's first test links of suites, suites120, esm and cjs are a fresh build's, byte for byte"
else
  fail "scalajs tests: a resident's test link differs from a fresh build's:$differ"
fi
(cd "$js" && timeout 30 "$TEQ" stop > /dev/null 2>&1)

# Test configurations with a framework and nothing under their source roots that could be a suite
# (lila's 86, most without a test): no runner is started for one; a run of every project stops the
# residents it started once done with them, keeping the one running before it.
e=$work/e
mkdir -p "$e/quiet1/src/quiet1" "$e/quiet1/test" "$e/quiet2/src/quiet2" "$e/quiet2/test" "$e/target/teq" "$e/project"
printf 'package quiet1\n\nobject Q1:\n  val n: Int = 1\n' > "$e/quiet1/src/quiet1/Q1.scala"
printf 'package quiet2\n\nobject Q2:\n  val n: Int = 2\n' > "$e/quiet2/src/quiet2/Q2.scala"
echo 'lazy val quiet1 = project' > "$e/build.sbt"
echo 'sbt.version=2.0.8' > "$e/project/build.properties"
python3 - "$e" "$lib" "$lib3" <<'PY'
import hashlib, importlib.util, os, sys
spec = importlib.util.spec_from_file_location("lock", os.environ["LOCK_PY"])
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
e, lib, lib3 = sys.argv[1:]
m2 = lib[: lib.index("/maven2/") + len("/maven2/")]
def artifact(path):
    data = open(path, "rb").read()
    parts = path[len(m2):].split("/")
    return ":".join([".".join(parts[:-3]), parts[-3], parts[-2]]), f"maven-central {hashlib.sha1(data).hexdigest()} {len(data)}"
table = dict([artifact(lib3), artifact(lib)])
flags = {"ignoredScalacOptions": [], "kindProjector": False, "strictEquality": False, "werror": False}
def project(name):
    return {"base": name, "platform": "jvm", "scalaVersion": "3.8.4", "configurations": {
        "compile": {"classpath": list(table), "flags": flags, "generators": [], "mainClasses": [], "resources": [], "sources": [name + "/src"]},
        "test": {"classpath": [{"configuration": "compile", "project": name}] + list(table), "flags": flags, "resources": [], "sources": [name + "/test"],
                 "baseDirectory": ".", "envVars": {}, "exclude": [], "fork": False, "javaOptions": [], "frameworks": [{"arguments": [], "class": "munit.Framework"}]}}}
inputs = {f: hashlib.sha256(open(os.path.join(e, f), "rb").read()).hexdigest() for f in ["build.sbt", "project/build.properties"]}
digest = hashlib.sha256("".join(f"{f}\0{d}\n" for f, d in sorted(inputs.items())).encode()).hexdigest()
export = {"teq": "0.1.7-check.1", "format": 1, "binaries": {}, "inputs": {"files": inputs, "sha256": digest}, "java": {"outputVersion": 17},
          "repositories": [{"id": "maven-central", "url": "https://repo1.maven.org/maven2/"}], "jars": table,
          "projects": {"quiet1": project("quiet1"), "quiet2": project("quiet2")}}
open(os.path.join(e, "target/teq/teq.lock"), "w", encoding="utf-8").write(lock.canonical(export))
PY
out=$(cd "$e" && timeout 120 "$TEQ" test quiet1 2>&1)
code=$?
if [ $code = 0 ] && [ "$(untold <<< "$out")" = "quiet1: no suite to run" ] && ! grep -q '^starting the test runner of quiet1/test' "$e/target/teq/task.log"; then
  pass "a test configuration with nothing that could be a suite starts no test runner"
else
  fail "the configuration without suites ($code): $out"
fi
out=$(cd "$e" && timeout 120 "$TEQ" test 2>&1)
code=$?
if [ $code = 0 ] && [[ "$out" == *"quiet1: no suite to run"* ]] && [[ "$out" == *"quiet2: no suite to run"* ]] && ! grep -q '^starting the test runner' "$e/target/teq/task.log" \
  && grep -q '^stopping quiet2/test: its run of several configurations is done with it' "$e/target/teq/task.log" && ! grep -q '^stopping quiet1/test: its run' "$e/target/teq/task.log"; then
  pass "a test of every project stops the residents it started once done with them, keeping the one running before"
else
  fail "the run of several configurations ($code): $out / $(grep -E '^(starting|stopping)' "$e/target/teq/task.log" | head -5)"
fi
(cd "$e" && timeout 30 "$TEQ" stop > /dev/null 2>&1)

# The launcher tools/launcher/teq (docs/TARGETS.md, "The launchers") under each POSIX shell
# present, over a repository on the loopback interface that serves a stand-in for the binary, which
# prints its arguments and exits with STAND_IN_EXIT: a cold cache fetched into, the arguments and
# the exit code passed through, the cached copy run with the repository gone; then TEQ, coursier's
# copy, two launchers fetching at once, a CRLF lock and a quoted binaries line, and the refusals.
l=$work/launch
mkdir -p "$l/build"
printf '#!/bin/sh\necho "stand-in $*"\nexit "${STAND_IN_EXIT:-0}"\n' > "$l/stand-in"
chmod +x "$l/stand-in"
case $(uname -s) in Darwin) los=osx ;; Linux) los=linux ;; *) los=other ;; esac
case $(uname -m) in arm64 | aarch64) larch=aarch_64 ;; *) larch=$(uname -m) ;; esac
lc=$los-$larch
lsha1=$(shasum "$l/stand-in" | cut -d' ' -f1)
lsize=$(wc -c < "$l/stand-in" | tr -d ' ')
lport=$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])')
timeout 600 python3 - "$l/stand-in" "$lport" "$l/requests" <<'PY' > /dev/null 2>&1 &
import http.server, sys, time
binary, port, log = open(sys.argv[1], "rb").read(), int(sys.argv[2]), sys.argv[3]
class Repository(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        with open(log, "a") as f:
            f.write(self.path + "\n")
        if self.path.startswith("/redirect/"):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{port}/teq/teq.exe")
            self.end_headers()
            return
        if not self.path.startswith(("/teq/", "/slow/", "/big/")):
            self.send_response(404)
            self.end_headers()
            return
        if self.path.startswith("/slow/"):
            time.sleep(1)
        body = binary + (b"#" * 64 if self.path.startswith("/big/") else b"")
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *args):
        pass
http.server.ThreadingHTTPServer(("127.0.0.1", port), Repository).serve_forever()
PY
lserver=$!
for _ in $(seq 50); do curl -s "http://127.0.0.1:$lport/" > /dev/null && break; sleep 0.1; done
lurl=http://127.0.0.1:$lport/teq/teq.exe
cp tools/launcher/teq "$l/build/teq"
# lock_of <binaries line's fields>: the build's teq.lock pinning the stand-in for this machine.
lock_of() { printf 'teq: 9.9.9\nformat: 1\nbinaries:\n  %s: %s\nprojects: {}\n' "$lc" "$*" > "$l/build/teq.lock"; }
# launch <shell> <cache> <args...>: the launcher run from the build by the shell, TEQ unset.
launch() {
  local shell=$1 cache=$2
  shift 2
  # shellcheck disable=SC2086
  (cd "$l/build" && env -u TEQ TEQ_CACHE_DIR="$l/$cache" COURSIER_CACHE="$l/coursier" timeout 60 $shell ./teq "$@" 2>&1)
}
requests() { wc -l < "$l/requests" 2> /dev/null | tr -d ' '; }
shells=()
for s in sh dash bash zsh busybox; do command -v "$s" > /dev/null && shells+=("$s"); done
for s in "${shells[@]}"; do
  shell=$s
  [ "$s" = busybox ] && shell="busybox sh"
  syntax=$( (cd "$l/build" && $shell -n ./teq 2>&1) )
  [ -z "$syntax" ] || fail "launcher: $s -n: $syntax"
  lock_of "$lurl $lsha1 $lsize"
  before=$(requests)
  out=$(launch "$shell" "cache-$s" --version)
  bin=$l/cache-$s/bin/$lsha1/teq-9.9.9-$lc
  if [ $? = 0 ] && [[ "$out" == *"teq: fetching teq 9.9.9 for $lc from $lurl"*"stand-in --version" ]] && [ -x "$bin" ] && [ "$(requests)" = $((before + 1)) ] && [ "$(ls -A "$l/cache-$s/bin/$lsha1")" = "teq-9.9.9-$lc" ]; then
    pass "launcher ($s): a cold cache fetches the pinned binary once, verified and executable, and runs it"
  else
    fail "launcher ($s), a cold cache: $out"
  fi
  out=$(STAND_IN_EXIT=7 launch "$shell" "cache-$s" task test 'a b' '$x' "")
  code=$?
  lock_of "http://127.0.0.1:9/gone/teq.exe $lsha1 $lsize"
  gone=$(launch "$shell" "cache-$s" lsp)
  if [ $code = 7 ] && [ "$out" = 'stand-in task test a b $x ' ] && [ "$gone" = "stand-in lsp" ]; then
    pass "launcher ($s): the arguments as given and the exit code passed through; the cached copy runs with the repository gone"
  else
    fail "launcher ($s), the pass-through ($code: $out) and the cached copy ($gone)"
  fi
done
sh=${shells[0]}
lock_of "$lurl $lsha1 $lsize"
out=$(cd "$l/build" && TEQ="$l/stand-in" TEQ_CACHE_DIR="$l/cache-teq" timeout 30 "$sh" ./teq run x)
if [ "$out" = "stand-in run x" ] && [ ! -d "$l/cache-teq" ]; then pass "launcher: TEQ runs the binary it names, the lock unread"; else fail "launcher, TEQ: $out"; fi
lock_of "http://127.0.0.1:$lport/coursier-only/teq.exe $lsha1 $lsize"
mkdir -p "$l/coursier/http/127.0.0.1%3A$lport/coursier-only"
cp "$l/stand-in" "$l/coursier/http/127.0.0.1%3A$lport/coursier-only/teq.exe"
before=$(requests)
out=$(launch "$sh" cache-coursier compile)
if [ "$out" = "stand-in compile" ] && [ "$(requests)" = "$before" ] && [ -x "$l/cache-coursier/bin/$lsha1/teq-9.9.9-$lc" ]; then pass "launcher: coursier's copy of the URL is copied into teq's cache, nothing fetched"; else fail "launcher, coursier's copy: $out"; fi
# The table is coursier's own: coursier-paths' CachePath.localFile called on each URL (scala-cli, where present).
if command -v scala-cli > /dev/null; then
  if out=$(timeout 300 scala-cli run tests/support/coursier-files.scala --server=false -- --check 2>&1); then
    pass "launcher: tests/support/coursier-files.txt is coursier's own answers ($(tail -1 <<< "$out"))"
  else
    fail "launcher, tests/support/coursier-files.txt against coursier: $(grep 'coursier-files' <<< "$out" | tail -5)"
  fi
else
  echo "task: note: no scala-cli here, tests/support/coursier-files.txt not checked against coursier"
fi
# The export checker's coursier_file (integrations/sbt/example/check-export.py), the example's checks', on the table.
if out=$(python3 - <<'PY'
import importlib.util, os
spec = importlib.util.spec_from_file_location("lock", "integrations/sbt/example/check-export.py")
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)
cases = [l.rstrip("\n").split(" ", 1) for l in open("tests/support/coursier-files.txt") if l.strip() and not l.startswith("#")]
wrong = [(url, lock.coursier_file("/c", url)) for url, file in cases if lock.coursier_file("/c", url) != (None if file == "-" else os.path.join("/c", *file.split("/")))]
print(len(cases), wrong)
PY
) && [[ "$out" =~ ^[0-9]+\ \[\]$ ]]; then
  pass "launcher: the export checker's coursier_file gives coursier's place of each URL of tests/support/coursier-files.txt (${out%% *})"
else
  fail "launcher, the export checker's coursier_file: $out"
fi
# coursier's copy of each URL of tests/support/coursier-files.txt (coursier's own answers), at its place alone,
# copied into teq's cache and run; for a URL coursier refuses (`-`), a copy where its path's `.` segment taken
# away would put it is not taken, and the fetch from a host that resolves nowhere fails.
# naive <url>: that place, the scheme's `//` and the path's `./` taken away.
naive() { printf '%s' "$1" | sed -e 's|^\([a-z]*\):/*|\1/|' -e 's|/\./|/|g'; }
cases=0
missed=
while read -r url place; do
  case $url in '' | '#'*) continue ;; esac
  cases=$((cases + 1))
  at=$place
  [ "$place" != - ] || at=$(naive "$url")
  rm -rf "$l/places" && mkdir -p "$(dirname "$l/places/coursier/$at")" && cp "$l/stand-in" "$l/places/coursier/$at"
  printf 'teq: 9.9.9\nformat: 1\nbinaries:\n  %s: %s %s %s\nprojects: {}\n' "$lc" "$url" "$lsha1" "$lsize" > "$l/build/teq.lock"
  out=$(cd "$l/build" && env -u TEQ TEQ_CACHE_DIR="$l/places/teq" COURSIER_CACHE="$l/places/coursier" timeout 60 "$sh" ./teq x 2>&1)
  code=$?
  if [ "$place" = - ]; then
    [ $code = 1 ] && [[ "$out" == *"GET $url failed"* ]] && [ ! -e "$l/places/teq/bin/$lsha1/teq-9.9.9-$lc" ] || missed="$missed [$url, refused by coursier: $out]"
  else
    [ "$out" = "stand-in x" ] && [ -x "$l/places/teq/bin/$lsha1/teq-9.9.9-$lc" ] || missed="$missed [$url: $out]"
  fi
done < tests/support/coursier-files.txt
if [ -z "$missed" ] && [ $cases -gt 0 ]; then pass "launcher: coursier's copy of each URL of tests/support/coursier-files.txt ($cases) found at coursier's place, nothing fetched; none for a URL coursier refuses"; else fail "launcher, coursier's places:$missed"; fi
lock_of "http://127.0.0.1:$lport/slow/teq.exe $lsha1 $lsize"
launch "$sh" cache-both one > "$l/both-1" &
first=$!
launch "$sh" cache-both two > "$l/both-2"
wait "$first"
if grep -q 'stand-in one' "$l/both-1" && grep -q 'stand-in two' "$l/both-2" && [ "$(ls -A "$l/cache-both/bin/$lsha1")" = "teq-9.9.9-$lc" ]; then
  pass "launcher: two launchers fetching at once both run the binary, one file left"
else
  fail "launcher, two at once: $(cat "$l/both-1" "$l/both-2")"
fi
printf 'teq: "9.9.9"\r\nformat: 1\r\nbinaries:\r\n  %s: "%s %s %s"\r\nprojects: {}\r\n' "$lc" "$lurl" "$lsha1" "$lsize" > "$l/build/teq.lock"
out=$(launch "$sh" cache-crlf x)
if [ "$out" = "$(printf 'teq: fetching teq 9.9.9 for %s from %s\nstand-in x' "$lc" "$lurl")" ]; then pass "launcher: a lock with CRLF line ends and the binaries line in quotes"; else fail "launcher, CRLF and quotes: $out"; fi
# refused <what> <message> <fields...>: the launcher over a lock of those fields fails, saying so, and leaves no file.
refused() {
  local what=$1 message=$2
  shift 2
  lock_of "$*"
  out=$(launch "$sh" cache-refused x)
  if [ $? = 1 ] && [[ "$out" == *"$message"* ]] && [ -z "$(find "$l/cache-refused" -type f 2> /dev/null)" ]; then pass "launcher: $what"; else fail "launcher, $what: $out"; fi
}
refused "a wrong sha1 is refused, nothing left in the cache" "has sha1 $lsha1 and $lsize bytes where the lock pins $(printf '0%.0s' $(seq 40)) and $lsize bytes: refused" "$lurl $(printf '0%.0s' $(seq 40)) $lsize"
refused "a body past the pinned size is refused" "has more than the $lsize bytes the lock pins: refused" "http://127.0.0.1:$lport/big/teq.exe $lsha1 $lsize"
# curl's `--proto-redir =https` refuses the redirect with its error 1 (an unsupported protocol) naming the
# protocol, in words that vary with its version ("disabled", "not supported or disabled in libcurl").
refused "a redirect to plain http is refused" "GET http://127.0.0.1:$lport/redirect/teq.exe failed: curl: (1) Protocol \"http\" " "http://127.0.0.1:$lport/redirect/teq.exe $lsha1 $lsize"
refused "a binary the repository lacks: its answer" "GET http://127.0.0.1:$lport/missing/teq.exe answered 404" "http://127.0.0.1:$lport/missing/teq.exe $lsha1 $lsize"
refused "plain http to another host is refused" "is not https, which teq fetches over from every host but this one" "http://repo.invalid/teq.exe $lsha1 $lsize"
refused "a binaries line of other fields is refused" "binaries line for $lc is not <url> <sha1> <size>" "$lurl $lsha1"
refused "a size that is no number is refused" "has no size in bytes" "$lurl $lsha1 12a"
printf 'teq: 9.9.9\nformat: 1\nbinaries:\n  other-classifier: %s %s %s\nprojects: {}\n' "$lurl" "$lsha1" "$lsize" > "$l/build/teq.lock"
out=$(launch "$sh" cache-refused x)
if [ $? = 1 ] && [[ "$out" == *"pins no binary of teq 9.9.9 for $lc: set TEQ to a teq 9.9.9 binary, or export the build (sbt teqExportAll) once the release 9.9.9 serves one"* ]]; then pass "launcher: a lock without this platform's binary is refused"; else fail "launcher, no binary: $out"; fi
# The table of a release not published yet, in the three shapes a lock may give it: empty (the export's), absent,
# and bare (no reader's lock, which teq's own reader refuses); each refused naming TEQ and the release to pin, the
# stand-in run all the same through TEQ.
for shape in 'binaries: {}\n' '' 'binaries:\n'; do
  printf "teq: 0.1.7\\nformat: 1\\n${shape}projects: {}\\n" > "$l/build/teq.lock"
  out=$(launch "$sh" cache-refused x)
  code=$?
  named=$(cd "$l/build" && TEQ="$l/stand-in" timeout 30 "$sh" ./teq x)
  if [ $code = 1 ] && [[ "$out" == *"pins no binary of teq 0.1.7 for $lc: set TEQ to a teq 0.1.7 binary, or export the build (sbt teqExportAll) once the release 0.1.7 serves one"* ]] &&
    [ "$named" = "stand-in x" ] && [ -z "$(find "$l/cache-refused" -type f 2> /dev/null)" ]; then
    pass "launcher: the table ${shape:-absent}, refused naming TEQ and 0.1.7; TEQ runs"
  else
    fail "launcher, the table '$shape': $out / $named"
  fi
done
# A lock of a release before 0.1.7 is refused before anything is read of its binaries, its copy in the cache
# never run; a SNAPSHOT is no release, and 0.1.60 none before it.
for old in 0.1.6 0.1.0-pre.1 0.0.1-check; do
  mkdir -p "$l/cache-old/bin/$lsha1" && cp "$l/stand-in" "$l/cache-old/bin/$lsha1/teq-$old-$lc"
  printf 'teq: %s\nformat: 1\nbinaries:\n  %s: %s %s %s\nprojects: {}\n' "$old" "$lc" "$lurl" "$lsha1" "$lsize" > "$l/build/teq.lock"
  out=$(launch "$sh" cache-old x)
  if [ $? = 1 ] && [ "$out" = "teq: ./teq.lock pins teq $old, and releases before 0.1.7 are not served: pin 0.1.7 or later (sbt teqExportAll), or set TEQ to a local binary" ]; then
    pass "launcher: a lock of $old, a release before 0.1.7, refused, its cached copy not run"
  else
    fail "launcher, the lock of $old: $out"
  fi
done
for later in 0.1.60 0.1.1-branch-SNAPSHOT; do
  mkdir -p "$l/cache-old/bin/$lsha1" && cp "$l/stand-in" "$l/cache-old/bin/$lsha1/teq-$later-$lc"
  printf 'teq: %s\nformat: 1\nbinaries:\n  %s: %s %s %s\nprojects: {}\n' "$later" "$lc" "$lurl" "$lsha1" "$lsize" > "$l/build/teq.lock"
  out=$(launch "$sh" cache-old x)
  if [ $? = 0 ] && [ "$out" = "stand-in x" ]; then pass "launcher: a lock of $later runs its copy"; else fail "launcher, the lock of $later: $out"; fi
done
printf '{\n  "schema": 2\n}\n' > "$l/build/teq.lock"
out=$(launch "$sh" cache-refused x)
if [ $? = 1 ] && [[ "$out" == *"first line is not teq: <version>: {"* ]]; then pass "launcher: a lock whose first line is not teq: is refused"; else fail "launcher, the first line: $out"; fi
rm "$l/build/teq.lock"
out=$(launch "$sh" cache-refused x)
if [ $? = 1 ] && [[ "$out" == *"no teq.lock beside ./teq: export the build with sbt teqExportAll"* ]]; then pass "launcher: no lock beside it is refused"; else fail "launcher, no lock: $out"; fi
if command -v shellcheck > /dev/null; then
  if out=$(shellcheck -S warning -s sh tools/launcher/teq 2>&1); then pass "launcher: shellcheck finds nothing"; else fail "launcher, shellcheck: $out"; fi
else
  echo "task: note: no shellcheck here, the launcher not linted"
fi
kill "$lserver" 2> /dev/null

# The launcher tools/launcher/teq.cmd under wine's cmd where wine is installed, in tests/wine.sh's prefix, over a
# stand-in for the binary, a copy of wine's cmd.exe (`/c echo stand-in <args>` prints its arguments): a lock with
# its copy in teq's cache runs it, the arguments and the exit code passed through; a sha1 of 39 or 41 characters
# or of another character than a hexadecimal digit, a first line `teq: ` alone and a release before 0.1.7 are
# refused before the cache is looked in; TEQ runs the program it names; then coursier's copy of each URL of
# tests/support/coursier-files.txt is found at its place alone, copied into teq's cache and run. Wine's certutil
# is a stub that prints nothing, so the launcher of those cases has its two certutil lines answer the stand-in's
# sha1 (the digests are Windows' to check, tests/windows.sh), and wine has no curl.exe, so a copy not found ends
# in the fetch's refusal. Wine's cmd is not Windows': past a value's end its substring is the last character
# where Windows' is empty, an offset teq.cmd never takes. This is wine's evidence; the release's Windows job runs
# teq.cmd on Windows.
if command -v wine > /dev/null; then
  wd=$work/wine
  mkdir -p "$wd/build" "$wd/none"
  wprefix=${WINEPREFIX:-$PWD/target/wine}
  win() {
    local path
    path=$(realpath -m "$1")
    echo "Z:${path//\//\\}"
  }
  # wlaunch <cache> <args...>: the build's launcher ($WLAUNCHER, else teq.cmd) under wine's cmd, TEQ unset and
  # coursier's cache $WCOURSIER (else an empty one), its output with cmd's line ends taken off.
  wlaunch() {
    local cache=$1
    shift
    (cd "$wd/build" && env -u TEQ WINEPREFIX="$wprefix" WINEDEBUG=-all TEQ_CACHE_DIR="$(win "$wd/$cache")" COURSIER_CACHE="$(win "$wd/${WCOURSIER:-none}")" \
      timeout 60 wine cmd /c "$(win "$wd/build/${WLAUNCHER:-teq.cmd}")" "$@" > "$wd/out" 2>&1)
    local code=$?
    tr -d '\r' < "$wd/out"
    return $code
  }
  # The prefix made on the first run, and one wine server for the section.
  warch=$(env WINEPREFIX="$wprefix" WINEDEBUG=-all timeout 300 wine cmd /c 'echo %PROCESSOR_ARCHITECTURE%' 2> /dev/null | tr -d '\r')
  env WINEPREFIX="$wprefix" wineserver -p 2> /dev/null
  case $warch in AMD64) wclass=windows-x86_64 ;; ARM64) wclass=windows-aarch_64 ;; *) wclass=windows-$warch ;; esac
  cp tools/launcher/teq.cmd "$wd/build/teq.cmd"
  cp "$wprefix/drive_c/windows/system32/cmd.exe" "$wd/stand-in.exe"
  wsha1=$(shasum "$wd/stand-in.exe" | cut -d' ' -f1)
  wsize=$(wc -c < "$wd/stand-in.exe" | tr -d ' ')
  # wlock <version> <binaries line's fields>; wcopy <cache> <sha1> <version>: the stand-in in teq's cache.
  wlock() { printf 'teq: %s\nformat: 1\nbinaries:\n  %s: %s\nprojects: {}\n' "$1" "$wclass" "$2" > "$wd/build/teq.lock"; }
  wcopy() { mkdir -p "$wd/$1/bin/$2" && cp "$wd/stand-in.exe" "$wd/$1/bin/$2/teq-$3-$wclass.exe"; }
  wlock 9.9.9 "https://repo.invalid/teq.exe $wsha1 $wsize"
  wcopy cache-warm "$wsha1" 9.9.9
  out=$(wlaunch cache-warm /c echo stand-in x)
  code=$?
  seven=$(wlaunch cache-warm /c exit 7)
  sevens=$?
  if [ $code = 0 ] && [ "$out" = "stand-in x" ] && [ $sevens = 7 ] && [ -z "$seven" ]; then
    pass "teq.cmd (wine): a lock of forty hexadecimal digits runs the pinned binary from teq's cache, the arguments and the exit code passed through"
  else
    fail "teq.cmd (wine), the pinned binary from teq's cache ($code): $out $seven"
  fi
  wrong=
  for bad in "${wsha1%?}" "${wsha1}0" "${wsha1%?}g"; do
    wlock 9.9.9 "https://repo.invalid/teq.exe $bad $wsize"
    wcopy cache-bad "$bad" 9.9.9
    out=$(wlaunch cache-bad /c echo stand-in x)
    [ $? = 1 ] && [ "$out" = "teq: $(win "$wd/build/teq.lock")'s binaries line for $wclass is not <url> <sha1> <size>" ] || wrong="$wrong [$bad: $out]"
  done
  if [ -z "$wrong" ]; then pass "teq.cmd (wine): a sha1 of 39 or 41 characters or with a g is refused, its copy in the cache not run"; else fail "teq.cmd (wine), the sha1s:$wrong"; fi
  printf 'teq: \nformat: 1\nbinaries:\n  %s: https://repo.invalid/teq.exe %s %s\nprojects: {}\n' "$wclass" "$wsha1" "$wsize" > "$wd/build/teq.lock"
  out=$(wlaunch cache-warm /c echo stand-in x)
  if [ $? = 1 ] && [ "$out" = "teq: $(win "$wd/build/teq.lock")'s first line is not teq: <version>" ]; then pass "teq.cmd (wine): a first line teq: without a version is refused"; else fail "teq.cmd (wine), teq: alone: $out"; fi
  wlock 0.1.6 "https://repo.invalid/teq.exe $wsha1 $wsize"
  wcopy cache-old "$wsha1" 0.1.6
  out=$(wlaunch cache-old /c echo stand-in x)
  if [ $? = 1 ] && [[ "$out" == *"pins teq 0.1.6, and releases before 0.1.7 are not served"* ]]; then pass "teq.cmd (wine): a lock of 0.1.6 is refused, its copy not run"; else fail "teq.cmd (wine), 0.1.6: $out"; fi
  rm "$wd/build/teq.lock"
  out=$(cd "$wd/build" && env WINEPREFIX="$wprefix" WINEDEBUG=-all TEQ="$(win "$wd/stand-in.exe")" timeout 60 wine cmd /c "$(win "$wd/build/teq.cmd")" /c echo stand-in x 2>&1 | tr -d '\r')
  if [ "$out" = "stand-in x" ]; then pass "teq.cmd (wine): TEQ runs the program it names, no lock read"; else fail "teq.cmd (wine), TEQ: $out"; fi
  printf 'SHA1 hash of the stand-in:\r\n%s\r\nCertUtil: -hashfile command completed successfully.\r\n' "$wsha1" > "$wd/digest.txt"
  digest=$(win "$wd/digest.txt")
  sed "s|certutil -hashfile \"%[a-z]*%\" SHA1|type \"${digest//\\/\\\\}\"|" tools/launcher/teq.cmd > "$wd/build/hashed.cmd"
  # Files in the launcher's working directory, the build's, named as each variable teq.cmd sets and as host and
  # path, the states of launcher 3's first parser, which took the partial file's name: each with the suffixes the
  # launcher's steps add to that name, and a directory `.d`. Every resolution below, found in coursier's cache or
  # fetched and refused, leaves them as they were and nothing else there, and leaves the binary alone where teq's
  # cache keeps it (nothing after a refusal), coursier's copy in place.
  wnames="host path $(sed -n 's/.*set "\([A-Za-z0-9]*\)=.*/\1/p' tools/launcher/teq.cmd | sort -u | tr '\n' ' ')"
  for n in $wnames; do
    for f in "$n" "$n.sha1" "$n.status" "$n.log" "$n.part"; do printf 'sentinel %s\n' "$f" > "$wd/build/$f"; done
    mkdir -p "$wd/build/$n.d"
  done
  wlock 9.9.9 "https://repo.invalid/teq.exe $wsha1 $wsize"
  wlisting=$(ls -A "$wd/build" | LC_ALL=C sort)
  # wkept: whether the build's directory is as above.
  wkept() {
    local n f
    [ "$(ls -A "$wd/build" | LC_ALL=C sort)" = "$wlisting" ] || return 1
    for n in $wnames; do
      for f in "$n" "$n.sha1" "$n.status" "$n.log" "$n.part"; do [ "$(cat "$wd/build/$f")" = "sentinel $f" ] || return 1; done
      [ -z "$(ls -A "$wd/build/$n.d")" ] || return 1
    done
  }
  cases=0
  missed=
  while read -r url place; do
    case $url in '' | '#'*) continue ;; esac
    cases=$((cases + 1))
    at=$place
    [ "$place" != - ] || at=$(naive "$url")
    rm -rf "$wd/places" && mkdir -p "$(dirname "$wd/places/coursier/$at")" && cp "$wd/stand-in.exe" "$wd/places/coursier/$at"
    wlock 9.9.9 "$url $wsha1 $wsize"
    out=$(WLAUNCHER=hashed.cmd WCOURSIER=places/coursier wlaunch places/teq /c echo stand-in x)
    code=$?
    if [ "$place" = - ]; then
      [ $code = 1 ] && [ "$out" = "teq: no curl.exe to fetch teq with" ] && [ -z "$(ls -A "$wd/places/teq/bin/$wsha1" 2> /dev/null)" ] || missed="$missed [$url, refused by coursier: $out]"
    else
      [ $code = 0 ] && [ "$out" = "stand-in x" ] && [ "$(ls -A "$wd/places/teq/bin/$wsha1")" = "teq-9.9.9-$wclass.exe" ] && [ -f "$wd/places/coursier/$at" ] || missed="$missed [$url: $out]"
    fi
    wkept || missed="$missed [$url: the working directory changed: $(ls -A "$wd/build" | LC_ALL=C sort | diff <(printf '%s\n' "$wlisting") - | tr '\n' ' ')]"
  done < tests/support/coursier-files.txt
  # A URL's percent sign is the cache's %25: its copy at the URL's own spelling is not taken, and the fetch then
  # refused (no curl.exe) leaves no file.
  rm -rf "$wd/places" && mkdir -p "$wd/places/coursier/https/repo.invalid/a%20b" && cp "$wd/stand-in.exe" "$wd/places/coursier/https/repo.invalid/a%20b/teq.exe"
  wlock 9.9.9 "https://repo.invalid/a%20b/teq.exe $wsha1 $wsize"
  out=$(WLAUNCHER=hashed.cmd WCOURSIER=places/coursier wlaunch places/teq /c echo stand-in x)
  code=$?
  wkept
  kept=$?
  if [ -z "$missed" ] && [ $cases -gt 0 ] && [ "$(grep -c '^type "' "$wd/build/hashed.cmd")" = 2 ] && [ $code = 1 ] && [ $kept = 0 ] &&
    [ -z "$(ls -A "$wd/places/teq/bin/$wsha1" 2> /dev/null)" ]; then
    pass "teq.cmd (wine): coursier's copy of each URL of tests/support/coursier-files.txt ($cases) found at coursier's place alone and run, none for a URL coursier refuses; the working directory's files named as the launcher's variables kept, the partial file gone, across each"
  else
    fail "teq.cmd (wine), coursier's places:$missed; the unescaped place ($code, working directory kept: $kept): $out"
  fi
  env WINEPREFIX="$wprefix" wineserver -k 2> /dev/null
else
  echo "task: note: no wine here, teq.cmd not run"
fi

[ -d integrations/vite/node_modules/yaml ] && [ -d integrations/vite/node_modules/vite ] || timeout 180 npm --prefix integrations/vite install --legacy-peer-deps --prefer-offline --no-audit --no-fund > "$work/vite-npm.log" 2>&1 || fail "vite-plugin-teq: npm install in integrations/vite: $(tail -3 "$work/vite-npm.log")"
if timeout 60 node integrations/vite/test.mjs > "$work/vite.out" 2>&1; then pass "vite-plugin-teq reads the export and finds the binary it pins (integrations/vite/test.mjs)"; else fail "vite-plugin-teq: $(grep FAIL "$work/vite.out" || tail -5 "$work/vite.out")"; fi
if timeout 120 node integrations/vite/test-dev.mjs > "$work/vite-dev.out" 2>&1; then pass "vite-plugin-teq swaps and reloads on vite's dev server with teq replaced (integrations/vite/test-dev.mjs)"; else fail "vite-plugin-teq dev: $(grep FAIL "$work/vite-dev.out" || tail -5 "$work/vite-dev.out")"; fi
# The parallel typer's vite loop (bench/ptyper-vite-loop.mjs) over web's export: each step's answer, the error's
# failing, the body edits incremental.
web_export 0.1.7-check.1 a a
rm -f "$work/vite-loop.jsonl"
if timeout 120 node bench/ptyper-vite-loop.mjs "$w" web 1 "$w/web/src/web/Main.scala" "$work/vite-loop.jsonl" > "$work/vite-loop.out" 2>&1 &&
  [ "$(python3 -c 'import json, sys; print(" ".join(f"{l["step"]}:{l["ok"]}:{l["incremental"]}" for l in map(json.loads, open(sys.argv[1]))))' "$work/vite-loop.jsonl")" = "first:True:False edit:True:True error:False:True recovery:True:True added:True:False removed:True:False" ]; then
  pass "bench/ptyper-vite-loop.mjs: the vite plugin's session over a project of teq.lock, its six steps answered"
else
  fail "bench/ptyper-vite-loop.mjs: $(cat "$work/vite-loop.out" "$work/vite-loop.jsonl" 2> /dev/null | tail -8)"
fi

# The source version of each module (docs/COMPATIBILITY.md, "The source version"): a closure whose module legacy
# (`-source 3.0-migration`, `given` an identifier) has the root src and its dependent modern (at the default, a given
# declared) the root src/modern inside it; the resident (`compile`) and the JavaScript build (`build`) type each file
# under the innermost root's module's version, the default's included (`Export::source_args`).
nv=$work/nested-versions
mkdir -p "$nv/src/modern"
printf 'object Legacy { val given = 1 }\n' > "$nv/src/Legacy.scala"
printf 'object Modern { given Int = Legacy.`given`; def main(args: Array[String]): Unit = println(summon[Int]) }\n' > "$nv/src/modern/Modern.scala"
cat > "$nv/teq.lock" <<'LOCK'
teq: 0.1.8
format: 1
binaries: {}
inputs:
  files: {}
  sha256: e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
jars: {}
java:
  outputVersion: 17
projects:
  legacy:
    base: .
    configurations:
      compile:
        classpath: []
        flags:
          source: 3.0-migration
        generators: []
        mainClasses: []
        resources: []
        sources:
          - src
    description:
      excludes: []
      out: build-legacy
      sources:
        - src
    platform: js
    scalaVersion: 3.8.4
  modern:
    base: .
    configurations:
      compile:
        classpath:
          - {configuration: compile, project: legacy}
        flags: {}
        generators: []
        mainClasses:
          - Modern
        resources: []
        sources:
          - src/modern
    description:
      excludes: []
      out: build-modern
      sources:
        - src
        - src/modern
    platform: js
    scalaVersion: 3.8.4
repositories: []
LOCK
nv_compile=$(cd "$nv" && timeout 150 "$TEQ" compile modern 2>&1); nv_code=$?
nv_build=$(cd "$nv" && timeout 150 "$TEQ" build modern -o "$nv/out.js" 2>&1) && nv_run=$(timeout 30 node "$nv/out.js" 2>&1)
(cd "$nv" && timeout 60 "$TEQ" stop > /dev/null 2>&1)
if [ $nv_code = 0 ] && [ "${nv_run:-}" = 1 ] && [[ "$nv_compile" == *"src/Legacy.scala:1:21: "*"given is now a keyword"* ]] && [[ "$nv_compile" != *Modern.scala* ]]; then
  pass "source versions by module: legacy's root under 3.0-migration, modern's root nested in it at the default, through the resident and the JavaScript build"
else
  fail "source versions by module, a nested root ($nv_code): $nv_compile $nv_build ${nv_run:-}"
fi

[ $status = 0 ] && echo "task: all passed"
exit $status
