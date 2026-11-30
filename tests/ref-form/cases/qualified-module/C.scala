package p

class C {
  def take(v: p.O.type): p.O.type = v
  val rhs: p.O.type = p.O
  val arg: p.O.type = take(p.O)
}
