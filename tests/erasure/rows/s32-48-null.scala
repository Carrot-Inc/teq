// observe js pabsprim.Main
package pabsprim
trait H { type C <: Char }
object Main {
  def empty[A]: A = null.asInstanceOf[A]
  def focus(h: H): Int = empty[h.C].toInt
  def main(args: Array[String]): Unit = println(focus(new H { type C = Char }))
}
