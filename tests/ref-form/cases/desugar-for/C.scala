package p

class C {
  def take(v: List[Int]): List[Int] = v
  val rhs: List[Int] = for (a <- List(1)) yield a
  val arg: List[Int] = take(for (a <- List(1)) yield a)
}
