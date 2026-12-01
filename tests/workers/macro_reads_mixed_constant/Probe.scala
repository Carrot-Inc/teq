package pc

import scala.quoted.*

object Probe:
  inline def probe(): String = ${ probeCode }
  def probeCode(using Quotes): Expr[String] = Expr(Reader.read())
