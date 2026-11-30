import scala.compiletime.*
inline def f(inline x: Any): String =
 summonFrom { case x: ValueOf[t] if constValue[t] == 0 => (); case _ => () }
 inline x match
  case h *: t => h.toString
  case _ => "miss"
object Main:
 def main(args: Array[String]): Unit = println(f((1, "x")))
