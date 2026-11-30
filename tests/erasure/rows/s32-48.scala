// observe js ps32_48.Main
package ps32_48
class V(val i: Int) extends AnyVal
object Main {
  def id[A](x: A): A = x
  def f(v: V): Int = id(v).i
  def main(args: Array[String]): Unit = println(f(new V(7)))
}
