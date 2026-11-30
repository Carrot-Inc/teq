import scala.compiletime.constValue
import scala.compiletime.ops.any.==
@main def run(): Unit = println(constValue[1 == 1L])
