import scala.compiletime.*
inline def f[T]: String = inline erasedValue[T] match
 case _: (h *: t) => "tuple"
 case _ => "other"
object Main:
 def main(args: Array[String]): Unit = println(f[(Int, String)])
