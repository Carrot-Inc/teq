trait A:
  extension (x: Int) def f: Int = 10
class C extends A:
  given n: Int = 4
  extension (x: Int) override def f: Int = 20
object Main:
  def main(args: Array[String]): Unit =
    val c = new C; import c.given; println(summon[Int]); import c.*; println(2.f)
