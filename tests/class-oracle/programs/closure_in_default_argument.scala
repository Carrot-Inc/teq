package p09
object Main:
  def f(g: () => Int = () => 12): Int = g()
  def main(args: Array[String]): Unit = println(f())
