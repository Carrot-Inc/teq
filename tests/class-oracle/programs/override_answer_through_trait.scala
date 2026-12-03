package p27
class A:
  def x: Int = 0
trait T extends A:
  override val x: Int = 23
class C extends A, T
object Main:
  def main(args: Array[String]): Unit = {val a: A = new C; println(a.x)}
