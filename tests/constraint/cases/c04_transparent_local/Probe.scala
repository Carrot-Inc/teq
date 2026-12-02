trait Base
transparent trait Tag
class Box[A](val value: A)
object Main {
 def outer(x: Base & Tag) = {
  def local[A](a: A) = new Box(a)
  val y = local(x)
  summon[y.type <:< Box[Base]]
  y
 }
}
