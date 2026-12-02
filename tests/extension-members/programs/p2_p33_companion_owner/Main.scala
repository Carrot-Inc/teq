class A
object A:
  extension (x: A) def f: Int = 22
object Main:
  def main(args: Array[String]): Unit =
    println((new A).f)
