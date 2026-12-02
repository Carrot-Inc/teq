object X:
  extension (x: Int) def apply: Int = x+10
object Main:
  def main(args: Array[String]): Unit =
    println(X(2))
