package p

class C {
  def take(v: List[Int]): List[Int] = v
  val rhs: List[Int] = List(1).map(O.inc)
  val arg: List[Int] = take(List(1).map(O.inc))
}
