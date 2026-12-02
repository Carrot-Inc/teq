// (d) the same pair with the edges added in the other order: inner's U is first bounded by the local class, then made
// equal to outer's T through the invariant Inv.
class Inv[A]
object Main {
  def outer[T](f: Inv[T] => Any): Inv[T] = new Inv
  def inner[U](u: U, x: Inv[U]): Inv[U] = x
  val y = outer(x => { class L; inner(new L, x) })
}
