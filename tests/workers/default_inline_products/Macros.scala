import scala.quoted.*
object Macros:
  inline def value: String = ${ impl }
  def impl(using Quotes): Expr[String] = '{
    val same = (Record(3, 7): Any) == Record(3, 7L)
    val sum = List(1, 2) match
      case Seq(a, b) => a + b
      case _ => 0
    val sc = StringContext("<", ",", ">")
    sc.s(same, sum)
  }
