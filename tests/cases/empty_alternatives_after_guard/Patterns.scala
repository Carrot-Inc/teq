import scala.quoted.*

object Patterns:
  inline def choose(inline x: Int): Int = ${ chooseImpl('x) }

  def chooseImpl(x: Expr[Int])(using Quotes): Expr[Int] =
    import quotes.reflect.*
    val empty = Alternatives(Nil)
    val one = Literal(IntConstant(1))
    val two = Literal(IntConstant(2))
    val fallback = CaseDef(Wildcard(), None, Literal(IntConstant(3)))
    Match(x.asTerm, List(CaseDef(Wildcard(), Some('{ $x == 0 }.asTerm), two), CaseDef(empty, None, one), fallback)).asExprOf[Int]
