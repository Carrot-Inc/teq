package scala.reflect {
  trait Enum { def n: Int }
}
trait Base { def b: Int = 7 }
class A extends Base with scala.reflect.Enum { def n = 1 }
class B extends Base with scala.reflect.Enum { def n = 2 }
object Main {
  def main(args: Array[String]): Unit = {
    val q = if (args.length == 0) new A else new B
    val p: scala.reflect.Enum = q
    println(p.n)
  }
}
