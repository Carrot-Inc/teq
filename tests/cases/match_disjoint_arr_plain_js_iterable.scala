//> using platform js
// array_interface makes Array a js.Iterable for subtyping, while disjointness treats them as unrelated.
type M[X] = X match
  case scala.scalajs.js.Iterable[?] => 1
  case _ => 0

@main def run(): Unit =
  val v: M[Array[Int]] = 0
  println(v + 1)
