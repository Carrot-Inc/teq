object Main:
  def input(xs: List[Int]): List[Int] = { println("input"); xs }
  def pair(xs: List[Int]): Unit = input(xs) match
    case Seq(a, b) => println(a); println(b)
    case _ => println("no pair")
  def tail(xs: List[Int]): Unit = input(xs) match
    case List(x, rest*) => println(x); println(rest.length)
    case _ => println("empty")
  def main(args: Array[String]): Unit =
    pair(List(2, 3))
    pair(List(1))
    tail(List(4, 5, 6))
