import scala.NamedTuple.NamedTuple
def first[N <: Tuple](x: NamedTuple[N, (Int, String)]): Int =
  x match { case (a, b) => a }
@main def probe(): Unit = println(first[("a", "b")]((a = 1, b = "x")))
