package p

class C {
  def take(v: Int): Int = v
  val rhs: Int = (P(1): Any) match { case P(i) => i; case _ => 0 }
  val arg: Int = take((P(1): Any) match { case P(i) => i; case _ => 0 })
}
