package scala2lib

class PrimitiveBound {
  def first(xs: Array[Int]): Int = 99
  def first[T <: Int](xs: Array[T]): Int = xs(0)
}
