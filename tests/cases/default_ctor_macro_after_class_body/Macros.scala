import scala.quoted.*
object Macros:
  private var count = 0
  inline def next: Int = ${ impl }
  def impl(using Quotes): Expr[Int] =
    count += 1
    Expr(count)
