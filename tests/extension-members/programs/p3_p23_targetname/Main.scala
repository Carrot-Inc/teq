import scala.annotation.targetName
trait A:
  extension (x: Int) @targetName("eff") def f(y: Int): Int = x+y
class B extends A:
  extension (x: Int) @targetName("eff") override def f(y: Int): Int = x*y
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(3)(2))
