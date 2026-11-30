import scala.compiletime.erasedValue
inline def f: String = inline (erasedValue[Int], "ok") match
 case (_, s) => s
object Main:
 def main(args: Array[String]): Unit = println(f)
