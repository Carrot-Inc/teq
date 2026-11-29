import dotty.tools.dotc.Main
import dotty.tools.dotc.reporting.StoreReporter
import java.nio.file.{Files, Path}
import scala.util.Using
import scala.io.Source

@main def accessOracle(jobs: String): Unit =
  Using.resource(Source.fromFile(jobs)) { source =>
    for line <- source.getLines() do
      val Array(dir, cp, sources*) = line.split('\t'): @unchecked
      val work = Path.of(dir)
      val classes = Files.createDirectory(work.resolve("scalac"))
      val reporter = new StoreReporter()
      Main.process((Seq("-color:never", "-classpath", cp, "-d", classes.toString) ++ sources).toArray, reporter)
      Files.writeString(work.resolve("scalac-errors"), reporter.allErrors.sortBy(_.pos.start).map(_.message).mkString("\n"))
  }
