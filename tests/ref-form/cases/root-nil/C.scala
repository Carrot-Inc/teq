package p

class C {
  def take(v: Nil.type): Nil.type = v
  val rhs: Nil.type = Nil
  val arg: Nil.type = take(Nil)
}
