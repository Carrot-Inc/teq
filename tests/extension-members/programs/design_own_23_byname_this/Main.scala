class C:
  extension (x: Int) def f: Int = x+10
  def twice(x: => Int): Int = x+x
  def go: Int = twice(this.f(2))
object Main:
  def main(args: Array[String]): Unit =
    println(new C().go)
