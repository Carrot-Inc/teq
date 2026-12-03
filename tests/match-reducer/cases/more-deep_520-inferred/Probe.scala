import scala.compiletime.ops.int.S
object Probe {
type Down[N <: Int] = N match { case 0 => String; case S[n] => Down[n] }
def seed: Down[520] = ???; val inferred = seed; val result: String = inferred
}
