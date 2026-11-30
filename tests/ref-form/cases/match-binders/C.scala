package p
case class P(i: Int)
class C {
  val rhs: Int = (P(1): Any) match {
    case P(i) if i > 5 => i
    case P(i) => i + 1
    case _ => 0
  }
}
