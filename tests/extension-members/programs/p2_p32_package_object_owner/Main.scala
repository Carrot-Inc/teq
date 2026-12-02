package object pkg:
  extension (x: Int) def f: Int = x+20
object Main:
  def main(args: Array[String]): Unit =
    import pkg.*
    println(2.f)
