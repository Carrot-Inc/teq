package `java.lang` {
  trait Comparable
}
trait Base
class A extends Base with `java.lang`.Comparable { override def toString = "A" }
class B extends Base with `java.lang`.Comparable { override def toString = "B" }
object Main {
  def main(args: Array[String]): Unit = {
    val pick = args.length == 0
    val s = if (pick) new A else new B
    val t: `java.lang`.Comparable = s
    println(t.toString.length + 46)
  }
}
