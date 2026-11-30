import scala.compiletime.{erasedValue, summonFrom, constValue}
class *:[A, B]
transparent inline def pick[T]: String =
  summonFrom {
    case x: ValueOf[t] if constValue[t] == 0 => ()
    case _ => ()
  }
  inline erasedValue[T] match
    case _: (h *: t) => "cons"
    case _ => "other"
@main def run(): Unit = println(pick[(Int, String)])
