package reads.r082

object Main {
  def main(args: Array[String]): Unit = {
    val v = scala.concurrent.ExecutionContext.global
    println(v != null)
  }
}
