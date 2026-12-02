class A:
  def f(x: Int)(y: Int): Int = 1
class B extends A:
  extension (x: Int) override def f(y: Int): Int = 2
