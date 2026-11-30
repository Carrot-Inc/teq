import scala.compiletime.erasedValue
inline def f: Int = inline erasedValue[1] match
 case n: Int => n
object Main:
 def main(args: Array[String]): Unit = println(f)
