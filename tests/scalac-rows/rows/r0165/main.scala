import scala.compiletime.erasedValue
transparent inline def tag[T](x: T): String = inline erasedValue[T] match
  case _: Double => "Double"
  case _ => "other"
def pick[T <: Int | Double](a: T, b: T): T = a
@main def run(): Unit = println(tag(pick(1, 2.0)))
