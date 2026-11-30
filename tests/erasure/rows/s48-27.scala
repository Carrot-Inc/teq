// observe check
package ps48_27
object A { class K[T] }; object B { class K[T] }
class Probe { def f(x: A.K[Int]) = 1; def f(x: B.K[Int]) = 2 }
