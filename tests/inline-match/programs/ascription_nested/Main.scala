import scala.compiletime.erasedValue
inline def tag[T](x: T): String = inline erasedValue[T] match
 case _: Int => "int"
 case _ => "other"
inline def f(inline x: Int): String =
 val y = (x: Any)
 tag(y)
object Main:
 def main(args: Array[String]): Unit = println(f(1))
