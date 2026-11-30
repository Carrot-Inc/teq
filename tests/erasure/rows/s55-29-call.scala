// observe calls pmeet_call.Probe focus
package pmeet_call
trait Base
class X extends Base
class Y extends Base
trait A { def f(x: X | Y): String }
trait B { def f(x: Base): String }
class Probe { def focus(ab: A & B, x: X): String = ab.f(x) }
