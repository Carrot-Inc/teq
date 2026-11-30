// observe js ps32_46.Main
package ps32_46
trait H { type T <: Char; def f: T }
object Main {
  def use(h: H): Int = h.f.toInt
  def main(args: Array[String]): Unit = println(use(new H { type T = Char; def f = 'A' }))
}
