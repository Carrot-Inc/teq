trait TC[A]:
  extension (x: A) def f: Int = 10
trait TC2 extends TC[Int]:
  extension (x: Int) override def f: Int = 20
given TC2 = new TC2 {}
object Main:
  def main(args: Array[String]): Unit =
    val t: TC[Int] = summon[TC2]; import t.*; println(1.f)
