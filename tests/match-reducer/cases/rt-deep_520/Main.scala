// targets: interp jvm js
import scala.compiletime.ops.int.S
object Probe {
type Down[N <: Int] = N match { case 0 => String; case S[n] => Down[n] }
val result = classOf[Down[520]]
}

@main def test(): Unit = println(Probe.result.getName)
