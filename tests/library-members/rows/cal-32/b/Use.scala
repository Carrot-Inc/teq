package curriedpriors

object Use:
  def construct(i: Int): Int = new C(i)().value
  def reordered(i: Int, l: Long): Long = Api.f(y = l, x = i)()
