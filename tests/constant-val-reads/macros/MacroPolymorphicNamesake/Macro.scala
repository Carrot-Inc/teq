import scala.quoted.*
import scala.annotation.targetName
trait R { val m: String }
trait K extends R { final val m = "constant" }
class P { @targetName("genericM") def m[A]: String = "generic" }
class C extends P with K
object Show {
  inline def show: String = ${ showImpl }
  def showImpl(using Quotes): Expr[String] = Expr((new C: R).m)
}
