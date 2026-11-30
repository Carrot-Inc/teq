// observe members ps49_40.Probe focus
package ps49_40
class Probe[F[X] <: Array[X]] { def focus(x: Any) = x.asInstanceOf[F[Int]] }
