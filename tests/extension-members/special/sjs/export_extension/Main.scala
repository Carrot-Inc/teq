import scala.scalajs.js
import scala.scalajs.js.annotation.JSExport
class C:
  extension (x: Int)
    @JSExport def f(y: Int): Int = x+y
object Main:
  def main(args: Array[String]): Unit =
    println(new C().asInstanceOf[js.Dynamic].f(2, 3))
