
object Main:
  def main(args: Array[String]): Unit =
    val offset = 20
    trait A:
      extension (x: Int) def f: Int = x + offset
    class B extends A
    val a: A = new B
    println(a.f(2))
