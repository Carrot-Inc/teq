import scala.annotation.targetName
trait A:
  extension (x: List[Int]) @targetName("fi") def f: Int = 10
class B extends A:
  extension (x: List[String]) @targetName("fs") def f: Int = 99
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.f(List(3)))
