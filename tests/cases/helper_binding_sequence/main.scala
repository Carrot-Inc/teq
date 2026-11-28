object Main:
  def pair(xs: Seq[Int]): Int = xs match
    case Seq(a, b) => a + b
    case _ => 0

  def tail(xs: List[Int]): Int = xs match
    case List(x, rest*) => x + rest.length
    case _ => 0

  def main(args: Array[String]): Unit =
    println(pair(List(1, 2)))
    println(tail(List(4, 5, 6)))
