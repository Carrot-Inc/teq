import scala.compiletime.ops.int.S
object Probe { type Down[N <: Int] = N match { case 0 => String; case S[n] => Down[n] }; val x: Down[520] = "ok" }
