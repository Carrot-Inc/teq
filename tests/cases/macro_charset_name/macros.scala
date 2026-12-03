import java.nio.charset.Charset
import scala.quoted.*

// A user's macro whose compile-time body asks the JDK's Charset by name: the interpreter runs the std's body of the
// JDK's class (the std's source is the implementation the interpreter runs, on every target), and a user's run
// checks none of the library's classes (dotty's RefChecks runs over the run's units).
object Macros:
  inline def charsetName(inline n: String): String = ${ charsetNameImpl('n) }
  def charsetNameImpl(n: Expr[String])(using Quotes): Expr[String] =
    Expr(Charset.forName(n.valueOrAbort).name)
