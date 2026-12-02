trait TC[A]
object TC:
  extension (x: Int) def derived[A]: TC[A] = new TC[A] {}
case class C(n: Int) derives TC
object Main:
  def main(args: Array[String]): Unit =
    println(1)
