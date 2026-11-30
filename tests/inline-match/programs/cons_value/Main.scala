import scala.compiletime.*
inline def f(inline x: Any): String =
 inline x match
  case h *: t => h.toString
  case _ => "miss"
object Main:
 def main(args: Array[String]): Unit = println(f((1, "x")))
