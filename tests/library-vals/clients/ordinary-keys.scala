package fixtures.ordinary_keys

import scala.scalajs.js
object Main {
  def main(args: Array[String]): Unit = {
    println(js.Object.keys((new Ordinary).asInstanceOf[js.Object]).mkString(","))
  }
}
