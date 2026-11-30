case class C(xs: Int*)
object C:
  def apply(x: Int): C = new C(x)
@main def probe(): Unit = println(C(1, 2).xs.size)
