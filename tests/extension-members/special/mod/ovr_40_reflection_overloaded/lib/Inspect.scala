import scala.quoted.*
object Inspect {
 inline def count[T]: Int = ${ countImpl[T] }
 def countImpl[T: Type](using Quotes): Expr[Int] = {
  import quotes.reflect.*
  Expr(TypeRepr.of[T].typeSymbol.declaredMethod("f").head.allOverriddenSymbols.size)
 }
 inline def has[P,C]: Boolean = ${ hasImpl[P,C] }
 def hasImpl[P: Type,C: Type](using Quotes): Expr[Boolean] = {
  import quotes.reflect.*
  val p = TypeRepr.of[P].typeSymbol.declaredMethod("f").head
  Expr(p.overridingSymbol(TypeRepr.of[C].typeSymbol) != Symbol.noSymbol)
 }
}
