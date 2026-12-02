//> using scala 3.8.4
//> using dep org.scala-lang::scala3-compiler:3.8.4
// tests/extension-members/scalac/Multi.scala: the extension-members table's scalac leg, scalac 3.8.4 over many programs
// in one JVM. Each program is a compilation of its own (dotty's Driver with a reporter that keeps each diagnostic as
// text), its classes in a directory of its own. Input: a TSV of `id <TAB> cwd <TAB> files (space-separated) <TAB> scalac
// flags (space-separated)`. Output <out root>/scalac.tsv, one line a program: `id <TAB> errors <TAB> warnings <TAB>
// outdir <TAB> diagnostics`, the diagnostics `line:col:level:E<id>:<first line of the message>` joined by ` || `, an E205
// whole (its lines joined by ` | `). Running the classes is the caller's (run.py, special.py).
//   scala-cli run tests/extension-members/scalac --server=false -- <cells.tsv> <out root> <classpath>
import dotty.tools.dotc.Driver
import dotty.tools.dotc.core.Contexts.*
import dotty.tools.dotc.reporting.{Diagnostic, Reporter, UniqueMessagePositions, HideNonSensicalMessages}
import dotty.tools.dotc.interfaces.Diagnostic.{ERROR, WARNING}
import java.nio.file.{Files, Paths}
import scala.collection.mutable.ListBuffer
import scala.io.Source

// As scalac's console reporter (ConsoleReporter): a diagnostic at a position one already took is hidden, and so is a
// nonsensical one beside an error.
class Keep extends Reporter with UniqueMessagePositions with HideNonSensicalMessages:
  val texts = ListBuffer[String]()
  var errors = 0
  var warnings = 0
  def doReport(d: Diagnostic)(using Context): Unit =
    val pos = if d.pos.exists then s"${d.pos.line + 1}:${d.pos.column + 1}" else "-"
    val lvl = if d.level == ERROR then { errors += 1; "error" } else if d.level == WARNING then { warnings += 1; "warning" } else "info"
    val idn = d.msg.errorId.errorNumber
    val msg = try d.msg.message catch case e: Throwable => s"<message failed: $e>"
    // Every line of the message, the continuation that says which error was chosen among them (RefChecks' order: a
    // final member's before an incompatible type's), joined as one field.
    val shown = msg.linesIterator.mkString(" | ")
    texts += s"$pos:$lvl:E$idn:${shown.replace('\t', ' ')}"

@main def multi(cells: String, outRoot: String, classpath: String): Unit =
  val out = new java.io.PrintWriter(Files.newBufferedWriter(Paths.get(outRoot, "scalac.tsv")))
  for line <- Source.fromFile(cells).getLines() if line.nonEmpty do
    val parts = line.split("\t", -1)
    val (id, cwd, files, flags) = (parts(0), parts(1), parts(2).split(" ").filter(_.nonEmpty), parts(3).split(" ").filter(_.nonEmpty))
    val dir = Paths.get(outRoot, "classes", id.replaceAll("[^A-Za-z0-9_.-]", "_"))
    Files.createDirectories(dir)
    val reporter = new Keep
    val args = Array("-d", dir.toString, "-classpath", classpath, "-color:never") ++ flags ++ files.map(f => Paths.get(cwd, f).toString)
    try
      new Driver().process(args, reporter)
      out.println(s"$id\t${reporter.errors}\t${reporter.warnings}\t$dir\t${reporter.texts.mkString(" || ")}")
    catch case e: Throwable =>
      out.println(s"$id\tcrash\t0\t$dir\t${e.toString.replace('\t', ' ').replace('\n', ' ')}")
    out.flush()
  out.close()
