trait A:
  extension (x: Int) def f: Any = "a"
class B extends A:
  extension (x: Int) override def f: String = "b"
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
