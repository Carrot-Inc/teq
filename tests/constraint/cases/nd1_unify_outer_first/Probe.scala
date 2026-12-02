// (d) an edge reversed at unequal levels: outer's T (made first) and inner's U (made later, inside the lambda's body,
// one level deeper) are made equal through the invariant Inv; U is then bounded below by a class local to the body.
class Inv[A]
object Main {
  def outer[T](f: Inv[T] => Any): Inv[T] = new Inv
  def inner[U](x: Inv[U], u: U): Inv[U] = x
  val y = outer(x => { class L; inner(x, new L) })
}
