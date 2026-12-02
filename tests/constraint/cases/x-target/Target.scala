// targets: jvm js interp
trait Base
transparent trait Tag
class Both extends Base with Tag
class Box[A](val a:A)
object Main {
 def box[A](a:A)=new Box(a)
 val source:Base & Tag = new Both
 val y=box(source)
 summon[y.type <:< Box[Base]]
 def main(args:Array[String]):Unit=println("ok")
}
