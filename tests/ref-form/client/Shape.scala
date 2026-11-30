import scala.quoted.*
object Shape {
 transparent inline def inspect(inline x: Int): Int = ${impl('x)}
 def impl(x: Expr[Int])(using Quotes): Expr[Int] = {
  import quotes.reflect.*
  def strip(t: Term): Term = t match { case Inlined(_, Nil, body) => strip(body); case Typed(body, _) => strip(body); case _ => t }
  val body = strip(x.asTerm).symbol.tree match { case d: DefDef => d.rhs.get; case t => report.errorAndAbort(t.show) }
  report.info(body.show(using Printer.TreeStructure))
  Expr(strip(body) match { case _: Ident => 1; case _: Select => 2; case _ => 3 })
 }
}
