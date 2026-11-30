package fixtures.exported

import scala.scalajs.js
object Main {
  def main(args: Array[String]): Unit = {
    println((new Visible).asInstanceOf[js.Dynamic].selectDynamic("unused"))
  }
}
