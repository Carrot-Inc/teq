import java.util.TimeZone
import scala.quoted.*

// A user's macro whose compile-time body asks the JDK's TimeZone: the interpreter runs the std's body of the JDK's
// abstract class, and a user's run checks none of the library's classes.
object Macros:
  inline def zoneId(inline n: String): String = ${ zoneIdImpl('n) }
  def zoneIdImpl(n: Expr[String])(using Quotes): Expr[String] =
    Expr(TimeZone.getTimeZone(n.valueOrAbort).getID)
