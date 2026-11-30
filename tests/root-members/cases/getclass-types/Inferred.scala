import scala.quoted.*

object Inferred:
  inline def results: String = ${types}

  def types(using Quotes): Expr[String] =
    import quotes.reflect.*
    def resultType(info: TypeRepr): TypeRepr = info match
      case p: PolyType => resultType(p.resType)
      case m: MethodType => resultType(m.resType)
      case ByNameType(t) => t
      case t => t
    val owners = List(TypeRepr.of[Types.type], TypeRepr.of[SelfType], TypeRepr.of[AbstractType])
    val rows = owners.flatMap { owner =>
      owner.typeSymbol.declaredMethods.filterNot(m => m.isClassConstructor || m.flags.is(Flags.Synthetic)).map { method =>
        method.name + "\t" + resultType(owner.memberType(method)).show
      }
    }
    Expr("types=" + rows.size + "\n" + rows.sorted.mkString("\n"))
