package p
class A:
  extension (x: Int) private[p] def f: Int = x+10
class B extends A:
  extension (x: String) private[p] def f: Int = 90
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
