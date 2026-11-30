package overloadedlayout

object Use:
  type Nested[T] = Array[Array[T]]
  def read(owner: Outer, actual: Outer, xs: Nested[Int]): Outer =
    new owner.Inner[Nested](actual, xs).prefix
