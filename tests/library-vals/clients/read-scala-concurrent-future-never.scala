package reads.r084

object Main {
  def main(args: Array[String]): Unit = {
    val v = scala.concurrent.Future.never
    println(v != null)
  }
}
