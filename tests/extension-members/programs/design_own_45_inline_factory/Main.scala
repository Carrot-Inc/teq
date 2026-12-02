trait A:
  extension (x: Int) def f: Int = 10
inline def factory(n: Int): A =
  class C extends A:
    extension (x: Int) override def f: Int = n+x
  new C
object Main:
  def main(args: Array[String]): Unit =
    val a = factory(10); println(a.f(2))
