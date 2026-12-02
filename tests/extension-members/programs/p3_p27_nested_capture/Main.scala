class Outer(val k: Int):
  trait A:
    extension (x: Int) def f: Int = x
  class B extends A:
    extension (x: Int) override def f: Int = x+k
  def run: Int =
    val a: A = new B
    a.f(3)
object Main:
  def main(args: Array[String]): Unit =
    println(new Outer(40).run)
