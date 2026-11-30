import scala.compiletime.*
given Int = 7
object Main:
 def main(args: Array[String]): Unit = println(summonInline[Int])
