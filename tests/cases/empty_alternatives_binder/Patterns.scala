import scala.quoted.*

object Patterns:
  inline def choose(inline x: Int): Int = ${ chooseImpl('x) }

  def chooseImpl(x: Expr[Int])(using Quotes): Expr[Int] =
    import quotes.reflect.*
    val empty = Alternatives(Nil)
    val n = Symbol.newBind(Symbol.spliceOwner, "n", Flags.EmptyFlags, TypeRepr.of[Int])
    val fallback = CaseDef(Wildcard(), None, Literal(IntConstant(3)))
    Match(x.asTerm, List(CaseDef(Bind(n, empty), None, Ref(n)), fallback)).asExprOf[Int]
