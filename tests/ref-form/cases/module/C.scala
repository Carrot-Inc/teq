package p

class C {
  def take(v: O.type): O.type = v
  val rhs: O.type = O
  val arg: O.type = take(O)
}
