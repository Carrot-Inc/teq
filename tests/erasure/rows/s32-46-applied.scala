// observe calls ps32_46_applied.Probe focus
package ps32_46_applied
trait H[F[X] <: X] { def get: F[Char] }
class Probe { def focus[F[X] <: X](h: H[F]): Int = h.get.toInt }
