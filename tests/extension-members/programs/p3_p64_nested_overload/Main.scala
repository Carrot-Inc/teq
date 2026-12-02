class Outer(val k: Int):
  trait A:
    extension (x: Int) def f: Int = x+k
  class B extends A:
    extension (x: String) def f: Int = 90
  def run: Int =
    val a: A = new B
    a.f(3)
object Main:
  def main(args: Array[String]): Unit = println(new Outer(10).run)
