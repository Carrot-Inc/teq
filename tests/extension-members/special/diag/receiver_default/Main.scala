class C:
  extension (x: Int = 3) def f: Int = x+10
object Main:
  def main(args: Array[String]): Unit =
    println(new C().f())
