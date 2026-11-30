import scala.compiletime.*
import scala.deriving.Mirror
case class Box(i: Int, s: String)
inline def length[T <: Tuple]: Int = inline erasedValue[T] match
 case _: EmptyTuple => 0
 case _: (h *: t) => 1 + length[t]
inline def derived[T]: Int = summonFrom {
 case m: Mirror.ProductOf[T] => length[m.MirroredElemTypes]
 case _ => -1
}
object Main:
 def main(args: Array[String]): Unit = println(derived[Box])
