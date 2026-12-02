trait A:
  def +:(y: String)(x: Int): Int = 10
class B extends A:
  extension (x: Int) def +:(y: String): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.+:("s")(2))
