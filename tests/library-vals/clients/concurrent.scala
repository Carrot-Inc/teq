package fixtures.concurrent

object Main {
  def main(args: Array[String]): Unit = {
    Stock.touch()
    println(Stock.ready != null)
  }
}
