package object p:
  extension (x: Int) def f: Int = x + 10
object Main:
  def main(args: Array[String]): Unit =
    import p.*
    println(3.f)
