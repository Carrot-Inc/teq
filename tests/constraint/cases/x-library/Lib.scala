package lib
trait Base
transparent trait Tag
class Box[A]
object Lib {
 def box[A](a:A):Box[A]=new Box[A]
 def source: Base & Tag = ???
 val inferred=box(source)
 def pick[A,B >: String](x:A|B):List[A]=Nil
}
