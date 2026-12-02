trait A:
  extension [T <: java.lang.Number](x: T) def f: Int = 10
class B extends A:
  extension [T <: CharSequence](x: T) def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val b = new B; import b.*; println(java.lang.Integer.valueOf(3).f); println("s".f)
