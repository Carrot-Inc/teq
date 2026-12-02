trait Base
transparent trait Tag
class Box[A](val value: A)
trait Factory { def make: Box[Base] }
class Impl(x: Base & Tag) extends Factory {
 def box[A](a: A) = new Box(a)
 override val make = box(x)
}
