import scala.compiletime.*
object Main:
 def main(args: Array[String]): Unit =
  println(constValueTuple[(1, "x", true)])
  given Int = 7
  given String = "s"
  println(summonAll[(Int, String)])
  println(summonInline[Int])
  println(codeOf(1 + 2))
  println((1, "x").size)
