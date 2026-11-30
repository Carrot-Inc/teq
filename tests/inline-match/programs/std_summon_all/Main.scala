import scala.compiletime.*
given Int = 7
given String = "s"
object Main:
 def main(args: Array[String]): Unit = println(summonAll[(Int, String)])
