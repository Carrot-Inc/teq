// observe check
package ps48_25_more
class Probe extends ps48_25.JavaVarargs { def f(xs: Seq[Int]): Int = 2 }
object Client { def call(p: Probe) = p.f(1, 2, 3) }
