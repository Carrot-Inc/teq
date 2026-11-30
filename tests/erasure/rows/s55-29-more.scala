// observe check
package ps55_29_more
trait Base
class X extends Base; class Y extends Base
trait A { def f(x: List[String]): X | Y }
trait B { def f(x: List[Int]): Base }
def use(ab: A & B): Base = ab.f(Nil)
