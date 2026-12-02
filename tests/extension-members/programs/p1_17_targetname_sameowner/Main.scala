import scala.annotation.targetName
class A:
  extension (x: List[Int]) @targetName("fi") def f: Int = 10
  extension (x: List[String]) @targetName("fs") def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a = new A
    println(a.f(List(3)))
    println(a.f(List("s")))
