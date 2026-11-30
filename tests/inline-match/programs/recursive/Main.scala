import scala.compiletime.*
inline def size[T <: Tuple]: Int = inline erasedValue[T] match
 case _: EmptyTuple => 0
 case _: (h *: t) => 1 + size[t]
inline def held[T <: Tuple]: Int =
 summonFrom { case x: ValueOf[t] if constValue[t] == 0 => (); case _ => () }
 inline erasedValue[T] match
  case _: EmptyTuple => 0
  case _: (h *: t) => 1 + held[t]
object Main:
 def main(args: Array[String]): Unit =
  println(size[(Int, String, Boolean)])
  println(held[(Int, String, Boolean)])
