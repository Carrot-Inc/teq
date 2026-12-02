trait A:
  extension (x: Int) def f: Int = x+10
trait B:
  extension (x: String) def f: Int = 20
class C extends A with B
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new C
    println(a.f(2))
