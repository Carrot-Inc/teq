import scala.compiletime.constValue
import scala.compiletime.ops.any.ToString
@main def run(): Unit = println(constValue[ToString['\uD800']].length)
