import scala.quoted.*

object Inspect:
  inline def accessors[T]: String = ${ accessorsImpl[T] }

  def accessorsImpl[T: Type](using Quotes): Expr[String] =
    import quotes.reflect.*
    val declarations = TypeRepr.of[T].typeSymbol.declaredMethods.filter(_.signature.paramSigs.nonEmpty).map { m =>
      val sig = m.signature
      sig.paramSigs.mkString("(", ",", ")") + ": " + sig.resultSig +
        " rhs=" + m.tree.asInstanceOf[DefDef].rhs.isDefined
    }
    Expr(declarations.sorted.mkString("\n"))
