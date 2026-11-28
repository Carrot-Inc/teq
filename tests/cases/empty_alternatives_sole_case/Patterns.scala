import scala.quoted.*

object Patterns:
  inline def choose(inline x: Int): Int = ${ chooseImpl('x) }

  def chooseImpl(x: Expr[Int])(using Quotes): Expr[Int] =
    import quotes.reflect.*
    val empty = Alternatives(Nil)
    val one = Literal(IntConstant(1))
    Match(x.asTerm, List(CaseDef(empty, None, one))).asExprOf[Int]
