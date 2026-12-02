trait A:
  extension (x: String) def f: Int = if x == null then 10 else 11
class B extends A:
  extension (x: String) override def f: Int = if x == null then 20 else 21
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(null))
    println(a.f("x"))
