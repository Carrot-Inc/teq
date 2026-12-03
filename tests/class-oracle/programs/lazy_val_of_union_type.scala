package p26
trait T
class A extends T
class B extends T
class C(x: A | B):
  lazy val f: A | B = x
object Main:
  def main(args: Array[String]): Unit = println(new C(new A).f.isInstanceOf[A])
