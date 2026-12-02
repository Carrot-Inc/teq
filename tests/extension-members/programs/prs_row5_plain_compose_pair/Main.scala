trait A:
  def compose[G](x: Int)(using o: Ordering[G]): Int = 1
  def compose[G](x: Int): Int = 2
class B extends A:
  override def compose[G](x: Int): Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    println(a.compose[Int](2))
    println(a.compose[Int](2)(using Ordering.Int))
