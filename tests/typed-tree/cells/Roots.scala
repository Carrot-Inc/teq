// The roots of the dump's list that no other cell holds, each once: a top-level val, the statements before a parent's
// arguments (named arguments out of their order), an ancestor trait's call with its argument and with its own such
// statements, a constructor's default, a class's statement, a constant val, an inline method's definition with a
// default, its default getter, a name bound to a value's member and a class it makes, a quote with a hole, a type and
// its `Quotes`, a quote pattern, and an annotation.
import scala.quoted.*

val top = 3

trait T(val t: Int) { val seen = t + 1 }
class B(val a: Int, val b: Int)
def side(n: Int): Int = n * 2
class C extends B(b = side(1), a = side(2)) with T(4)
trait U(val c: Int, val d: Int)
class W extends U(d = side(3), c = side(4))
class D(val x: Int = 5) { side(x) }

object K { final val Limit = 10 }

class Box(val value: Int)
trait Shape { def area: Int }
object Main {
  inline def made(x: Int = 4): Shape = new Shape { def area = x }
  inline def aliased(v: Box): Int = { import v.{value as a}; a }
  def q(using Quotes): Expr[Int] = '{ 1 + ${ Expr(2) } }
  def typed[A: Type](e: Expr[A])(using Quotes): Expr[List[A]] = '{ List($e) }
  def matched(e: Expr[Int])(using Quotes): Int = e match { case '{ ($x: Int) + 1 } => 1; case _ => 0 }
  def matchedAt[A: Type](e: Expr[A])(using Quotes): Int = e match { case '{ $y: A } => 1; case _ => 0 }
  @deprecated("old", "1") def old = 1
  def main(args: Array[String]): Unit = println(top + new C().seen + new W().c + new D().x + K.Limit + made().area + aliased(new Box(5)))
}
