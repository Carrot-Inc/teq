// (c) a far endpoint after only a remote bound: only C is bounded (below, by String); A is reached from C only
// through B (C <: B <: A), and every variable is invariant in the result.
class Box[A]
object Main {
  def g[A, B <: A, C <: B](c: C): (Box[A], Box[B], Box[C]) = (new Box, new Box, new Box)
  val y = g("s")
}
