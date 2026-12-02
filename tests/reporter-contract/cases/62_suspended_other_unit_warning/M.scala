import scala.quoted.*
object M { inline def fail: Int = ${ impl }; def impl(using Quotes): Expr[Int] = quotes.reflect.report.errorAndAbort("macro refused") }
