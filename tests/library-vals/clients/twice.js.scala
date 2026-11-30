package fixtures.twice

object Main {
  def main(args: Array[String]): Unit = {
    println(scala.scalajs.js.Dynamic.global.String(Twice.a.asInstanceOf[scala.scalajs.js.Any]).asInstanceOf[String])
  }
}
