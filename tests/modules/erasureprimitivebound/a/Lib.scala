package erasureprimitivebound

class Lib {
  def first[T <: Int](xs: Array[T]): Int = xs(0)
}
