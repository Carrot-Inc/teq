package p

class C {
  def take(v: O.Inner.type): O.Inner.type = v
  val rhs: O.Inner.type = O.Inner
  val arg: O.Inner.type = take(O.Inner)
}
