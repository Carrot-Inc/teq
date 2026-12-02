class A:
  extension (x: Int) def f(y: Int): Int = 1
class B extends A:
  override def f(x: Int)(y: Int): Int = 2
