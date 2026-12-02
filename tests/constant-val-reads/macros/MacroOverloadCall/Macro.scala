import scala.quoted.*
trait R { val m: Int }
class C extends R { final val m = 7; def m(x: Int): Int = 99 + x }
object Show {
  inline def show: String = ${ showImpl }
  def showImpl(using Quotes): Expr[String] = { val c = new C; Expr(s"${c.m(1)} ${(c: R).m} ${c.m}") }
}
