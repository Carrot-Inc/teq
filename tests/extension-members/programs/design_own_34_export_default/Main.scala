trait A:
  extension (x: Int) def f(y: Int = 3): Int = x+y
class C extends A
class D:
  val c = new C
  export c.*
object Main:
  def main(args: Array[String]): Unit =
    println(new D().f(2)())
