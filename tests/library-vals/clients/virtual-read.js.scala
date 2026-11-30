package fixtures.virtual_read

object Main {
  def main(args: Array[String]): Unit = {
    val child = new Child
    println(scala.scalajs.js.Dynamic.global.String(child.early.asInstanceOf[scala.scalajs.js.Any]).asInstanceOf[String])
    println(child.n)
  }
}
