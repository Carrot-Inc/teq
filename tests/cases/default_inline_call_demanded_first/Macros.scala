import scala.quoted.*
object Macros:
  inline def value: Int = ${ impl }
  def impl(using Quotes): Expr[Int] = '{ 1 }
