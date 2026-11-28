import scala.quoted.*

object Patterns:
  inline def choose(inline x: Int): Int = ${ chooseImpl('x) }

  def chooseImpl(x: Expr[Int])(using Quotes): Expr[Int] =
    import quotes.reflect.*
    val empty = Alternatives(Nil)
    val one = Literal(IntConstant(1))
    val fallback = CaseDef(Wildcard(), None, Literal(IntConstant(3)))
    Match(x.asTerm, List(CaseDef(empty, Some('{ $x > 0 }.asTerm), one), fallback)).asExprOf[Int]
