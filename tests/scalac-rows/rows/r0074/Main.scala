import scala.compiletime.constValue
import scala.compiletime.ops.int.*
@main def run(): Unit = println(constValue[2147483647 + 1])
