package arrayoverload

object O:
  def f(s: String): Int = 1
  def f[T <: AnyRef](xs: Array[T]): Int = 2
