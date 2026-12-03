package p10
object Main:
  def f(n: Int): Int = n match
    case x if (() => x > 0)() => x
    case _ => 0
  def main(args: Array[String]): Unit = println(f(13))
