package curriedpriors

class C(val i: Int)(n: => Int = i * 2):
  def value: Int = n
object Api:
  def f(x: Int, y: Long)(n: => Long = x + y): Long = n
