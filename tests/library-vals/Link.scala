import java.nio.file.{Files, Path}
import org.scalajs.linker.{PathIRContainer, PathOutputDirectory, StandardImpl}
import org.scalajs.linker.interface.{ModuleInitializer, StandardConfig}
import org.scalajs.logging.NullLogger
import scala.concurrent.{Await, Future}
import scala.concurrent.ExecutionContext.Implicits.global
import scala.concurrent.duration.*
import scala.jdk.CollectionConverters.*

object Link {
  def main(args: Array[String]): Unit = {
    val inventory = Path.of(args(0))
    val jars = args.drop(1).map(s => Path.of(s)).toList
    val cache = StandardImpl.irFileCache().newCache
    def await[A](task: Future[A]): A = Await.result(task, 90.seconds)
    val (standardLibrary, _) = await(PathIRContainer.fromClasspath(jars))
    for (row <- Files.readAllLines(inventory).asScala) {
      val fields = row.split("\t").toList
      val output = Files.createDirectory(Path.of(fields.head))
      val main = ModuleInitializer.mainMethodWithArgs(fields(1), "main")
      val (program, _) = await(PathIRContainer.fromClasspath(fields.drop(2).map(s => Path.of(s))))
      val ir = await(cache.cached(program ++ standardLibrary))
      val linker = StandardImpl.linker(StandardConfig().withOptimizer(true))
      await(linker.link(ir, List(main), PathOutputDirectory(output), NullLogger))
    }
  }
}
