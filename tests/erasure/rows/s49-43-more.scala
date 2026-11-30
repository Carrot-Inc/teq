// observe js ps49_43_more.Main
package ps49_43_more
trait H { type T }
class C(val h: H) { def length(x: Any): Int = x.asInstanceOf[Array[h.T]].length }
object Main {
  def main(args: Array[String]): Unit =
    try println(new C(new H { type T = Char }).length("wrong"))
    catch { case _: Throwable => println("failed") }
}
