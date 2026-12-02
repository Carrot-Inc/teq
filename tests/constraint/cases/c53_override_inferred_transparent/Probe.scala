trait Base
transparent trait Tag
class Box[A]
trait Parent { def make:Any }
object Main extends Parent {
 def box[A](a:A):Box[A]=new Box[A]
 def source:Base & Tag= ???
 override val make=box(source)
 summon[make.type <:< Box[Base]]
}
