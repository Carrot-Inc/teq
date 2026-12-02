class A:
  extension (x: Int) def f: Int = 99
  def go: Int =
    extension (x: Int) def f: Int = 12
    2.f
object Main:
  def main(args: Array[String]): Unit = println((new A).go)
