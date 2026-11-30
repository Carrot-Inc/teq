package fixtures.virtual_read

object Main {
  def main(args: Array[String]): Unit = {
    val child = new Child
    println(child.early)
    println(child.n)
  }
}
