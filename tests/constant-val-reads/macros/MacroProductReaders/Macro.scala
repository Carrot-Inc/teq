import scala.quoted.*
case class P(m: Int)
class C extends P(2) { override final val m = 7 }
trait R { val m: Int }
trait K extends R { final val m = 4 }
class D extends K
object Show {
  inline def show: String = ${ showImpl }
  def showImpl(using Quotes): Expr[String] = {
    val p: P = new C
    val parts = List(
      "productElement " + p.productElement(0),
      "productIterator " + p.productIterator.toList,
      "equals " + (p == P(7)),
      "hashCode " + (p.hashCode == P(7).hashCode),
      "copy " + p.copy(),
      "unapply " + (p match { case P(x) => x }),
      "accessor " + p.m,
      "trait " + (new D: R).m)
    Expr(parts.mkString("\n"))
  }
}
