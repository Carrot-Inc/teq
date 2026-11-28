import scala.quoted.*

object Patterns:
  inline def first(inline x: Any): Int = ${ chooseImpl('x, true) }
  inline def last(inline x: Any): Int = ${ chooseImpl('x, false) }

  def chooseImpl(x: Expr[Any], first: Boolean)(using Quotes): Expr[Int] =
    import quotes.reflect.*
    val empty = Alternatives(Nil)
    val string = Typed(Wildcard(), TypeTree.of[String])
    val alts = if first then List(empty, string) else List(string, empty)
    val hit = CaseDef(Alternatives(alts), None, Literal(IntConstant(1)))
    val miss = CaseDef(Wildcard(), None, Literal(IntConstant(3)))
    Match(x.asTerm, List(hit, miss)).asExprOf[Int]
