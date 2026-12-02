trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x * y
trait Tag
class C extends B with Tag

object Main:
  def main(args: Array[String]): Unit =
    val a: A & Tag = new C
    println(a.f(3)(2))
