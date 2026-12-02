import scala.scalajs.js
import scala.scalajs.js.annotation.JSExport
class C:
  @JSExport def f(x: Int)(y: Int): Int = x + y
  @JSExport def f(x: String)(y: Int): Int = x.length * 100 + y
object Main:
  def main(args: Array[String]): Unit =
    val c = new C
    println(c.f(2)(3))
    println(c.f("ab")(3))
    println(c.asInstanceOf[js.Dynamic].f(2, 3))
    println(c.asInstanceOf[js.Dynamic].f("ab", 3))
