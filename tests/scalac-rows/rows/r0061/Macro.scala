import scala.quoted.*
inline def echo(inline x: Int): Int = ${ echoImpl('x) }
def echoImpl(x: Expr[Int])(using Quotes): Expr[Int] = x
