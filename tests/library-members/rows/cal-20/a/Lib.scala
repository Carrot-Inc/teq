package genericvalue

final class V[A](val value: A) extends AnyVal
object Api:
  def keep[A](v: V[A]): V[A] = v
  def asObject(v: V[String]): Object = v.value
