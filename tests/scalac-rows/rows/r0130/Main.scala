import scala.language.implicitConversions
class N
given Conversion[N, Byte] = _ => 2.toByte
given Conversion[N, Char] = _ => 'A'
object Main { def main(args: Array[String]): Unit = println(1 + new N) }
