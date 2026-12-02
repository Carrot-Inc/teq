trait Base
transparent trait Tag
class Box[A](val value: A)
object Main {
 def box[A <: Tag](a: A) = new Box(a)
 def source: Base & Tag = ???
 val y = box(source)
 summon[y.type <:< Box[Base & Tag]]
}
