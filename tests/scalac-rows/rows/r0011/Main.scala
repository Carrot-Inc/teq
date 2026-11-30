class Base { def f(x: Int): String = "base" }
trait T extends Base { override def f(x: Int): String = "trait" }
class C extends Base with T { def f(x: String): String = "own" }
object Main { def main(args: Array[String]): Unit = {
  val c = new C
  println(c.f(1))
  println(c.f("s"))
} }
