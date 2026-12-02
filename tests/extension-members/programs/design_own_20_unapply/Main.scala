object X:
  extension (x: Int) def unapply: Option[Int] = Some(x+10)
object Main:
  def main(args: Array[String]): Unit =
    2 match { case X(n) => println(n); case _ => println(0) }
