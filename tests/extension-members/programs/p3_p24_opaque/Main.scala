object API:
  opaque type Num = Int
  def num(x: Int): Num = x
  trait A:
    extension (x: Num) def f: Int = x + 1
  class B extends A:
    extension (x: Num) override def f: Int = x + 2
object Main:
  def main(args: Array[String]): Unit =
    val a: API.A = new API.B
    println(a.f(API.num(3)))
