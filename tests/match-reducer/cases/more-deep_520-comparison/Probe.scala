import scala.compiletime.ops.int.S
object Probe {
type Down[N <: Int] = N match { case 0 => String; case S[n] => Down[n] }
type R[X] = X match { case _ => String }; def result(x: Down[520]): R[Int] = x
}
