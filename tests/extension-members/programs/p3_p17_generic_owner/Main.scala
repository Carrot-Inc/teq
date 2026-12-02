trait A:
  extension (x: Int) def f(y: Int): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x * y
def run[T <: A](a: T): Int = a.f(3)(2)

object Main:
  def main(args: Array[String]): Unit =
    println(run(new B))
