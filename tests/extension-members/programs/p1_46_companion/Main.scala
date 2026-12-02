trait A
object A:
  extension (x: Int) def f: Int = x + 10
object Main:
  def main(args: Array[String]): Unit =
    import A.*
    println(3.f)
