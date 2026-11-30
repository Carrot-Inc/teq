package narrow
import scala.quoted.*
class Witness[A] { type Out = A }
object Make:
  transparent inline def byte: Any = ${ build(0) }
  transparent inline def short: Any = ${ build(1) }
  transparent inline def char: Any = ${ build(2) }
  def build(b: Int)(using Quotes): Expr[Any] =
    import quotes.reflect.*
    val lit = if b == 0 then ByteConstant(1.toByte) else if b == 1 then ShortConstant(2.toShort) else CharConstant('x')
    ConstantType(lit).asType match
      case '[a] => '{ new Witness[a] }
