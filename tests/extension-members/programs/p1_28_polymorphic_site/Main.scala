trait A:
  extension (x: Int) def f: Int = 10
class B extends A:
  extension (x: Int) override def f: Int = 20
class C extends A:
  extension (x: Int) override def f: Int = 30
object Calls:
  def call(a: A): Int = a.f(1)
object Main:
  def main(args: Array[String]): Unit =
    println(Calls.call(new B))
    println(Calls.call(new C))
    println(Calls.call(new B))
