import scala.scalajs.js
import scala.scalajs.js.annotation.JSExportAll
@JSExportAll
class C:
  def f(x: Int)(y: Int): Int = x + y
object Main:
  def main(args: Array[String]): Unit =
    println(new C().asInstanceOf[js.Dynamic].f(2, 3))
