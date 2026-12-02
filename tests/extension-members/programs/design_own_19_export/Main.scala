class C:
  extension (x: Int) def f(y: Int): Int = x+y
class D:
  val c = new C
  export c.*
object Main:
  def main(args: Array[String]): Unit =
    val d = new D; println(d.f(2)(3)); import d.*; println(2.f(3))
