// observe members pcal_14.Probe focus
package pcal_14
class V(val i: Int) extends AnyVal
class Probe[F[X] <: V] { def focus(xs: Array[F[Int]]) = xs }
