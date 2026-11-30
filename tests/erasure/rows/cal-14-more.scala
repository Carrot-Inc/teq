// observe members pcal_14_more.Probe focus
package pcal_14_more
class V(val i: Int) extends AnyVal
trait Mark extends Any
class Probe[F[X] <: X] { def focus(xs: Array[F[V] & Mark]): Int = 1 }
