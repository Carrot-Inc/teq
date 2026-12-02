import scala.annotation.targetName
trait A:
  extension (x: List[Int]) @targetName("ints") def f: Int = 11
  extension (x: List[String]) @targetName("strings") def f: Int = 22
class B extends A:
  extension (x: List[String]) @targetName("strings") override def f: Int = 44
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(List(1)))
    println(a.f(List("a")))
