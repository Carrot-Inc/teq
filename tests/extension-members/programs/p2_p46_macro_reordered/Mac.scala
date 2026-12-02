import scala.quoted.*
trait A:
  extension (x: Int) def f: Int = 10
  extension (x: String) def f: Int = 20
class B extends A:
  extension (x: String) override def f: Int = 40
  extension (x: Int) override def f: Int = 30
object Mac:
  inline def value: Int = ${impl}
  def impl(using Quotes): Expr[Int] =
    val a: A = new B
    Expr(a.f(2))
