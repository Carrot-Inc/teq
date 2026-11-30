// observe js ps49_43.Main
package ps49_43
trait H { type T }
class C(val h: H) { def f(x: Any) = x.asInstanceOf[Array[h.T]] }
object Main {
  def main(args: Array[String]): Unit = {
    val c = new C(new H { type T = Int })
    try println(c.f(Array(7)).length)
    catch { case _: ClassCastException => println("cast failed") }
  }
}
