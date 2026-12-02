trait Base
transparent trait Tag
class Box[A](val value: A)
object Main {
 def box[A](a:A) = new Box(a)
 def f[T <: Base & Tag](x:T) = box(x)
}
