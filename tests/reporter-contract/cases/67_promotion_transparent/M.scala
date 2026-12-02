import scala.quoted.*
object M { transparent inline def f: Int = ${ impl }; def impl(using Quotes): Expr[Int] = quotes.reflect.report.errorAndAbort("macro refused") }
