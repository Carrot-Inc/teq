class P:
  def name: String = "P"
  def f(x: Int): P = this
class C extends P:
  override def name: String = "C"
  override def f(x: Int): C = this
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f(0).name)
    println(a.f(0).name)
