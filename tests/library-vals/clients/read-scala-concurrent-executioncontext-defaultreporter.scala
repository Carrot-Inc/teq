package reads.r081

object Main {
  def main(args: Array[String]): Unit = {
    val v = scala.concurrent.ExecutionContext.defaultReporter
    println(v != null)
  }
}
