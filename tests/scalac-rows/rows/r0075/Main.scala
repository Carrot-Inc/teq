import scala.compiletime.constValue
import scala.compiletime.ops.int.NumberOfLeadingZeros
@main def run(): Unit = println(constValue[NumberOfLeadingZeros[1]])
