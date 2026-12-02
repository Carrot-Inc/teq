trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x * y
class C extends A:
  extension (x: Int) override def f(y: Int): Int = x-y

object Main:
  def main(args: Array[String]): Unit =
    var a: A = new B
    def run: Int = a.f(3)(2)
    println(run)
    a = new C
    println(run)
