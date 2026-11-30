package p

class C {
  def take(v: P): P = v
  val rhs: P = P(1)
  val arg: P = take(P(1))
}
