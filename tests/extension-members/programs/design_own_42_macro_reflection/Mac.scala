import scala.quoted.*
class C:
  extension (x: Int) def f: Int = x+10
object Mac:
  inline def count: Int = ${ impl }
  def impl(using Quotes): Expr[Int] =
    import quotes.reflect.*
    Expr(TypeRepr.of[C].typeSymbol.declaredMethods.count(_.name == "f"))
