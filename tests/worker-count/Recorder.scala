import dotty.tools.dotc.Main
import dotty.tools.dotc.reporting.StoreReporter
import java.io.{ByteArrayOutputStream, PrintStream}
import java.net.URLClassLoader
import java.nio.charset.StandardCharsets.UTF_8
import java.nio.file.{Files, Path}
import scala.util.Using

@main def recordWorkerCount(library: String, work: String, sources: String*): Unit =
  for source <- sources do
    val path = Path.of(source)
    val cell = Files.createDirectory(Path.of(work, path.getFileName.toString.stripSuffix(".scala")))
    val classes = Files.createDirectory(cell.resolve("classes"))
    val reporter = new StoreReporter()
    Main.process(Array("-color:never", "-classpath", library, "-d", classes.toString, source), reporter)
    if reporter.hasErrors then
      // scalac's exit status 1 and its first error whole: its line, its zero-based column, then its message's lines.
      val error = reporter.allErrors.head
      require(error.pos.exists && Path.of(error.pos.source.file.path) == path, error.message)
      Files.writeString(cell.resolve("refused"), s"${error.pos.line + 1}:${error.pos.column}\n${error.message}")
    else
      Using.resource(new URLClassLoader(Array(classes.toUri.toURL), classOf[StoreReporter].getClassLoader)) { loader =>
        val main = loader.loadClass("main").getMethod("main", classOf[Array[String]])
        val bytes = new ByteArrayOutputStream()
        Using.resource(new PrintStream(bytes, true, UTF_8)) { output =>
          Console.withOut(output)(main.invoke(null, Array.empty[String]))
        }
        Files.writeString(cell.resolve("output"), bytes.toString(UTF_8))
      }
