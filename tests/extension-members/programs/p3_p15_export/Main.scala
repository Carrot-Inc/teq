trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x * y
class Wrap(val a: A):
  export a.f

object Main:
  def main(args: Array[String]): Unit =
    val w = new Wrap(new B)
    println(w.f(3)(2))
