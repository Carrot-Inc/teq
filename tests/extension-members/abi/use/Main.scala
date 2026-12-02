import abiup.*
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3))
    println(a.f("hi"))
