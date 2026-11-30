import scala.compiletime.erasedValue
transparent inline def widened(inline x: Int) = (x: Any)
transparent inline def tag[T](x: T): String = inline erasedValue[T] match
  case _: Int => "Int"
  case _ => "other"
@main def run(): Unit = println(tag(widened(1)))
