import scala.quoted.*
trait R { val m: Int }
class C extends R { final val m = 7; def m(x: Int): Int = 99 }
object Show {
  inline def show: String = ${ showImpl }
  def showImpl(using Quotes): Expr[String] = Expr((new C: R).m.toString)
}
