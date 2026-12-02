import scala.scalajs.js
class C extends js.Object:
  def g(x: Int): Int = x + 1
  def callG: Int = g(1)
class D extends C:
  override def g(x: Int): Int = x + 100
object Main:
  def main(args: Array[String]): Unit =
    val d = new D
    println(d.callG)
    println(d.asInstanceOf[js.Dynamic].g(2))
