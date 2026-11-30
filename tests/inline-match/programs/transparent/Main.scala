import scala.compiletime.*
transparent inline def inner(inline x: Any) =
 summonFrom { case x: ValueOf[t] if constValue[t] == 0 => (); case _ => () }
 inline x match
  case _: Int => 42
  case _ => "x"
transparent inline def outer(inline x: Any) = inner(x)
object Main:
 def main(args: Array[String]): Unit =
  val n: Int = outer(1)
  println(n + 1)
