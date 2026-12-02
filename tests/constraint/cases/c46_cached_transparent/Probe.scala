trait Base
transparent trait Tag
class Box[A]
object Main {
 def box[A](a:A):Box[A]=new Box[A]
 def source:Base & Tag= ???
 def use(x:Box[Base], n:Int):String="base"
 def use(x:Box[String], n:String):Int=1
 val y=use(box(source),1)
 summon[y.type <:< String]
}
