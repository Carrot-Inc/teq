trait P:
  def +(x: Int): Int = 1
class C extends P:
  override def +(x: Int): Int = 2
object Main:
  def main(args: Array[String]): Unit =
    val b = new C
    val a: P = b
    println(b + 0)
    println(a + 0)
