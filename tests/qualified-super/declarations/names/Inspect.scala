import scala.quoted.*

object Inspect:
  inline def names[T]: String = ${ namesImpl[T] }

  def namesImpl[T: Type](using Quotes): Expr[String] =
    import quotes.reflect.*
    Expr(TypeRepr.of[T].typeSymbol.declarations.map(_.name).sorted.mkString(","))
