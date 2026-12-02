import scala.quoted.*
trait A:
  extension (x: Int) def f(y: Int = 5): Int = x + y
class B extends A:
  extension (x: Int) override def f(y: Int): Int = x + y
object Mac:
  inline def value: Int = ${impl}
  def impl(using Quotes): Expr[Int] =
    val a: A = new B
    Expr(a.f(3)())
