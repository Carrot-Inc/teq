trait A:
  extension (x: Int) def f: Int = if x == 0 then 0 else (x-1).f + 1
class B extends A:
  extension (x: Int) override def f: Int = if x == 0 then 10 else super.f(x)
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
