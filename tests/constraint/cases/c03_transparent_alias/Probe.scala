trait Base
transparent trait Tag
class Box[A](val value: A)
object Main {
 type Tagged = Base & Tag
 def box[A](a: A) = new Box(a)
 def source: Tagged = ???
 val y = box(source)
 summon[y.type <:< Box[Base]]
}
