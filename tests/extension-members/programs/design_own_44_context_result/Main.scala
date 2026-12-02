trait A:
  extension (x: Int) def f: String ?=> Int
class B extends A:
  extension (x: Int) def f: String ?=> Int = x+summon[String].length
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B; println(a.f(2)(using "abc"))
