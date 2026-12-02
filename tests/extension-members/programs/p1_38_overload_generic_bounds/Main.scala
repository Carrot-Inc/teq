trait A:
  extension [T <: java.lang.Number](x: T) def f: Int = 10
class B extends A:
  extension [T <: CharSequence](x: T) def f: Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(java.lang.Integer.valueOf(3)))
