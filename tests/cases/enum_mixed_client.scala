// jars: enum-mixed
import lib.{E, S}
object Main:
  def main(args: Array[String]): Unit =
    println(E.A.x)
    println(E.A.ordinal)
    println(E.A.toString)
    println(E.B.x)
    println(E.B.ordinal)
    println(E.B.toString)
    println(S.G.ordinal)
    println(S.G.toString)
