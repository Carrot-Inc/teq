import scala.quoted.*

trait R[A] {
  def m: A
  val seen: Boolean = m.isInstanceOf[Float]
}

class C extends R[Float] {
  final val m = 1.25f
}

object Show {
  inline def seen: Boolean = ${ impl }
  def impl(using Quotes): Expr[Boolean] = Expr(new C().seen)
}
