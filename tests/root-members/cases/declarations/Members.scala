import scala.quoted.*

object Members:
  inline def table: String = ${declarations}

  def declarations(using Quotes): Expr[String] =
    import quotes.reflect.*
    val owners = List(defn.AnyClass, defn.ObjectClass)
    val rows = owners.flatMap { owner =>
      owner.declaredMethods.filterNot(_.isClassConstructor).map { method =>
        List(method.owner.fullName, method.name, method.termRef.widen.show(using Printer.TypeReprStructure),
          method.flags.show).mkString("\t")
      }
    }
    Expr(("declarations=" + rows.size) + "\n" + rows.mkString("\n"))
