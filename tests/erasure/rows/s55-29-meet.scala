// observe check
package pmeet
trait Base
class X extends Base; class Y extends Base
trait A { def f(x: X | Y): Int }
trait B { def f(x: Base): String }
def use(a: A & B, x: X): Int & String = a.f(x)
