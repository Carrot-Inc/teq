import scala.compiletime.erasedValue
inline def f[T](inline x: T): String = inline erasedValue[T] match
 case _: Int => "int"
 case _ => "other"
inline def outer(inline x: Int): String = f((x: Any))
object Main:
 def main(args: Array[String]): Unit = println(outer(1))
