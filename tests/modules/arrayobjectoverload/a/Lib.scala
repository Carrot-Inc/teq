package arrayobjectoverload

object O:
  def f(s: String): Int = 1
  def f[T <: AnyRef](xs: Array[T]): Int = 2
  def f(o: Object): Int = 3
