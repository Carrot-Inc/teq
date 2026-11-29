//> using platform js
// Array's JavaScript interop parent js.Iterable does not participate in match-type disjointness.
final class Fin
type M[X] = X match
  case scala.scalajs.js.Iterable[?] => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Fin | Array[Int]] = 0
  println(v + 1)
