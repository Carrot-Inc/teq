enum E:
  case One, Two
  extension (x: Int) def f: Int = x+ordinal
object Main:
  def main(args: Array[String]): Unit =
    println(E.Two.f(2))
