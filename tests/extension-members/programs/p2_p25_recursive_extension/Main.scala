trait A:
  extension (x: Int) def f: Int = if x == 0 then 1 else (x-1).f + 1
class B extends A
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(4))
