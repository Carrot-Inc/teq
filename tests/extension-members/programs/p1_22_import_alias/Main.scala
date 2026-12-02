trait A:
  extension (x: Int) def f: Int = 10
class B extends A:
  extension (x: Int) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    import a.{f as g}
    println(3.g)
