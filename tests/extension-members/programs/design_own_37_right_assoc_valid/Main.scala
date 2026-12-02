trait A:
  extension (x: Int) def +:(y: String): Int = x+10
class B extends A:
  extension (x: Int) override def +:(y: String): Int = x+20
object Main:
  def main(args: Array[String]): Unit =
    val a: A = new B
    import a.*
    println(2 +: "z")
