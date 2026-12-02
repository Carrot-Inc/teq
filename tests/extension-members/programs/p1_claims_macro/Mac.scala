// A macro's implementation, which the interpreter evaluates at compile time, calls an extension method through the
// trait whose subclass overrides it: the override's value is the one the expansion carries (scalac's 5).
import scala.quoted.*

trait Ops:
  extension (x: Int) def foo(y: Int): Int = 1
class More extends Ops:
  extension (x: Int) override def foo(y: Int): Int = x + y

object Mac:
  inline def at: Int = ${ atImpl }
  def atImpl(using Quotes): Expr[Int] =
    val o: Ops = More()
    import o.*
    Expr(3.foo(2))
