import scala.scalajs.js
import scala.scalajs.js.annotation.JSExport
class C:
  extension (x: Int)
    @JSExport("publicF") def f(y: Int): Int = x+y
object Main:
  def main(args: Array[String]): Unit =
    val c = new C
    println(c.f(2)(3))
    println(c.asInstanceOf[js.Dynamic].publicF(2, 3))
