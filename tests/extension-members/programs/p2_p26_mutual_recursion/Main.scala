trait A:
  extension (x: Int)
    def f: Int = if x == 0 then 1 else (x-1).g + 1
    def g: Int = if x == 0 then 2 else (x-1).f + 1
class B extends A:
  extension (x: Int) override def g: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
