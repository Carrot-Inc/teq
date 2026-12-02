// (c) a far endpoint after only a remote bound: only A is bounded (below, by String); C is reached from A only
// through B (C >: B >: A), and every variable is invariant in the result.
class Box[A]
object Main {
  def f[A, B >: A, C >: B](a: A): (Box[A], Box[B], Box[C]) = (new Box, new Box, new Box)
  val y = f("s")
}
