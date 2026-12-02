import scala.scalajs.js
import scala.scalajs.js.annotation.JSExport
class B:
  def g(x: Int): Int = x + 1
  def callG: Int = g(1)
class C extends B:
  @JSExport override def g(x: Int): Int = x + 100
object Main:
  def main(args: Array[String]): Unit =
    val c = new C
    println(c.callG)
    println(c.asInstanceOf[js.Dynamic].g(2))
