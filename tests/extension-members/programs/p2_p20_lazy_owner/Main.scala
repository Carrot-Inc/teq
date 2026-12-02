trait A:
  extension (x: Int) def f: Int = 1
class B extends A:
  extension (x: Int) override def f: Int = x+20
object Main:
  def main(args: Array[String]): Unit =
    lazy val a: A = { println("init"); new B }
    println(a.f(2))
    println(a.f(3))
