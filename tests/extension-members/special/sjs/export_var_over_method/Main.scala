import scala.scalajs.js
import scala.scalajs.js.annotation.JSExport
class B:
  def g: Int = 1
  def callG: Int = g
class C extends B:
  @JSExport("g") var h: Int = 50
object Main:
  def main(args: Array[String]): Unit =
    val c = new C
    println(c.callG)
    c.asInstanceOf[js.Dynamic].g = 7
    println(c.h)
