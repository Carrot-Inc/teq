package fixtures.exported_object

import scala.scalajs.js
object Main {
  def main(args: Array[String]): Unit = {
    println(js.Dynamic.global.VisibleStock.selectDynamic("unused"))
  }
}
