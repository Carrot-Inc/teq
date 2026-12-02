import scala.quoted.*
case class P(m: Int)
class C extends P(2) { override final val m = 7 }
object Show {
  inline def show: String = ${ showImpl }
  def showImpl(using Quotes): Expr[String] = Expr(new C().toString)
}
