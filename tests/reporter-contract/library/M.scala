package reporterprobe
import scala.quoted.*
object M {
 inline def sequence: Int = ${ sequenceImpl }
 inline def warn: Int = ${ warnImpl }
 inline def duplicate: Int = ${ duplicateImpl }
 inline def abort: Int = ${ abortImpl }
 def sequenceImpl(using Quotes): Expr[Int] = {
  import quotes.reflect.*
  report.warning("first warning")
  report.info("second info")
  report.error("third error")
  report.info("fourth info")
  Expr(1)
 }
 def warnImpl(using Quotes): Expr[Int] = { quotes.reflect.report.warning("macro warning"); Expr(1) }
 def duplicateImpl(using Quotes): Expr[Int] = { quotes.reflect.report.error("first error"); quotes.reflect.report.error("second error"); Expr(1) }
 def abortImpl(using Quotes): Expr[Int] = quotes.reflect.report.errorAndAbort("aborted")
 @deprecated("old library", "1") def old: Int = 1
 inline def bad: Int = scala.compiletime.error("library inline failed")
}
