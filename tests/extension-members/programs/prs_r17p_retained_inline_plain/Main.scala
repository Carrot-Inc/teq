trait A:
  def f(x: Int): Int = 1
class B extends A:
  inline def f(x: String): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    println(classOf[B].getDeclaredMethods.map(_.getName).count(_ == "f"))
    println((new B).f(1))
