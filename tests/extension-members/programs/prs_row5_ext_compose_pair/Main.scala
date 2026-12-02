trait A:
  extension (x: Int) def compose[G](using o: Ordering[G]): Int = 1
  extension (x: Int) def compose[G]: Int = 2
class B extends A:
  extension (x: Int) override def compose[G]: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    import a.*
    println(2.compose[Int])
    println(2.compose[Int](using Ordering.Int))
