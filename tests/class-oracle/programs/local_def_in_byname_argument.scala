package p04
object Main:
  def use(x: => Int): Int = x
  def f(n: Int): Int =
    def local(x: Int): Int = n + x
    use(local(2))
  def main(args: Array[String]): Unit = println(f(3))
