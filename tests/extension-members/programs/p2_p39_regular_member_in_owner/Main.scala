trait A:
  def f: Int = 99
  extension (x: Int) def f: Int = x+10
class B extends A
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(2))
    println(a.f)
