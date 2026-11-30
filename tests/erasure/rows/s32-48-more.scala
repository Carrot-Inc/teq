// observe calls ps32_48_more.Probe focus
package ps32_48_more
class V[A](val value: A) extends AnyVal
class Probe {
  def id[A](a: A): A = a
  def focus(v: V[Char]): Int = id(v).value.toInt
}
