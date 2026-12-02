trait A:
  extension (x: Int) def f: Int = 1
class B extends A:
  extension (x: String) inline def f: Int = 2
object Main:
  def main(args: Array[String]): Unit =
    println(classOf[B].getDeclaredMethods.map(_.getName).count(_ == "f"))
    println((new B).f(1))
