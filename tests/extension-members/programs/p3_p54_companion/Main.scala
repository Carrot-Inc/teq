trait A
object A:
  extension (x: A) def f: Int = 13
class B extends A
object Main:
  def main(args: Array[String]): Unit = println(new B().f)
