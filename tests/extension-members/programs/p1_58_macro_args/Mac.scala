import scala.quoted.*
trait A:
  extension (x: Int) def f: Int = x + 10
class B extends A:
  extension (x: Int) def f(y: Int): Int = x + y
object Mac:
  inline def value: Int = ${impl}
  def impl(using Quotes): Expr[Int] =
    val a: A = new B
    Expr(a.f(3))
