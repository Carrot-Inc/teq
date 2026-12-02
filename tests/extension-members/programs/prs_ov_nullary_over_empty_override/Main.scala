trait P:
  def f(): Int = 1
class C extends P:
  override def f: Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b.f)
    println(a.f())
