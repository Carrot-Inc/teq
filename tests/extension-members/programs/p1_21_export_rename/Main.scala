trait A:
  extension (x: Int) def f: Int = 10
class B extends A:
  extension (x: Int) override def f: Int = 20
class C(val a: A):
  export a.{f as g}
object Main:
  def main(args: Array[String]): Unit =
    val c = new C(new B)
    println(c.g(3))
