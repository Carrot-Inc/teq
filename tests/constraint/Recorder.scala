// The constraint suite's scalac 3.8.4 driver: one compiler JVM compiles every job of a jobs file in turn and, where a
// job asks, runs the program's main in-process. A job line: id, out dir, classpath, options (each tab-separated,
// options space-separated), then the sources. Per job it writes <out dir>/scalac.json: the exit (1 when an error was
// reported, 3 when the compiler threw: its exception recorded), every diagnostic (severity, file name, the span start's line and column, both 1-based, the message's
// code, its text whole) and, for a `run` job, the main class and what its main printed. The products go to
// <out dir>/classes.
import dotty.tools.dotc.Main
import dotty.tools.dotc.core.Contexts.Context
import dotty.tools.dotc.interfaces.Diagnostic.{ERROR, INFO, WARNING}
import dotty.tools.dotc.reporting.{Diagnostic, Reporter}
import java.io.{ByteArrayOutputStream, PrintStream}
import java.lang.reflect.Modifier
import java.net.URLClassLoader
import java.nio.charset.StandardCharsets.UTF_8
import java.nio.file.{Files, Path}
import scala.collection.mutable.ListBuffer
import scala.jdk.CollectionConverters.*
import scala.util.Using

class Collecting extends Reporter:
  val all = ListBuffer[Diagnostic]()
  def doReport(d: Diagnostic)(using Context): Unit = all += d

def quote(s: String): String =
  val b = StringBuilder("\"")
  s.foreach {
    case '"' => b ++= "\\\""
    case '\\' => b ++= "\\\\"
    case '\n' => b ++= "\\n"
    case '\r' => b ++= "\\r"
    case '\t' => b ++= "\\t"
    case c if c < ' ' => b ++= f"\\u${c.toInt}%04x"
    case c => b += c
  }
  (b += '"').toString

def mainClass(classes: Path): Option[String] =
  val names = Using.resource(Files.walk(classes))(_.iterator.asScala.toList)
    .filter(p => p.toString.endsWith(".class"))
    .map(p => classes.relativize(p).toString.stripSuffix(".class").replace('/', '.'))
    .sorted
  Using.resource(new URLClassLoader(Array(classes.toUri.toURL), classOf[Collecting].getClassLoader)) { loader =>
    names.find { n =>
      try
        val m = loader.loadClass(n).getMethod("main", classOf[Array[String]])
        Modifier.isStatic(m.getModifiers)
      catch case _: Throwable => false
    }
  }

def runMain(classes: Path, cp: Seq[String], name: String): String =
  val urls = (classes +: cp.filter(_.nonEmpty).map(Path.of(_))).map(_.toUri.toURL).toArray
  Using.resource(new URLClassLoader(urls, classOf[Collecting].getClassLoader)) { loader =>
    val bytes = new ByteArrayOutputStream()
    Using.resource(new PrintStream(bytes, true, UTF_8)) { out =>
      try Console.withOut(out)(loader.loadClass(name).getMethod("main", classOf[Array[String]]).invoke(null, Array.empty[String]))
      catch case e: java.lang.reflect.InvocationTargetException => out.print(s"<threw ${e.getCause.getClass.getName}>")
    }
    bytes.toString(UTF_8)
  }

@main def constraintRecorder(jobs: String): Unit =
  for line <- Files.readAllLines(Path.of(jobs), UTF_8).asScala if line.nonEmpty do
    val fields = line.split("\t", -1).toList
    val id :: out :: mode :: cp :: opts :: sources = fields: @unchecked
    val dir = Path.of(out)
    val classes = Files.createDirectories(dir.resolve("classes"))
    val reporter = Collecting()
    val options = opts.split(" ").filter(_.nonEmpty).toList
    val args = List("-color:never", "-classpath", cp, "-d", classes.toString) ++ options ++ sources
    // A crash of the compiler is an observation too: exit 3, its exception's class and message recorded.
    val crash =
      try
        Main.process(args.toArray, reporter)
        None
      catch case e: Throwable => Some(s"${e.getClass.getName}: ${e.getMessage}")
    val errors = reporter.all.exists(_.level == ERROR) || crash.nonEmpty
    val diags = reporter.all.toList.map { d =>
      val sev = d.level match
        case ERROR => "error"
        case WARNING => "warning"
        case _ => "info"
      val p = d.pos
      val (file, ln, col) =
        if p.exists then (Path.of(p.source.file.path).getFileName.toString, p.startLine + 1, p.startColumn + 1)
        else ("", 0, 0)
      val code = d.msg.errorId.errorNumber
      s"[${quote(sev)}, ${quote(file)}, $ln, $col, ${quote(if code >= 0 then f"E$code%03d" else "")}, ${quote(d.msg.message)}]"
    }
    val run =
      if mode == "run" && !errors then
        mainClass(classes) match
          case Some(name) => s"${quote(name)}, ${quote(runMain(classes, cp.split(java.io.File.pathSeparator).toSeq, name))}"
          case None => "null, null"
      else "null, null"
    val exit = if crash.nonEmpty then 3 else if errors then 1 else 0
    val json = s"{\"id\": ${quote(id)}, \"exit\": $exit, \"crash\": ${crash.map(quote).getOrElse("null")}, " +
      s"\"diagnostics\": [${diags.mkString(", ")}], " +
      s"\"main\": ${run.split(", ", 2)(0)}, \"output\": ${run.split(", ", 2)(1)}}\n"
    Files.writeString(dir.resolve("scalac.json"), json)
    println(s"$id $exit")
