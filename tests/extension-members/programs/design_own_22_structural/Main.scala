import scala.reflect.Selectable.reflectiveSelectable
class C:
  extension (x: Int) def f: Int = x+10
object Main:
  def main(args: Array[String]): Unit =
    val c: { def f(x: Int): Int } = new C; println(c.f(2))
