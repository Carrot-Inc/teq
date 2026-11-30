package fixtures.purity

object Main {
  def main(args: Array[String]): Unit = {
    Holder.touch()
    println("hello")
  }
}
