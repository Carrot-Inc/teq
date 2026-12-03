import scala.compiletime.ops.int.S
object Probe {
type Down[N <: Int] = N match { case 0 => String; case S[n] => Down[n] }
def result(x: Any): Boolean = x match { case _: Down[520] => true; case _ => false }
}
